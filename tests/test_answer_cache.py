"""Кэш ответов, привязанный к ревизии и сборке (answer-cache-rev-bound).

Идея 10.06.2026 (vc.ru, 7/10): ключ кэша ответов — (op, args, rev_id,
code_fingerprint сборки); попадание допустимо только на том же состоянии;
reindex обесценивает кэш целиком; запросы с идентификаторами — только точное
совпадение ключа; в ответе поле cache {hit, key_rev, age_s}; выигрыш
засчитывается, только если вывод побайтово равен полному пути.

Проверяется:
  1. ключ: детерминирован и меняется от вопроса, mode, limit, max_passages,
     rev_id, code_fingerprint; exact_only для вопроса с идентификатором/литералом;
  2. хранилище: put/get (age_s, key_rev, response без cache), вытеснение по
     пределу, удаление других ревизий («reindex обесценивает кэш целиком»),
     битый JSON → None;
  3. фасад (FakeLLM): промах вызывает модель, попадание НЕ вызывает и отдаёт
     побайтово тот же ответ (кроме поля cache); приманки: другой вопрос /
     limit / max_passages / mode → промах; вопрос с идентификатором →
     exact_only=true;
  4. реиндекс: новая ревизия → промах, модель вызвана снова, старые записи
     ревизии удалены;
  5. отказ модели не кэшируется;
  6. битая запись кэша не ломает ответ (промах → полный путь).

Набор герметичен: временный корпус, временная лицензия enterprise, FakeLLM.
"""

from __future__ import annotations

import base64
import json
import os
import pathlib
import re
import secrets
import shutil
import sqlite3
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import generate as gen  # noqa: E402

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


def canonical(data) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def strip_cache(body: dict) -> dict:
    out = dict(body or {})
    out.pop("cache", None)
    out.pop("freshness", None)
    return out


TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-answer-cache-"))
SAVED_ENV = {k: os.environ.get(k) for k in (
    "RAGRAF_CATALOG_DIR", "RAGRAF_HOME", "RAGRAF_CONFIG_DIR", "RAGRAF_SECRETS_KEY",
    "RAGRAF_AGENT", "RAGRAF_EDITION_LICENSE", "RAGRAF_EDITION_PUBKEY",
    "RAGRAF_EDITION", "RAGRAF_EDITION_BASELINE")}

try:
    print("=== 1. Ключ кэша и exact_only ===")
    base_args = dict(mode="auto", limit=5, max_passages=2, rev_id="rev-0001",
                     code_fingerprint="abcdef012345")
    k1, e1 = gen.answer_cache_key("как считается сумма", **base_args)
    k2, _ = gen.answer_cache_key("как считается сумма", **base_args)
    check(len(k1) == 64 and k1 == k2, "ключ детерминирован и полной длины", k1[:16])
    check(e1 is False, "обычный вопрос: exact_only=false")
    variants = {
        "вопрос": gen.answer_cache_key("как считается сумма двух слагаемых", **base_args)[0],
        "mode": gen.answer_cache_key("как считается сумма", **{**base_args, "mode": "docs"})[0],
        "limit": gen.answer_cache_key("как считается сумма", **{**base_args, "limit": 3})[0],
        "max_passages": gen.answer_cache_key("как считается сумма", **{**base_args, "max_passages": 4})[0],
        "rev_id": gen.answer_cache_key("как считается сумма", **{**base_args, "rev_id": "rev-0002"})[0],
        "code_fingerprint": gen.answer_cache_key("как считается сумма", **{**base_args, "code_fingerprint": "000000000000"})[0],
    }
    for name, value in variants.items():
        check(value != k1, f"другой {name} → другой ключ")
    ki, ei = gen.answer_cache_key("где определена функция search_corpus", **base_args)
    check(ei is True, "вопрос с идентификатором: exact_only=true", str(ei))
    kl, el = gen.answer_cache_key('что значит "FINAL_SIGNED" в реестре', **base_args)
    check(el is True, "литерал в кавычках: exact_only=true", str(el))
    check(ki != kl, "ключи разных вопросов различаются")

    print()
    print("=== 2. Хранилище: put/get, предел, ревизии, битый JSON ===")
    db = TMP / "cache.sqlite"
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row
    ok = gen.answer_cache_put(
        conn, "k1", rev_id="rev-0001", code_fingerprint="abc",
        response={"result": {"answer": "A"}, "found": True,
                  "cache": {"hit": False, "age_s": None}}, now=100.0)
    check(ok is True, "put вернул True")
    got = gen.answer_cache_get(conn, "k1", now=105.5)
    check(got is not None and got["key_rev"] == "rev-0001",
          "get вернул запись с key_rev", str(got)[:120] if got else "None")
    check(got is not None and got["age_s"] == 5.5, "age_s = now - created_at",
          str(got.get("age_s") if got else None))
    check(got is not None and "cache" not in (got.get("response") or {}),
          "поле cache не хранится в ответе кэша")
    check(gen.answer_cache_get(conn, "нет-такого") is None, "неизвестный ключ → None")
    gen.answer_cache_put(conn, "k2", rev_id="rev-0001", code_fingerprint="abc",
                         response={"result": {"answer": "B"}}, now=101.0)
    gen.answer_cache_put(conn, "k3", rev_id="rev-0002", code_fingerprint="abc",
                         response={"result": {"answer": "C"}}, now=102.0)
    rows = gen.answer_cache_rows(conn)
    check(rows["entries"] == 1 and rows["by_rev"] == {"rev-0002": 1},
          "запись другой ревизии удаляет старые (reindex обесценивает кэш)",
          str(rows))
    check(gen.answer_cache_get(conn, "k1") is None,
          "старая запись ревизии больше не читается")
    conn.close()
    db2 = TMP / "limit.sqlite"
    conn2 = sqlite3.connect(str(db2))
    conn2.row_factory = sqlite3.Row
    for idx in range(3):
        gen.answer_cache_put(conn2, f"key{idx}", rev_id="rev-0001",
                             code_fingerprint="abc", response={"i": idx},
                             now=100.0 + idx, limit=2)
    rows2 = gen.answer_cache_rows(conn2)
    check(rows2["entries"] == 2, "предел записей соблюдён", str(rows2))
    check(gen.answer_cache_get(conn2, "key0") is None
          and gen.answer_cache_get(conn2, "key2") is not None,
          "вытеснена самая старая запись")
    conn2.execute("INSERT OR REPLACE INTO answer_cache(key, key_rev,"
                  " code_fingerprint, response, created_at) VALUES(?,?,?,?,?)",
                  ("bad", "rev-0001", "abc", "{не json", 1.0))
    conn2.commit()
    check(gen.answer_cache_get(conn2, "bad") is None,
          "битый JSON в записи → None (промах), не исключение")
    conn2.close()

    print()
    print("=== 3. Фасад: промах, попадание, побайтовое равенство ===")
    (TMP / "catalog").mkdir()
    os.environ["RAGRAF_CATALOG_DIR"] = str(TMP / "catalog")
    os.environ["RAGRAF_HOME"] = str(TMP / "home")
    os.environ["RAGRAF_CONFIG_DIR"] = str(TMP / "config")
    os.environ["RAGRAF_SECRETS_KEY"] = base64.b64encode(
        secrets.token_bytes(32)).decode("ascii")
    os.environ["RAGRAF_AGENT"] = "test-answer-cache"

    from ragraf import edition as edition_mod
    from ragraf import llm as llm_mod
    from ragraf import signing
    from ragraf.config import load as load_config
    from ragraf.facade import Facade
    from ragraf.indexer import Indexer
    from ragraf.init_corpus import create_config

    key = TMP / "key.txt"
    signing.ensure_key(key)
    license_file = TMP / "answer.license"
    license_file.write_bytes(json.dumps(
        {"schema": 1, "edition": "enterprise", "licensee": "проверка",
         "expires_at": "2099-12-31"}, ensure_ascii=False, indent=2).encode("utf-8"))
    signing.sign_file(license_file, key)
    os.environ[edition_mod.LICENSE_ENV] = str(license_file)
    os.environ[edition_mod.PUBKEY_ENV] = signing.public_key_b64(key)
    os.environ.pop(edition_mod.DECLARED_ENV, None)
    os.environ.pop(edition_mod.BASELINE_ENV, None)

    corpus = TMP / "corpus"
    files = {
        "src/search.py": (
            '"""Поиск по корпусу."""\n\n\n'
            "def search_corpus(query: str) -> list[str]:\n"
            '    """Ищет документы по запросу."""\n'
            "    return [query]\n\n\n"
            "def rank_hits(items: list[str]) -> list[str]:\n"
            "    return items\n"),
        "src/cache.py": (
            '"""Кеш ответов."""\n\n\n'
            "def cache_get(key: str) -> str:\n"
            '    """Читает значение из кеша."""\n'
            "    return key\n"),
        "docs/guide.md": (
            "# Заметки о поиске\n\n"
            "Поиск по корпусу описан в модуле search. Слой поиска включает кеш "
            "и утилиты.\nРеестр подписей хранит FINAL_SIGNED.\n"),
    }
    for rel, body in files.items():
        path = corpus / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8", newline="\n")
    cfg_path, _scan = create_config(corpus, project="answerprobe",
                                    config_path=corpus / "corpus.yaml")
    text = cfg_path.read_text(encoding="utf-8").replace(
        "joern_enabled: true", "joern_enabled: false")
    cfg_path.write_text(text, encoding="utf-8", newline="\n")
    cfg = load_config(cfg_path)
    indexer = Indexer(cfg, mode="fast")
    try:
        report = indexer.run(with_vectors=False)
    finally:
        indexer.close()
    rev1 = str(report.rev_id or "")
    check(bool(report.ok) and bool(rev1), "песочница: индекс собран",
          f"ok={report.ok} rev={rev1}")

    class FakeLLM:
        calls = 0
        configured = True

        def __init__(self, *args, **kwargs):
            pass

        def status(self):
            return {"configured": self.configured, "state": "local",
                    "code": "" if self.configured else "not_configured",
                    "reason": "" if self.configured else "модель выключена",
                    "model": "stub"}

        def complete(self, prompt, **kwargs):
            type(self).calls += 1
            match = re.search(r"\[\d+\]\s+(\S+):(\d+)", prompt)
            addr = (f"{match.group(1)}:{match.group(2)}" if match
                    else "docs/guide.md:1")
            return {"text": f"Поиск описан так: {addr}.", "model": "stub",
                    "cached": False}

    original_llm = llm_mod.LLMClient
    llm_mod.LLMClient = FakeLLM
    fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
    try:
        q1 = "где описан поиск по корпусу"
        first = fc.op_answer(q1, limit=5, max_passages=1)
        cache1 = first.get("cache") or {}
        check(cache1.get("hit") is False, "промах: cache.hit=false", str(cache1))
        check(cache1.get("key_rev") == rev1, "cache.key_rev = ревизия",
              str(cache1))
        check(cache1.get("age_s") is None, "промах: age_s=null")
        check(cache1.get("exact_only") is False, "обычный вопрос: exact_only=false")
        check(FakeLLM.calls == 1, "промах вызвал модель один раз", str(FakeLLM.calls))
        result1 = first.get("result") or {}
        check(bool(result1.get("answer")) and result1.get("validated") is True,
              "ответ получен и провалидирован", str(result1)[:120])

        second = fc.op_answer(q1, limit=5, max_passages=1)
        cache2 = second.get("cache") or {}
        check(cache2.get("hit") is True, "попадание: cache.hit=true", str(cache2))
        check(isinstance(cache2.get("age_s"), (int, float))
              and float(cache2["age_s"]) >= 0, "попадание: age_s >= 0",
              str(cache2.get("age_s")))
        check(cache2.get("key_rev") == rev1, "попадание: key_rev тот же")
        check(FakeLLM.calls == 1, "попадание НЕ вызывает модель", str(FakeLLM.calls))
        check(canonical(strip_cache(first)) == canonical(strip_cache(second)),
              "попадание побайтово равно полному пути (кроме cache)",
              f"{canonical(strip_cache(first))[:120]} != {canonical(strip_cache(second))[:120]}")

        bait = fc.op_answer("как устроен поиск по корпусу и кеш", limit=5,
                            max_passages=1)
        check((bait.get("cache") or {}).get("hit") is False,
              "другой вопрос → промах", str(bait.get("cache")))
        bait2 = fc.op_answer(q1, limit=3, max_passages=1)
        check((bait2.get("cache") or {}).get("hit") is False,
              "другой limit → промах", str(bait2.get("cache")))
        bait3 = fc.op_answer(q1, limit=5, max_passages=2)
        check((bait3.get("cache") or {}).get("hit") is False,
              "другой max_passages → промах", str(bait3.get("cache")))
        bait4 = fc.op_answer(q1, mode="code", limit=5, max_passages=1)
        check((bait4.get("cache") or {}).get("hit") is False,
              "другой mode → промах", str(bait4.get("cache")))
        ident = fc.op_answer("где определена функция search_corpus", limit=5,
                             max_passages=1)
        check((ident.get("cache") or {}).get("exact_only") is True,
              "вопрос с идентификатором: exact_only=true",
              str(ident.get("cache")))
        calls_before = FakeLLM.calls

        print()
        print("=== 4. Реиндекс: новая ревизия — промах и очистка старых ===")
        (corpus / "src" / "search.py").write_text(
            files["src/search.py"] + "\n\ndef extra_fn():\n    return 1\n",
            encoding="utf-8", newline="\n")
        indexer2 = Indexer(cfg, mode="fast")
        try:
            report2 = indexer2.run(with_vectors=False)
        finally:
            indexer2.close()
        rev2 = str(report2.rev_id or "")
        check(bool(rev2) and rev2 != rev1, "ревизия сменилась",
              f"{rev1} -> {rev2}")
        fc2 = Facade(cfg, tool="selftest", telemetry=False, watch=False)
        try:
            after = fc2.op_answer(q1, limit=5, max_passages=1)
            cache3 = after.get("cache") or {}
            check(cache3.get("hit") is False,
                  "после реиндекса тот же вопрос → промах", str(cache3))
            check(cache3.get("key_rev") == rev2, "key_rev = новая ревизия")
            check(FakeLLM.calls == calls_before + 1,
                  "после реиндекса модель вызвана снова",
                  f"{calls_before} -> {FakeLLM.calls}")
            rows = gen.answer_cache_rows(fc2.control.conn)
            check(rows["by_rev"] == {rev2: 1},
                  "в кэше остались только записи новой ревизии", str(rows))

            print()
            print("=== 5. Отказ модели не кэшируется ===")
            FakeLLM.configured = False
            refuse = fc2.op_answer("как устроен поиск по корпусу и кеш",
                                   limit=5, max_passages=1)
            check((refuse.get("cache") or {}).get("hit") is False,
                  "отказ: cache.hit=false")
            check(bool(refuse.get("error")), "отказ назван ошибкой",
                  str(refuse.get("error"))[:80])
            rows_after = gen.answer_cache_rows(fc2.control.conn)
            check(rows_after["entries"] == rows["entries"],
                  "отказ модели не попал в кэш",
                  f"{rows['entries']} -> {rows_after['entries']}")
            FakeLLM.configured = True

            print()
            print("=== 6. Битая запись кэша не ломает ответ ===")
            from ragraf.mcp_server import build_fingerprint

            good_key, _ = gen.answer_cache_key(
                q1, mode="auto", limit=5, max_passages=1, rev_id=rev2,
                code_fingerprint=build_fingerprint())
            fc2.control.conn.execute(
                "INSERT OR REPLACE INTO answer_cache(key, key_rev,"
                " code_fingerprint, response, created_at) VALUES(?,?,?,?,?)",
                (good_key, rev2, "x", "{битый", 1.0))
            fc2.control.conn.commit()
            calls_now = FakeLLM.calls
            healed = fc2.op_answer(q1, limit=5, max_passages=1)
            check((healed.get("cache") or {}).get("hit") is False,
                  "битая запись → промах, не исключение", str(healed.get("cache")))
            check(FakeLLM.calls == calls_now + 1, "битая запись → полный путь с моделью")
            check(bool((healed.get("result") or {}).get("answer")),
                  "ответ получен несмотря на битую запись")
            again = fc2.op_answer(q1, limit=5, max_passages=1)
            check((again.get("cache") or {}).get("hit") is True,
                  "после исцеления попадание снова работает",
                  str(again.get("cache")))
        finally:
            fc2.close()
    finally:
        fc.close()
        llm_mod.LLMClient = original_llm
finally:
    for name, value in SAVED_ENV.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    shutil.rmtree(TMP, ignore_errors=True)

print()
print(f"итог: пройдено {PASS}, провалено {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
