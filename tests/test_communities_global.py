"""Отчёты сообществ верхнего уровня в глобальном поиске (hierarchical-communities, срез 1).

Запуск: python tests/test_communities_global.py

Проверяется поведение, а не наличие полей:

  1. Глобальный вопрос («как устроена…», «архитектур…») при разрешённой
     возможности `community-hierarchy` получает блок `communities_global`
     (уровень верхний, отчёты с title/summary/basis, digest) и строку в limits.
  2. Локальный вопрос и вопрос с литералом в кавычках (naive) блока НЕ получают.
  3. Слова словаря терминов участвуют в подборе: «как устроен слой поиска» →
     matched-слова содержат search («поиск» → search).
  4. Выдача хитов и их оценки обогащением НЕ меняются: та же выдача с отказом
     издания (блок `available=false` с причиной) и с разрешением.
  5. Отказ издания — `available=false` + причина в limits, поиск работает.
  6. Сборка сообществ кэшируется на фасаде по ревизии: две глобальные выдачи —
     один вызов communities.build.
  7. Модуль routing.py отсутствует (Community-сборка) — поиск прежний, без
     исключения и без блока.

Песочница: свой каталог состояния и корпус; живое состояние не трогается.
"""
from __future__ import annotations

import base64
import os
import secrets
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"

PASS = 0
FAIL = 0


def check(condition: bool, title: str, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [OK ] {title}")
    else:
        FAIL += 1
        print(f"  [FAIL] {title} {detail}")


SEARCH_PY = '''"""Поиск по корпусу."""


def search_corpus(query: str) -> list[str]:
    """Ищет документы по запросу."""
    return [query]


def rank_hits(items: list[str]) -> list[str]:
    return items
'''

CACHE_PY = '''"""Кеш ответов."""


def cache_get(key: str) -> str:
    """Читает значение из кеша."""
    return key


def cache_put(key: str, value: str) -> str:
    return value
'''

UTIL_PY = '''"""Общие утилиты."""


def util_join(a: str, b: str) -> str:
    """Склеивает две строки."""
    return a + b
'''

DOCS_MD = """# Заметки о поиске

Поиск по корпусу описан в модуле search. Слой поиска включает кеш и утилиты.
"""


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_comm_global_"))
    (tmp / "catalog").mkdir()
    os.environ["RAGRAF_CATALOG_DIR"] = str(tmp / "catalog")
    os.environ["RAGRAF_HOME"] = str(tmp / "home")
    os.environ["RAGRAF_CONFIG_DIR"] = str(tmp / "config")
    os.environ["RAGRAF_SECRETS_KEY"] = base64.b64encode(
        secrets.token_bytes(32)).decode("ascii")
    os.environ["RAGRAF_AGENT"] = "test-communities-global"

    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))

    from ragraf import communities as cm  # noqa: E402
    from ragraf import edition as edition_mod  # noqa: E402
    from ragraf.config import load as load_config  # noqa: E402
    from ragraf.facade import Facade  # noqa: E402
    from ragraf.indexer import Indexer  # noqa: E402
    from ragraf.init_corpus import create_config  # noqa: E402

    os.environ[edition_mod.LICENSE_ENV] = str(tmp / "absent-machine.license")
    os.environ.pop(edition_mod.DECLARED_ENV, None)
    os.environ.pop(edition_mod.BASELINE_ENV, None)

    print("=" * 78)
    print("0. ПЕСОЧНИЦА: корпус и индекс")
    print("=" * 78)
    corpus = tmp / "corpus"
    (corpus / "src").mkdir(parents=True)
    (corpus / "docs").mkdir()
    (corpus / "src" / "search.py").write_text(SEARCH_PY, encoding="utf-8", newline="\n")
    (corpus / "src" / "cache.py").write_text(CACHE_PY, encoding="utf-8", newline="\n")
    (corpus / "src" / "util.py").write_text(UTIL_PY, encoding="utf-8", newline="\n")
    (corpus / "docs" / "guide.md").write_text(DOCS_MD, encoding="utf-8", newline="\n")

    cfg_path, _scan = create_config(corpus, project="commprobe",
                                    config_path=corpus / "corpus.yaml")
    text = cfg_path.read_text(encoding="utf-8").replace("joern_enabled: true",
                                                        "joern_enabled: false")
    cfg_path.write_text(text, encoding="utf-8", newline="\n")
    cfg = load_config(cfg_path)
    indexer = Indexer(cfg, mode="fast")
    try:
        report = indexer.run(with_vectors=False)
    finally:
        indexer.close()
    check(bool(report.ok) and bool(report.rev_id), "индекс собран",
          f"ok={report.ok} rev={report.rev_id}")

    original_denial = edition_mod.feature_denial

    def allow_hierarchy(feature: str) -> str:
        if feature == "community-hierarchy":
            return ""
        return original_denial(feature)

    def deny_hierarchy(feature: str) -> str:
        if feature == "community-hierarchy":
            return "возможность вне издания (проверка)"
        return original_denial(feature)

    fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
    try:
        # ---- 1. Глобальный вопрос при разрешённой возможности ----
        print()
        print("=" * 78)
        print("1. ГЛОБАЛЬНЫЙ ВОПРОС ПОЛУЧАЕТ ОТЧЁТЫ ВЕРХНЕГО УРОВНЯ")
        print("=" * 78)
        edition_mod.feature_denial = allow_hierarchy
        try:
            global_q = "как устроена архитектура подсистемы поиска"
            body = fc.op_search(global_q, limit=5)
        finally:
            edition_mod.feature_denial = original_denial
        block = body.get("communities_global")
        check(isinstance(block, dict) and block.get("available") is True,
              "блок communities_global приложен и доступен", str(block)[:120])
        items = (block or {}).get("items") or []
        check(bool(items), "в блоке есть отчёты сообществ", str(len(items)))
        check(isinstance((block or {}).get("level"), int)
              and 0 <= int(block["level"]) <= 2
              and bool((block or {}).get("digest")),
              "назван уровень и отпечаток сборки",
              str({k: block.get(k) for k in ("level", "digest", "communities")}))
        first = items[0] if items else {}
        check(bool(first.get("title")) and bool(first.get("summary"))
              and bool(first.get("basis")),
              "отчёт несёт title, summary и basis", str(first)[:160])
        check(any("глобальный вопрос: приложены отчёты сообществ" in str(x)
                  for x in body.get("limits") or []),
              "limits называют приложенные отчёты",
              str(body.get("limits"))[-160:])

        # ---- 2. Локальный и naive вопросы блока не получают ----
        print()
        print("=" * 78)
        print("2. ЛОКАЛЬНЫЙ ВОПРОС И ЛИТЕРАЛ В КАВЫЧКАХ — БЕЗ БЛОКА")
        print("=" * 78)
        edition_mod.feature_denial = allow_hierarchy
        try:
            local_body = fc.op_search("где определяется search_corpus", limit=5)
            naive_body = fc.op_search('найди "как устроен слой поиска"', limit=5)
        finally:
            edition_mod.feature_denial = original_denial
        check("communities_global" not in local_body,
              "локальный вопрос («где») блока не получает",
              str(local_body.get("communities_global"))[:80])
        check("communities_global" not in naive_body,
              "литерал в кавычках (naive) блока не получает",
              str(naive_body.get("communities_global"))[:80])

        # ---- 3. Слова словаря терминов участвуют в подборе ----
        print()
        print("=" * 78)
        print("3. СЛОВАРЬ ТЕРМИНОВ: «поиск» → search В matched-словах")
        print("=" * 78)
        edition_mod.feature_denial = allow_hierarchy
        try:
            glossary_body = fc.op_search("как устроен слой поиска", limit=5)
        finally:
            edition_mod.feature_denial = original_denial
        gblock = glossary_body.get("communities_global") or {}
        words = gblock.get("matched_tokens") or []
        check("search" in words,
              "слово search из словаря терминов сработало", str(words))
        check(any((item.get("matched_members") or 0) >= 1
                  for item in gblock.get("items") or []),
              "matched_members считает участников по пути",
              str([i.get("matched_members") for i in gblock.get("items") or []]))

        # ---- 4. Выдача хитов не меняется обогащением ----
        print()
        print("=" * 78)
        print("4. ХИТЫ НЕ МЕНЯЮТСЯ: С ОТКАЗОМ ИЗДАНИЯ ОНИ ТЕ ЖЕ")
        print("=" * 78)
        edition_mod.feature_denial = allow_hierarchy
        try:
            allowed = fc.op_search("как устроена архитектура подсистемы поиска", limit=5)
        finally:
            edition_mod.feature_denial = original_denial
        edition_mod.feature_denial = deny_hierarchy
        try:
            denied = fc.op_search("как устроена архитектура подсистемы поиска", limit=5)
        finally:
            edition_mod.feature_denial = original_denial

        def hits_of(payload: dict) -> list[tuple]:
            return [(item.get("chunk_id"), item.get("path"), item.get("score"))
                    for item in payload.get("result") or []]

        check(hits_of(allowed) == hits_of(denied),
              "состав и порядок хитов одинаковы с отчётами и без них",
              f"{len(hits_of(allowed))} против {len(hits_of(denied))}")
        dblock = denied.get("communities_global") or {}
        check(dblock.get("available") is False and bool(dblock.get("reason")),
              "отказ издания: available=false с причиной",
              str(dblock)[:140])
        check(any("отчёты сообществ не приложены" in str(x)
                  for x in denied.get("limits") or []),
              "отказ издания назван в limits",
              str(denied.get("limits"))[-160:])

        # ---- 5. Сборка сообществ кэшируется на ревизию ----
        print()
        print("=" * 78)
        print("5. КЭШ СБОРКИ: ДВЕ ГЛОБАЛЬНЫЕ ВЫДАЧИ — ОДИН build")
        print("=" * 78)
        calls = {"n": 0}
        real_build = cm.build

        def counting_build(*args, **kwargs):
            calls["n"] += 1
            return real_build(*args, **kwargs)

        cm.build = counting_build  # type: ignore[assignment]
        fc._communities_cache = None  # type: ignore[attr-defined]
        edition_mod.feature_denial = allow_hierarchy
        try:
            fc.op_search("как устроена архитектура подсистемы", limit=3)
            fc.op_search("как устроен слой кеша ответов", limit=3)
        finally:
            edition_mod.feature_denial = original_denial
            cm.build = real_build  # type: ignore[assignment]
        check(calls["n"] == 1, "build сообществ вызван один раз на две выдачи",
              str(calls))

        # ---- 6. Модуля routing нет (Community-сборка) — поиск прежний ----
        print()
        print("=" * 78)
        print("6. БЕЗ МОДУЛЯ routing ПОИСК ОСТАЁТСЯ ПРЕЖНИМ")
        print("=" * 78)
        saved = sys.modules.get("ragraf.routing")
        sys.modules["ragraf.routing"] = None  # type: ignore[assignment]
        edition_mod.feature_denial = allow_hierarchy
        try:
            norouting = fc.op_search("как устроена архитектура подсистемы поиска", limit=5)
            failed = False
        except Exception as exc:  # noqa: BLE001
            norouting = {}
            failed = True
            check(False, "поиск без routing.py не падает", f"{type(exc).__name__}: {exc}")
        finally:
            edition_mod.feature_denial = original_denial
            if saved is None:
                sys.modules.pop("ragraf.routing", None)
            else:
                sys.modules["ragraf.routing"] = saved
        if not failed:
            check("communities_global" not in norouting,
                  "без routing.py блока нет", str(norouting.get("communities_global"))[:80])
            check(hits_of(norouting) == hits_of(denied),
                  "без routing.py хиты те же, что раньше", str(len(hits_of(norouting))))
    finally:
        edition_mod.feature_denial = original_denial
        fc.close()

    print()
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
