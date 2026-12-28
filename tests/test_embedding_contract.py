"""Контракт вывода эмбеддера: pooling, роль-метки, окно, нормализация, эталон.

Проверяется поведение, а не наличие полей:

  1. Годный эмбеддер: контракт (mean, без роль-меток, окно 4000), проверки
     dimension/normalization/determinism/window ok; роль-метки как текст —
     cos ниже порога, prefixes_used false; отпечаток детерминирован.
  2. Приманка: чужая размерность — dimension.ok false и got назван.
  3. Приманка: ненормированный вектор (норма 2.0) — normalization.ok false.
  4. Приманка: недетерминированный эмбеддер — determinism.ok false.
  5. Сравнение с эталоном: нет эталона — no_baseline; записали эталон — ok,
     min_cosine 1.0, same_hash true, model_same true; другой эмбеддер —
     changed с min_cosine ниже порога; эталон другой длины — changed с причиной.
  6. meta roundtrip: эталон пережил запись; битый JSON — {}.
"""

from __future__ import annotations

import hashlib
import math
import pathlib
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import embedcontract as ec  # noqa: E402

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


class FakeEmbedder:
    """Детерминированная заглушка: единичный вектор из sha256 текста[:4000]."""

    def __init__(self, dim: int = 4, salt: str = "", scale: float = 1.0):
        self.dim = dim
        self.salt = salt
        self.scale = scale
        self.calls = 0

    def embed(self, texts):
        self.calls += 1
        out = []
        for t in texts:
            raw = (self.salt + str(t))[: ec.WINDOW_CHARS]
            h = hashlib.sha256(raw.encode("utf-8")).digest()
            v = [((h[i % len(h)] % 200) - 100) / 100.0 for i in range(self.dim)]
            n = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / n * self.scale for x in v])
        return out


class FlakyEmbedder(FakeEmbedder):
    """Каждый вызов даёт другой вектор — приманка детерминизма."""

    def embed(self, texts):
        self.calls += 1
        return FakeEmbedder(self.dim, self.salt + f"#{self.calls}").embed(texts)


def test_contract_ok() -> None:
    emb = FakeEmbedder(dim=4)
    report = ec.build_report(emb, 4, "fake-model")
    c = report["contract"]
    ch = report["checks"]
    check(
        c["pooling"] == "mean"
        and c["role_prefixes"] is False
        and c["window_chars"] == 4000
        and c["dim"] == 4
        and c["normalized"] is True,
        "контракт: mean, без роль-меток, окно 4000, dim 4",
        str(c),
    )
    check(
        ch["dimension"]["ok"] and ch["dimension"]["got"] == [4],
        "размерность совпала",
        str(ch["dimension"]),
    )
    check(
        ch["normalization"]["ok"] and 0.99 <= ch["normalization"]["min_norm"] <= 1.01,
        "норма в 0.99..1.01",
        str(ch["normalization"]),
    )
    check(
        ch["determinism"]["ok"] and ch["determinism"]["min_cos"] >= 0.999999,
        "детерминизм: два вызова совпали",
        str(ch["determinism"]),
    )
    check(
        ch["role_labels"]["prefixes_used"] is False
        and ch["role_labels"]["cos_query_prefix"] < 0.9999,
        "роль-метки [Q]/[D] как текст: cos ниже порога, не используются",
        str(ch["role_labels"]),
    )
    check(
        ch["window"]["ok"]
        and ch["window"]["cos_truncated_vs_full"] >= 0.999999
        and ch["window"]["long_chars"] > ec.WINDOW_CHARS,
        "окно: длинный текст совпал с обрезанным до 4000",
        str(ch["window"]),
    )
    check(
        len(report["probe_hash"]) == 64
        and report["probe_hash"] == ec.build_report(FakeEmbedder(4), 4, "fake-model")["probe_hash"],
        "отпечаток контрольного набора детерминирован",
    )


def test_dimension_trap() -> None:
    report = ec.build_report(FakeEmbedder(dim=5), 4, "fake-model")
    d = report["checks"]["dimension"]
    check(
        d["ok"] is False and d["got"] == [5] and d["expected"] == 4,
        "приманка: чужая размерность — dimension.ok false",
        str(d),
    )


def test_normalization_trap() -> None:
    report = ec.build_report(FakeEmbedder(dim=4, scale=2.0), 4, "fake-model")
    n = report["checks"]["normalization"]
    check(
        n["ok"] is False and n["min_norm"] > 1.5,
        "приманка: ненормированный вектор — normalization.ok false",
        str(n),
    )
    check(
        report["contract"]["normalized"] is False, "контракт не объявляет normalized при нарушении"
    )


def test_determinism_trap() -> None:
    report = ec.build_report(FlakyEmbedder(dim=4), 4, "fake-model")
    check(
        report["checks"]["determinism"]["ok"] is False,
        "приманка: недетерминированный эмбеддер — determinism.ok false",
        str(report["checks"]["determinism"]),
    )


def test_compare_and_baseline() -> None:
    emb = FakeEmbedder(dim=4)
    report = ec.build_report(emb, 4, "fake-model")
    empty = ec.compare(report, {})
    check(
        empty["verdict"] == "no_baseline" and empty["present"] is False,
        "без эталона — no_baseline",
        str(empty),
    )
    record = ec.baseline_record(report)
    same = ec.compare(report, record)
    check(
        same["verdict"] == "ok"
        and same["min_cosine"] == 1.0
        and same["same_hash"] is True
        and same["model_same"] is True,
        "тот же эмбеддер — ok, min_cosine 1.0, same_hash",
        str(same),
    )
    other = ec.build_report(FakeEmbedder(dim=4, salt="other"), 4, "fake-model")
    changed = ec.compare(other, record)
    check(
        changed["verdict"] == "changed" and changed["min_cosine"] < 0.999,
        "приманка: другой эмбеддер — changed с min_cosine ниже порога",
        str(changed),
    )
    short = {"vectors": [[1.0, 0.0]], "probe_hash": "x", "contract": {"model": "fake-model"}}
    bad_len = ec.compare(report, short)
    check(
        bad_len["verdict"] == "changed" and "длины" in str(bad_len.get("reason")),
        "приманка: эталон другой длины — changed с причиной",
        str(bad_len),
    )


def test_meta_roundtrip() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    report = ec.build_report(FakeEmbedder(4), 4, "fake-model")
    ec.save_meta(conn, ec.baseline_record(report))
    got = ec.read_meta(conn)
    check(
        got.get("probe_hash") == report["probe_hash"]
        and ec.compare(report, got)["verdict"] == "ok",
        "эталон пережил запись в meta и сверяется",
        str(got.get("probe_hash", ""))[:12],
    )
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", (ec.META_KEY, "{bad"))
    check(ec.read_meta(conn) == {}, "битая запись — пустой словарь")
    check(ec.read_meta(conn, "нет-ключа") == {}, "нет ключа — пустой словарь")


def main() -> int:
    print("=" * 70)
    print("КОНТРАКТ ВЫВОДА ЭМБЕДДЕРА: POOLING, РОЛЬ-МЕТКИ, ОКНО, ЭТАЛОН")
    print("=" * 70)
    for fn in (
        test_contract_ok,
        test_dimension_trap,
        test_normalization_trap,
        test_determinism_trap,
        test_compare_and_baseline,
        test_meta_roundtrip,
    ):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
