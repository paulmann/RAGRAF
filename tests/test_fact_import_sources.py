"""Импорт внешних источников в pending-кандидаты фактов."""
from __future__ import annotations

import mailbox
import pathlib
import sqlite3
import sys
import tempfile
from email.message import EmailMessage
from types import SimpleNamespace

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from ragraf.facts import FactError, FactStore  # noqa: E402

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


def code_of(fn, *args, **kwargs) -> str:
    try:
        fn(*args, **kwargs)
    except FactError as exc:
        return exc.code
    return ""


def main() -> int:
    print("=" * 70)
    print("ИМПОРТ ИСТОЧНИКОВ (FACT-IMPORT-SOURCES)")
    print("=" * 70)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-import-"))
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    store = FactStore(SimpleNamespace(conn=conn, cfg=None),
                      session_scope="alpha", actor="tester")
    text_file = tmp / "notes.txt"
    text_file.write_text(
        "Проект использует PostgreSQL 16.\n"
        "\n"
        "Проект использует PostgreSQL 16.\n"
        "Встреча перенесена на пятницу.\n"
        "SECRET_TOKEN=abc\n", encoding="utf-8")
    src = store.source_add(kind="file", locator=str(text_file),
                           consent_ref="internal-note", now=100.0)
    check(src["source_id"] and src["existing"] is False and src["kind"] == "file",
          "source_add создаёт источник file")
    again = store.source_add(kind="file", locator=str(text_file), now=101.0)
    check(again["source_id"] == src["source_id"] and again["existing"] is True,
          "source_add идемпотентен по locator")
    check(code_of(store.source_add, kind="imap", locator="imap://box") == "",
          "imap можно зарегистрировать")
    imap = store.source_add(kind="imap", locator="imap://box", now=102.0)
    check(code_of(store.source_import, source_id=imap["source_id"])
          == "source_unavailable", "imap-импорт называет сетевую границу")

    # Отсечение секрета: подменяем детектор только для этой проверки.
    original_scan = store._scan_secrets
    store._scan_secrets = lambda text: (("test-secret", "ok")
                                        if "SECRET_TOKEN" in text else ("", "ok"))
    res = store.source_import(source_id=src["source_id"], now=200.0)
    store._scan_secrets = original_scan
    check(res["imported"] == 3 and res["duplicates"] == 0 and res["skipped"] == 1,
          "file: 3 кандидата, дубль строки и секрет учтены",
          str(res))
    recall = store.recall(namespace="import", include_pending=True, now=300.0)
    facts = recall["facts"]
    check(len(facts) == 3 and all(f["review_state"] == "pending" for f in facts),
          "кандидаты созданы в pending")
    check(all(f["provenance"]["source_kind"] == "stated" for f in facts),
          "у кандидатов source_kind=stated")
    check(all(f["provenance"]["source_ref"].startswith(src["source_id"] + "#")
              for f in facts), "source_ref = source_id#message_id")
    check(all(f["value"] != "SECRET_TOKEN=abc" for f in facts),
          "секрет не попал в факты")
    check(all(len(f["value"]) <= 500 for f in facts),
          "в факт перенесено утверждение, не полный файл")
    status = store.source_status(source_id=src["source_id"], now=301.0)
    check(status["source_info"]["message_count"] == 4
          and status["source_info"]["imported_count"] == 3,
          "source_status показывает счётчики", str(status["source_info"]))
    res2 = store.source_import(source_id=src["source_id"], now=400.0)
    check(res2["imported"] == 0 and res2["duplicates"] == 3 and res2["skipped"] == 1,
          "повторный импорт дедуплицирует по sha256", str(res2))

    # scope: источник alpha не виден из beta
    beta = FactStore(SimpleNamespace(conn=conn, cfg=None), session_scope="beta")
    check(code_of(beta.source_status, source_id=src["source_id"]) == "scope_violation",
          "чужой источник за границей — scope_violation")
    check(beta.source_status()["total"] == 0, "список источников пуст в beta")

    # mbox: одно письмо с Message-ID и телом
    mbox_path = tmp / "mail.mbox"
    box = mailbox.mbox(str(mbox_path))
    msg = EmailMessage()
    msg["From"] = "Alice <alice@example.test>"
    msg["To"] = "Bob <bob@example.test>"
    msg["Subject"] = "Решение"
    msg["Message-ID"] = "<m1@example.test>"
    msg["Date"] = "Mon, 28 Dec 2026 10:00:00 +0000"
    msg.set_content("Согласовано: релиз выходит во вторник.")
    box.add(msg)
    box.flush()
    box.close()
    msrc = store.source_add(kind="mbox", locator=str(mbox_path), now=500.0)
    mres = store.source_import(source_id=msrc["source_id"], now=501.0)
    mfacts = store.recall(namespace="import", include_pending=True, now=502.0)["facts"]
    mfact = [f for f in mfacts if f["provenance"]["source_ref"].endswith("#m1@example.test")]
    check(mres["imported"] == 1 and len(mfact) == 1
          and "релиз выходит" in mfact[0]["value"],
          "mbox: Message-ID и утверждение из письма", str(mres))
    check(mfact and "alice@example.test" in mfact[0]["provenance"]["author"],
          "mbox: автор сохранён в провенансе")

    # chat-export JSON
    chat_path = tmp / "chat.json"
    chat_path.write_text(
        '[{"id":"c1","from":"Иван","text":"Дедлайн — 15 января."},'
        ' {"id":"c2","text":"Согласование получено."}]', encoding="utf-8")
    csrc = store.source_add(kind="chat-export", locator=str(chat_path), now=600.0)
    cres = store.source_import(source_id=csrc["source_id"], now=601.0)
    check(cres["imported"] == 2, "chat-export: JSON-сообщения импортированы", str(cres))

    # объявления CLI/MCP/baseline
    from ragraf import cli, edition, mcp_server
    check(all(op in cli.OPS for op in ("source_add", "source_import", "source_status")),
          "CLI: операции импорта объявлены")
    names = {item.get("name") for item in mcp_server.TOOLS}
    check(all(name in names for name in
              ("ragraf_source_add", "ragraf_source_import", "ragraf_source_status")),
          "MCP: инструменты импорта объявлены")
    check(all(name in mcp_server._TOOL_META for name in
              ("ragraf_source_add", "ragraf_source_import", "ragraf_source_status")),
          "MCP: метаданные импорта объявлены")
    baseline = edition.load_baseline()
    ops = []
    for feature in baseline.get("features") or []:
        if feature.get("name") == "memory-facts":
            ops = list(feature.get("operations") or [])
    check(all(op in ops for op in ("source_add", "source_import", "source_status")),
          "memory-facts перечисляет операции импорта")
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
