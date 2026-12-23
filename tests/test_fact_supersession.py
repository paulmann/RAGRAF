"""Замена факта с причиной, `superseded_by` и отчёт противоречий (fact-supersession).

Проверяется поведение:

  1. `supersede` без причины — отказ `reason_required`, строка не изменена.
  2. `supersede` с причиной: версия +1, в истории прежней версии — `reason` и
     `superseded_by = "{id}:v{версия}"`, `history()` и ответ несут ссылку.
  3. `valid_to` закрывает интервал нового значения (полуоткрытый); до даты
     `asof` видит новое значение, с даты — уже нет; неразобранная дата или
     `valid_to <= now` — `bad_date`.
  4. `replace` без причины работает по-прежнему и тоже пишет `superseded_by`.
  5. Противоречие при записи: тот же субъект, близкий предикат, другое
     значение, уверенность >= 0.8 — без `reason` отказ `reason_required` с
     конфликтующим фактом в детали; с причиной факт пишется.
  6. Приманки правила: равное значение, низкая уверенность (< 0.8), далёкий
     предикат, другой namespace — причины не требуют; занятый ключ —
     по-прежнему `fact_exists`, а не `reason_required`.
  7. Отчёт противоречий: пара с близкими предикатами >= 0.8; не берёт
     низкую уверенность, равные значения, далёкие предикаты и забытые
     факты; фильтры, порог, детерминированный порядок, `bad_confidence`.
  8. Миграция: старая база без `superseded_by`/`reason` открывается, колонки
     добавлены, старые строки целы, `history()` не падает.
  9. Объявления: операции в CLI `OPS` и MCP `TOOLS`, схемы несут `valid_to` и
     `reason`.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys
import types

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import facts as facts_mod  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def new_store() -> facts_mod.FactStore:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    return facts_mod.FactStore(types.SimpleNamespace(conn=conn))


def base(**extra):
    payload = dict(subject="услуга", predicate="цена", value="100 руб",
                   source_kind="stated", source_ref="docs/TZ.md:12",
                   confidence=0.9, now=1000.0)
    payload.update(extra)
    return payload


def code_of(fn, *args, **kwargs) -> str:
    try:
        fn(*args, **kwargs)
    except facts_mod.FactError as exc:
        return exc.code
    return ""


def test_reason_required_on_store() -> None:
    store = new_store()
    first = store.store(**base())
    code = code_of(store.store, **base(predicate="цена за штуку", value="120 руб",
                                       now=2000.0))
    check(code == "reason_required",
          "близкий предикат, другое значение, 0.9 — reason_required", code)
    check(store.recall(now=2000.0)["total"] == 1, "после отказа строка не записана")
    try:
        store.store(**base(predicate="Цена за штуку", value="120 руб", now=2000.0))
    except facts_mod.FactError as exc:
        detail = dict(exc.detail or {})
        check(detail.get("conflict_fact_id") == first["fact_id"]
              and detail.get("conflict_predicate") == "цена",
              "деталь отказа называет конфликтующий факт", str(detail))
    made = store.store(**base(predicate="цена за штуку", value="120 руб",
                              reason="уточнение единицы", now=2000.0))
    check(made.get("reason") == "уточнение единицы"
          and store.recall(now=2000.0)["total"] == 2,
          "с причиной факт пишется, причина в ответе", str(made.get("reason")))


def test_bait_rules() -> None:
    store = new_store()
    store.store(**base(subject="услуга", predicate="цена", value="100 руб"))
    same = store.store(**base(subject="услуга", predicate="цена оптовая",
                              value="100 руб", now=2000.0))
    check(same["value"] == "100 руб", "равное значение причины не требует")
    store.store(**base(subject="товар", predicate="масса", value="1 кг"))
    low = store.store(**base(subject="товар", predicate="масса нетто",
                             value="0.9 кг", confidence=0.6,
                             source_kind="derived", source_ref="", now=2000.0))
    check(low["value"] == "0.9 кг", "уверенность < 0.8 причины не требует")
    store.store(**base(subject="стол", predicate="цвет", value="белый"))
    far = store.store(**base(subject="стол", predicate="размер", value="120 см",
                             now=2000.0))
    check(far["value"] == "120 см", "далёкий предикат — не противоречие")
    other = store.store(**base(subject="услуга", predicate="цена",
                               value="200 руб", namespace="other", now=2000.0))
    check(other["namespace"] == "other", "другой namespace — свой ключ и своё правило")
    check(code_of(store.store, **base(now=2000.0)) == "fact_exists",
          "занятый ключ — по-прежнему fact_exists")
    check(facts_mod._predicates_close("Цена", "цена за штуку")
          and facts_mod._predicates_close("цена_за_штуку", "цена за штуку")
          and not facts_mod._predicates_close("цвет", "размер"),
          "близость предикатов: регистр/подчёркивания/префикс слова")


def test_supersede_with_reason() -> None:
    store = new_store()
    made = store.store(**base())
    code = code_of(store.supersede, fact_id=made["fact_id"], value="110 руб",
                   reason="", now=2000.0)
    check(code == "reason_required", "supersede без причины — reason_required", code)
    check(store.recall(now=2000.0)["facts"][0]["value"] == "100 руб",
          "после отказа значение не изменено")
    done = store.supersede(fact_id=made["fact_id"], value="110 руб",
                           reason="пересмотр прайса", now=2000.0)
    check(done["version"] == 2 and done["previous_version"] == 1,
          "новая версия 2", str(done["version"]))
    check(done["superseded_by"] == f"{made['fact_id']}:v2",
          "ответ называет superseded_by", str(done.get("superseded_by")))
    check(done["valid_to"] is None, "без valid_to значение бессрочно")
    hist = store.history(fact_id=made["fact_id"])
    version_one = hist["versions"][0]
    check(version_one["reason"] == "пересмотр прайса"
          and version_one["superseded_by"] == f"{made['fact_id']}:v2",
          "история хранит reason и superseded_by", str(version_one))
    check(hist["active_version"] == 2, "активная версия — 2",
          str(hist["active_version"]))


def test_valid_to() -> None:
    store = new_store()
    made = store.store(**base(now=1000.0))
    done = store.supersede(fact_id=made["fact_id"], value="110 руб",
                           reason="акция до конца года", valid_to="2026-12-31",
                           now=2000.0)
    end = facts_mod._parse_moment("2026-12-31")
    check(done["valid_to"] == end, "valid_to разобран в момент", str(done["valid_to"]))
    before = store.asof(at=end - 1.0, subject="услуга")["facts"]
    after = store.asof(at=end, subject="услуга")["facts"]
    check(any(item["value"] == "110 руб" for item in before)
          and not any(item["value"] == "110 руб" for item in after),
          "новое значение действует до valid_to (полуоткрытый интервал)",
          f"{[i['value'] for i in before]} -> {[i['value'] for i in after]}")
    code = code_of(store.replace, fact_id=made["fact_id"], value="90 руб",
                   valid_to="1970-01-01", now=3000.0)
    check(code == "bad_date", "valid_to не позже момента замены — bad_date", code)
    code = code_of(store.replace, fact_id=made["fact_id"], value="90 руб",
                   valid_to="не дата", now=3000.0)
    check(code == "bad_date", "неразобранный valid_to — bad_date", code)


def test_replace_keeps_contract() -> None:
    store = new_store()
    made = store.store(**base())
    done = store.replace(fact_id=made["fact_id"], value="120 руб", now=2000.0)
    check(done["version"] == 2 and done["reason"] == "",
          "replace без причины работает по-прежнему")
    check(done.get("superseded_by") == f"{made['fact_id']}:v2",
          "replace тоже пишет superseded_by")
    hist = store.history(fact_id=made["fact_id"])
    check(hist["versions"][0]["superseded_by"] == f"{made['fact_id']}:v2",
          "история после replace несёт superseded_by")


def test_contradictions_report() -> None:
    store = new_store()
    price = store.store(**base(subject="услуга", predicate="цена", value="100 руб"))
    unit = store.store(**base(subject="услуга", predicate="цена за штуку",
                              value="120 руб", reason="уточнение единицы"))
    store.store(**base(subject="услуга", predicate="срок", value="3 дня"))
    store.store(**base(subject="товар", predicate="масса", value="1 кг"))
    store.store(**base(subject="товар", predicate="масса нетто", value="0.9 кг",
                       confidence=0.5, source_kind="derived", source_ref=""))
    store.store(**base(subject="стол", predicate="цвет", value="белый"))
    store.store(**base(subject="стол", predicate="цвет корпуса", value="белый"))
    old = store.store(**base(subject="окно", predicate="ширина", value="1 м"))
    store.store(**base(subject="окно", predicate="ширина проёма", value="1.2 м",
                       reason="другой замер"))
    store.forget(fact_id=old["fact_id"], reason="замер неверен", now=2000.0)
    data = store.contradictions()
    pairs = data["pairs"]
    check(data["total"] == 1 and len(pairs) == 1,
          "найдена одна пара противоречия", str(data["total"]))
    pair = pairs[0]
    ids = {pair["a"]["fact_id"], pair["b"]["fact_id"]}
    check(ids == {price["fact_id"], unit["fact_id"]},
          "пара — цена / цена за штуку", str(ids))
    check(pair["subject"] == "услуга"
          and pair["a"]["source_ref"] == "docs/TZ.md:12"
          and isinstance(pair["a"].get("confidence"), float),
          "у пары есть субъект и провенанс обоих фактов", str(pair)[:160])
    again = store.contradictions()
    check(again["pairs"] == pairs, "порядок пар детерминирован")
    check(store.contradictions(subject="товар")["total"] == 0,
          "фильтр subject: низкая уверенность не пара")
    check(store.contradictions(namespace="other")["total"] == 0,
          "фильтр namespace")
    check(store.contradictions(min_confidence=1.0)["total"] == 0,
          "порог 1.0 — пара не проходит")
    check(code_of(store.contradictions, min_confidence=1.5) == "bad_confidence",
          "порог вне 0..1 — bad_confidence")


def test_migration() -> None:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE fact (fact_id TEXT PRIMARY KEY, namespace TEXT NOT NULL,
            subject TEXT NOT NULL, predicate TEXT NOT NULL,
            object_value TEXT NOT NULL, confidence REAL NOT NULL DEFAULT 1.0,
            tags TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1,
            created_at REAL NOT NULL, updated_at REAL NOT NULL, expires_at REAL,
            is_deleted INTEGER NOT NULL DEFAULT 0, path TEXT NOT NULL DEFAULT '',
            rev_id TEXT NOT NULL DEFAULT '', agent TEXT NOT NULL DEFAULT '',
            task TEXT NOT NULL DEFAULT '');
        CREATE TABLE fact_history (history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            fact_id TEXT NOT NULL, version INTEGER NOT NULL, namespace TEXT NOT NULL,
            subject TEXT NOT NULL, predicate TEXT NOT NULL,
            object_value TEXT NOT NULL, confidence REAL NOT NULL,
            tags TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL,
            superseded_at REAL NOT NULL, action TEXT NOT NULL);
        INSERT INTO fact(fact_id, namespace, subject, predicate, object_value,
            confidence, version, created_at, updated_at)
            VALUES('old1', 'default', 's', 'p', 'v', 0.9, 1, 100.0, 100.0);
        INSERT INTO fact_history(fact_id, version, namespace, subject, predicate,
            object_value, confidence, created_at, superseded_at, action)
            VALUES('old1', 1, 'default', 's', 'p', 'v0', 0.9, 10.0, 20.0, 'replaced');
        """)
    store = facts_mod.FactStore(types.SimpleNamespace(conn=conn))
    fact_cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(fact)")}
    hist_cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(fact_history)")}
    check("reason" in fact_cols and "superseded_by" in hist_cols,
          "миграция: колонки reason и superseded_by добавлены")
    hist = store.history(fact_id="old1")
    check(hist["total"] == 1 and hist["versions"][0]["superseded_by"] == ""
          and hist["versions"][0]["reason"] == "",
          "старая строка истории жива, новые поля пустые", str(hist["versions"][0]))
    made = store.store(**base(subject="новая", predicate="тема", value="v",
                              now=500.0))
    check(made.get("reason") == "" and store.recall(now=600.0)["total"] == 2,
          "старая база принимает новую запись")


def test_declared() -> None:
    from ragraf import cli, mcp_server
    check("fact_supersede" in cli.OPS and "fact_contradictions" in cli.OPS,
          "CLI: операции объявлены в OPS")
    tools = {item.get("name"): item for item in mcp_server.TOOLS}
    check("ragraf_fact_supersede" in tools and "ragraf_fact_contradictions" in tools,
          "MCP: инструменты объявлены")
    props = tools["ragraf_fact_supersede"]["inputSchema"]["properties"]
    check("valid_to" in props and "reason" in props,
          "MCP: схема supersede несёт reason и valid_to")
    check("valid_to" in tools["ragraf_fact_replace"]["inputSchema"]["properties"],
          "MCP: схема replace несёт valid_to")
    check("reason" in tools["ragraf_fact_store"]["inputSchema"]["properties"],
          "MCP: схема store несёт reason")


def main() -> int:
    print("=" * 70)
    print("ЗАМЕНА С ПРИЧИНОЙ, SUPERSEDED_BY И ПРОТИВОРЕЧИЯ (FACT-SUPERSESSION)")
    print("=" * 70)
    for fn in (test_reason_required_on_store, test_bait_rules,
               test_supersede_with_reason, test_valid_to,
               test_replace_keeps_contract, test_contradictions_report,
               test_migration, test_declared):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
