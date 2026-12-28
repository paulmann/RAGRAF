"""Контракт GGUF/llama.cpp эмбеддера: манифест артефакта и совместимость сборок.

Проверяется поведение, а не наличие полей:

  1. Годный манифест принимается; отпечаток детерминирован и меняется от поля.
  2. Приманки валидации: нет поля; schema чужая; не-SHA-256; пустой quant;
     pooling вне списка; dim <= 0 (и bool вместо int); пустые special_tokens;
     role_labels без doc; projection вне списка; не объект.
  3. compatible: одинаковые — compatible, same_fingerprint;
     другой quant / llama_build / pooling / sha GGUF — отказ с полем в differences;
     role_labels отличается — тоже расхождение.
  4. refusal называет поля и «переиндексируйте одной сборкой»; для совместимых — "".
  5. load_manifest: JSON-строка; путь к файлу; файла нет — причина; битый JSON —
     причина; не объект — причина.
  6. sha256_file: детерминирован, меняется от байта, нет файла — "".
  7. meta roundtrip: save_meta/read_meta; битый JSON — {}.
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import ggufmanifest as gm  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


def good_manifest() -> dict:
    return {
        "schema": gm.SCHEMA,
        "model": "qwen3-embedding-0.6b",
        "gguf_sha256": "a" * 64,
        "projection_sha256": "b" * 64,
        "llama_build": "b12973",
        "tokenizer": "qwen3",
        "special_tokens": ["<|endoftext|>", "<|im_start|>", "<|im_end|>"],
        "role_labels": {"query": "[Q]", "doc": "[D]"},
        "pooling_query": "mean",
        "pooling_doc": "none",
        "projection": "builtin",
        "window": 8192,
        "dim": 1024,
        "quant": "Q8_0",
    }


def test_valid_and_fingerprint() -> None:
    m = good_manifest()
    check(gm.validate(m) == [], "годный манифест не даёт проблем", str(gm.validate(m)))
    fp1 = gm.fingerprint(m)
    fp2 = gm.fingerprint(dict(reversed(list(m.items()))))
    check(
        len(fp1) == 64 and fp1 == fp2,
        "отпечаток детерминирован и не зависит от порядка ключей",
        fp1[:12],
    )
    m2 = dict(m, quant="F16")
    check(gm.fingerprint(m2) != fp1, "приманка: смена кванта меняет отпечаток")
    # лишнее поле не ломает отпечаток (в канонической записи только REQUIRED)
    m3 = dict(m, note="лишнее")
    check(gm.fingerprint(m3) == fp1, "лишнее поле не меняет отпечаток")


def test_validate_traps() -> None:
    base = good_manifest()
    cases = {
        "нет поля": {k: v for k, v in base.items() if k != "gguf_sha256"},
        "схема": dict(base, schema="ragraf.other/9"),
        "sha": dict(base, gguf_sha256="xyz"),
        "квант пуст": dict(base, quant="  "),
        "pooling": dict(base, pooling_doc="max"),
        "dim 0": dict(base, dim=0),
        "dim bool": dict(base, dim=True),
        "окно отрицательное": dict(base, window=-1),
        "токены пусты": dict(base, special_tokens=[]),
        "role doc нет": dict(base, role_labels={"query": "[Q]"}),
        "projection": dict(base, projection="magic"),
        "не объект": ["не", "объект"],
    }
    for label, bad in cases.items():
        problems = gm.validate(bad)
        check(bool(problems), f"приманка: {label} — проблема найдена", str(problems))
    problems = gm.validate(dict(base, pooling_query="none", pooling_doc="none"))
    check(problems == [], "pooling none допустим для обоих", str(problems))
    problems = gm.validate(dict(base, projection="none"))
    check(problems == [], "projection none допустим", str(problems))


def test_compatible() -> None:
    a = good_manifest()
    b = good_manifest()
    ok = gm.compatible(a, b)
    check(
        ok["compatible"] and ok["same_fingerprint"] and ok["differences"] == [],
        "одинаковые сборки совместимы",
        str(ok),
    )
    check(gm.refusal(ok) == "", "отказа для совместимых нет")
    for field, value in (
        ("quant", "Q4_K_M"),
        ("llama_build", "b13000"),
        ("pooling_doc", "mean"),
        ("gguf_sha256", "c" * 64),
        ("dim", 768),
    ):
        other = dict(a, **{field: value})
        res = gm.compatible(a, other)
        names = [d["field"] for d in res["differences"]]
        check(
            (not res["compatible"]) and field in names and not res["same_fingerprint"],
            f"приманка: другой {field} — несовместимо, поле названо",
            f"{res['differences']}",
        )
        check(
            field in gm.refusal(res) and "переиндексируйте" in gm.refusal(res),
            f"отказ называет поле {field} и требует переиндексации",
        )
    labels = dict(a, role_labels={"query": "[Q]", "doc": "[Q]"})
    res = gm.compatible(a, labels)
    check(
        not res["compatible"] and any(d["field"] == "role_labels" for d in res["differences"]),
        "приманка: другие роль-метки — несовместимо",
    )
    res = gm.compatible(a, "не манифест")
    check(
        not res["compatible"] and res["differences"][0]["field"] == "*",
        "не объект — отказ с причиной",
    )


def test_load_manifest() -> None:
    m = good_manifest()
    data, why = gm.load_manifest(json.dumps(m))
    check(data == m and why == "", "JSON-строка разобрана", why)
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "gguf_manifest.json"
        path.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        data2, why2 = gm.load_manifest(str(path))
        check(data2 == m and why2 == "", "файл прочитан", why2)
    data3, why3 = gm.load_manifest(str(pathlib.Path("нет-такого") / "x.json"))
    check(data3 is None and "не прочитан" in why3, "файла нет — причина словами", why3)
    data4, why4 = gm.load_manifest("{oops")
    check(data4 is None and "JSON" in why4, "битый JSON — причина", why4)
    data5, why5 = gm.load_manifest("[1, 2]")
    check(data5 is None and "объектом" in why5, "не объект — причина", why5)
    data6, why6 = gm.load_manifest("")
    check(data6 is None and bool(why6), "пусто — причина", why6)


def test_sha256_file() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "model.gguf"
        path.write_bytes(b"gguf-v1")
        first = gm.sha256_file(path)
        path.write_bytes(b"gguf-v2")
        second = gm.sha256_file(path)
        check(
            len(first) == 64 and first != second, "SHA-256 файла детерминирован и меняется от байта"
        )
        check(
            gm.sha256_file(pathlib.Path(tmp) / "нет.gguf") == "",
            "нет файла — пусто, а не выдуманный хэш",
        )


def test_meta_roundtrip() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    m = good_manifest()
    gm.save_meta(conn, m)
    got = gm.read_meta(conn)
    check(
        got == m and gm.fingerprint(got) == gm.fingerprint(m),
        "манифест пережил запись в meta",
        str(got)[:60],
    )
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", (gm.META_KEY, "{bad"))
    check(gm.read_meta(conn) == {}, "битая запись — пустой словарь")
    check(gm.read_meta(conn, "нет-ключа") == {}, "нет ключа — пустой словарь")


def main() -> int:
    print("=" * 70)
    print("КОНТРАКТ GGUF/LLAMA.CPP ЭМБЕДДЕРА: МАНИФЕСТ И СОВМЕСТИМОСТЬ СБОРОК")
    print("=" * 70)
    for fn in (
        test_valid_and_fingerprint,
        test_validate_traps,
        test_compatible,
        test_load_manifest,
        test_sha256_file,
        test_meta_roundtrip,
    ):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
