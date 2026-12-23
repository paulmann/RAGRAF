"""Экспорт фактов и физическое стирание с бэкапом и аудитом (fact-export-erase).

Проверяется поведение:

  1. `export` отдаёт все строки и версии с провенансом (`facts` + `history`),
     порядок детерминирован, фильтры `fact_id`/`subject`/`namespace`, забытый
     факт остаётся в экспорте с `is_deleted=1`.
  2. `erase` без причины — `reason_required`; без области — `scope_required`;
     без `confirm` — `confirmation_required` со счётом и НИЧЕГО не удалено.
  3. `erase(confirm=True)`: строки `fact` и `fact_history` удалены, `recall` и
     `history` их не находят, FTS чист (`residual_fts == 0`, поиск пуст),
     бэкап-файл создан и содержит стёртые строки, заметка-аудит `fact_erase`
     названа (стёрто N, основание, кто).
  4. Область: стирание по `subject` не задевает чужой субъект; по `namespace`
     — чужой namespace; повторное стирание идемпотентно (0/0).
  5. Приманки: недоступный каталог бэкапа → `backup_failed`, ничего не
     удалено; `forget` по-прежнему мягкий (строка осталась).
  6. Права: `ragraf_fact_erase` — `admin` (операция чтения его не выполнит),
     `ragraf_fact_export` — чтение.
  7. Объявления: CLI `OPS`, MCP `TOOLS`, список операций `memory-facts` в
     `edition_baseline.json`.
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import sys
import tempfile
import types

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import access as access_mod  # noqa: E402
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


def new_store(tmp: pathlib.Path | None = None) -> facts_mod.FactStore:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    cfg = types.SimpleNamespace(ragraf_dir=tmp) if tmp is not None else None
    return facts_mod.FactStore(types.SimpleNamespace(conn=conn, cfg=cfg))


def base(**extra):
    payload = dict(subject="тема", predicate="свойство", value="v1",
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


def test_export() -> None:
    store = new_store()
    first = store.store(**base())
    second = store.store(**base(subject="другая", value="v2", now=1000.0))
    store.replace(fact_id=first["fact_id"], value="v1b", reason="уточнение",
                  now=2000.0)
    store.forget(fact_id=second["fact_id"], reason="устарело", now=2500.0)
    data = store.export()
    check(data["total_facts"] == 2 and data["total_history"] == 2,
          "экспорт видит обе строки и обе версии истории",
          f"{data['total_facts']}/{data['total_history']}")
    row = data["facts"][0]
    check(row["source_ref"] == "docs/TZ.md:12" and row["source_kind"] == "stated"
          and row["value"] in ("v1b", "v2"),
          "экспорт несёт провенанс и значение", str(row)[:160])
    hist = [h for h in data["history"] if h["reason"] == "уточнение"][0]
    check(hist["reason"] == "уточнение" and hist["superseded_by"]
          and "source_ref" in hist and "valid_from" in hist,
          "история в экспорте несёт причину, superseded_by, источник и интервал",
          str(hist)[:200])
    forgotten = [f for f in data["facts"] if int(f["is_deleted"]) == 1]
    check(len(forgotten) == 1,
          "забытый факт остаётся в экспорте с is_deleted=1", str(len(forgotten)))
    check(store.export() == data, "порядок экспорта детерминирован")
    by_subject = store.export(subject="тема")
    check(by_subject["total_facts"] == 1 and by_subject["total_history"] == 1,
          "фильтр subject", str(by_subject["total_facts"]))
    by_id = store.export(fact_id=first["fact_id"])
    check(by_id["total_facts"] == 1 and by_id["total_history"] == 1,
          "фильтр fact_id", str(by_id["total_facts"]))
    check(store.export(namespace="нет-такого")["total_facts"] == 0,
          "пустой срез — не ошибка")
    check(store.export(namespace="default")["total_facts"] == 2,
          "фильтр namespace")


def test_erase_guards() -> None:
    store = new_store()
    store.store(**base())
    check(code_of(store.erase, subject="тема") == "reason_required",
          "без причины — reason_required")
    check(code_of(store.erase, reason="основание") == "scope_required",
          "без области — scope_required")
    check(code_of(store.erase, subject="тема", reason="основание")
          == "confirmation_required",
          "без confirm — confirmation_required")
    try:
        store.erase(subject="тема", reason="основание")
    except facts_mod.FactError as exc:
        detail = dict(exc.detail or {})
        check(detail.get("facts") == 1 and detail.get("history") == 0
              and detail.get("fact_ids"),
              "отказ называет объём и id", str(detail))
    check(store.recall(now=2000.0)["total"] == 1,
          "без confirm ничего не удалено")


def test_erase_confirm() -> None:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-erase-"))
    store = new_store(tmp)
    made = store.store(**base())
    store.replace(fact_id=made["fact_id"], value="v1b", reason="уточнение",
                  now=2000.0)
    result = store.erase(subject="тема", reason="право на забвение",
                         confirm=True, by="tester", now=3000.0)
    check(result["erased"] is True and result["facts"] == 1
          and result["history"] == 1,
          "стёрто 1 факт и 1 строка истории",
          f"{result['facts']}/{result['history']}")
    check(result["residual_fts"] == 0, "остатков в FTS нет",
          str(result["residual_fts"]))
    fts_left = store.conn.execute(
        "SELECT COUNT(*) FROM fact_fts WHERE fact_id = ?",
        (made["fact_id"],)).fetchone()[0]
    check(int(fts_left) == 0, "в fact_fts строки нет", str(fts_left))
    check(store.recall(now=4000.0)["total"] == 0, "recall не находит стёртый факт")
    check(code_of(store.history, fact_id=made["fact_id"]) == "fact_not_found",
          "history не находит стёртый факт")
    backup = pathlib.Path(result["backup"])
    check(backup.is_file() and "facts-erase-" in backup.name,
          "бэкап-файл создан в каталоге backups", str(result["backup"]))
    payload = json.loads(backup.read_text(encoding="utf-8"))
    check(len(payload["facts"]) == 1 and len(payload["history"]) == 1
          and payload["reason"] == "право на забвение",
          "бэкап содержит стёртые строки и основание",
          str({k: payload.get(k) for k in ("facts", "history")})[:120])
    note = store.conn.execute(
        "SELECT text, task, agent FROM note WHERE task = 'fact_erase' "
        "ORDER BY rowid DESC LIMIT 1").fetchone()
    check(note is not None and "стёрто 1 фактов" in str(note["text"])
          and "право на забвение" in str(note["text"])
          and str(note["agent"]) == "tester",
          "аудит-заметка fact_erase: N, основание, кто",
          str(dict(note)) if note is not None else "нет заметки")
    check(not result["audit_error"], "аудит записан без ошибки",
          str(result["audit_error"]))


def test_scope_isolation() -> None:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-erase-"))
    store = new_store(tmp)
    theme = store.store(**base())
    other = store.store(**base(subject="другая", value="v2", now=1000.0))
    ns = store.store(**base(subject="тема", value="v3", namespace="other",
                            now=1000.0))
    result = store.erase(subject="тема", namespace="default",
                         reason="уборка", confirm=True, now=3000.0)
    check(result["facts"] == 1 and result["fact_ids"] == [theme["fact_id"]],
          "стёрт только свой субъект в своём namespace", str(result["fact_ids"]))
    left = {f["fact_id"] for f in store.recall(now=4000.0)["facts"]}
    check(other["fact_id"] in left and ns["fact_id"] in left,
          "чужой субъект и чужой namespace не задеты", str(sorted(left)))
    again = store.erase(subject="тема", namespace="default", reason="повтор",
                        confirm=True, now=4000.0)
    check(again["facts"] == 0 and again["history"] == 0,
          "повторное стирание идемпотентно (0/0)")
    store.erase(namespace="other", reason="весь namespace", confirm=True, now=5000.0)
    check({f["fact_id"] for f in store.recall(now=6000.0)["facts"]} == {other["fact_id"]},
          "стирание по namespace уносит только его")


def test_backup_failure_and_forget() -> None:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-erase-"))
    blocker = tmp / "blocker"
    blocker.write_text("не каталог", encoding="utf-8")
    store = new_store(tmp)
    made = store.store(**base())
    code = code_of(store.erase, subject="тема", reason="уборка", confirm=True,
                   backup_dir=blocker, now=3000.0)
    check(code == "backup_failed", "недоступный каталог бэкапа — backup_failed", code)
    check(store.recall(now=4000.0)["total"] == 1,
          "при отказе бэкапа ничего не удалено")
    soft = store.forget(fact_id=made["fact_id"], reason="мягко", now=2500.0)
    row = store.conn.execute(
        "SELECT is_deleted FROM fact WHERE fact_id = ?", (made["fact_id"],)).fetchone()
    check(soft["deleted"] is True and row is not None and int(row[0]) == 1,
          "forget по-прежнему мягкий: строка осталась с is_deleted=1")


def test_rights_and_declared() -> None:
    check(access_mod.required_scope("ragraf_fact_erase") == "admin",
          "стирание требует admin",
          access_mod.required_scope("ragraf_fact_erase"))
    allowed_read, need, _why = access_mod.scope_allows(
        {"read"}, "ragraf_fact_erase")
    check(allowed_read is False and need == "admin",
          "доступ read стирание не выполняет")
    check(access_mod.scope_allows({"admin"}, "ragraf_fact_erase")[0] is True,
          "доступ admin стирание выполняет")
    check(access_mod.required_scope("ragraf_fact_export") == "read",
          "экспорт — чтение", access_mod.required_scope("ragraf_fact_export"))
    from ragraf import cli, edition, mcp_server
    check("fact_export" in cli.OPS and "fact_erase" in cli.OPS,
          "CLI: операции объявлены в OPS")
    names = {item.get("name") for item in mcp_server.TOOLS}
    check("ragraf_fact_export" in names and "ragraf_fact_erase" in names,
          "MCP: инструменты объявлены")
    baseline = edition.load_baseline()
    ops = []
    for feature in baseline.get("features") or []:
        if feature.get("name") == "memory-facts":
            ops = list(feature.get("operations") or [])
    check("fact_export" in ops and "fact_erase" in ops,
          "memory-facts перечисляет обе операции", str(ops[-3:]))


def main() -> int:
    print("=" * 70)
    print("ЭКСПОРТ И ФИЗИЧЕСКОЕ СТИРАНИЕ ФАКТОВ (FACT-EXPORT-ERASE)")
    print("=" * 70)
    for fn in (test_export, test_erase_guards, test_erase_confirm,
               test_scope_isolation, test_backup_failure_and_forget,
               test_rights_and_declared):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
