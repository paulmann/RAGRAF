# -*- coding: utf-8 -*-
"""stale-tool-authority-mcp: что расширилось в схеме инструмента после пина.

Запуск: python tests/test_stale_tool_authority.py

Проверяется:
  1. `schema_delta` различает расширение (новый аргумент, снятое обязательное,
     расширенный enum), сужение (обратное), смешанное, прочее изменение,
     неизменность; порядок ключей не важен; форма без старой — `unknown` с
     причиной, а не «same».
  2. `approve` сохраняет форму подтверждённого описания (`op_pin.form_json`);
     старый журнал получает колонку догоняющей миграцией.
  3. `status` на расхождении называет, ЧТО изменилось: `schema` у mismatch,
     `schema_warnings`, `totals_tools.expanded`, строка в `limits`
     «одобрение устарело»; сужение expansion-предупреждения не даёт.
  4. Переподтверждение обновляет форму и убирает предупреждение.
  5. `unknown` (старый пин без формы) назван отдельно и не выдуман.

Песочница: свой временный каталог; живое состояние не трогается.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import pin as pin_mod  # noqa: E402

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


MCP_V1 = '''TOOLS = [
    {
        "name": "ragraf_alpha_tool",
        "description": "поиск",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "запрос"},
                "kind": {"type": "string", "enum": ["code", "docs"]},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_beta_tool",
        "description": "другой",
        "inputSchema": {"type": "object", "properties": {"flag": {"type": "boolean"}}},
    },
]

_TOOL_META = {
    "ragraf_alpha_tool": {"title": "Поиск", "readOnlyHint": True,
                          "destructiveHint": False, "idempotentHint": True},
    "ragraf_beta_tool": {"title": "Флаг", "readOnlyHint": False,
                         "destructiveHint": False, "idempotentHint": True},
}
'''


def make_corpus(base: pathlib.Path, mcp_text: str) -> pathlib.Path:
    root = base / f"corpus-{abs(hash(mcp_text)) % 100000}"
    (root / "src" / "ragraf").mkdir(parents=True, exist_ok=True)
    (root / "src" / "ragraf" / "mcp_server.py").write_text(mcp_text, encoding="utf-8")
    return root


def main() -> int:
    print("=== 1. schema_delta: классы изменений формы ===")
    old = {"name": "t", "schema": {"type": "object", "properties": {
        "query": {"type": "string"},
        "kind": {"type": "string", "enum": ["a", "b"]},
    }, "required": ["query"], "additionalProperties": False}, "annotations": {}}
    same = json.loads(json.dumps(old))
    d = pin_mod.schema_delta(old, same)
    check(d["classification"] == "same" and d["expanded"] is False,
          "без изменений — same", str(d)[:100])

    added = json.loads(json.dumps(old))
    added["schema"]["properties"]["depth"] = {"type": "integer"}
    d = pin_mod.schema_delta(old, added)
    check(d["classification"] == "expanded" and d["expanded"] is True,
          "новый аргумент → expanded", str(d["classification"]))
    check(any(ev["kind"] == "added" and ev["path"] == "schema.properties.depth"
              for ev in d["events"]), "событие: добавлено schema.properties.depth",
          str(d["events"]))
    check("schema.properties.depth" in d["summary"], "сводка называет аргумент",
          d["summary"])

    relaxed = json.loads(json.dumps(old))
    relaxed["schema"]["required"] = []
    d = pin_mod.schema_delta(old, relaxed)
    check(d["classification"] == "expanded"
          and any(ev["kind"] == "required_removed" for ev in d["events"]),
          "снято обязательное → expanded", str(d["events"]))

    wider_enum = json.loads(json.dumps(old))
    wider_enum["schema"]["properties"]["kind"]["enum"].append("themes")
    d = pin_mod.schema_delta(old, wider_enum)
    check(d["classification"] == "expanded"
          and any(ev["kind"] == "enum_added" and ev["new"] == "themes"
                  for ev in d["events"]), "расширен enum → expanded",
          str(d["events"]))

    narrower = json.loads(json.dumps(old))
    narrower["schema"]["properties"].pop("kind")
    d = pin_mod.schema_delta(old, narrower)
    check(d["classification"] == "contracted" and d["expanded"] is False,
          "убран аргумент → contracted", str(d["classification"]))

    tighter = json.loads(json.dumps(old))
    tighter["schema"]["required"] = ["query", "kind"]
    d = pin_mod.schema_delta(old, tighter)
    check(d["classification"] == "contracted"
          and any(ev["kind"] == "required_added" for ev in d["events"]),
          "новое обязательное → contracted", str(d["events"]))

    narrower_enum = json.loads(json.dumps(old))
    narrower_enum["schema"]["properties"]["kind"]["enum"] = ["a"]
    d = pin_mod.schema_delta(old, narrower_enum)
    check(d["classification"] == "contracted"
          and any(ev["kind"] == "enum_removed" for ev in d["events"]),
          "сужен enum → contracted", str(d["events"]))

    both = json.loads(json.dumps(added))
    both["schema"]["properties"].pop("kind")
    d = pin_mod.schema_delta(old, both)
    check(d["classification"] == "mixed" and d["expanded"] is True,
          "добавлено и убрано → mixed (расширение есть)", str(d["classification"]))

    typed = json.loads(json.dumps(old))
    typed["schema"]["properties"]["query"]["type"] = "integer"
    d = pin_mod.schema_delta(old, typed)
    check(d["classification"] == "changed"
          and any(ev["kind"] == "changed" and ev["path"] == "schema.properties.query.type"
                  for ev in d["events"]), "смена типа → changed", str(d["events"]))

    reordered = {"name": old["name"], "annotations": {}, "schema": {
        "type": "object", "additionalProperties": False, "required": ["query"],
        "properties": {"kind": {"enum": ["a", "b"], "type": "string"},
                       "query": {"type": "string"}}}}
    check(pin_mod.schema_delta(old, reordered)["classification"] == "same",
          "порядок ключей на класс не влияет")

    ann = json.loads(json.dumps(old))
    ann["annotations"] = {"destructiveHint": True}
    d = pin_mod.schema_delta(old, ann)
    check(d["classification"] == "changed"
          and any(a["flag"] == "destructiveHint" for a in d["annotations_changed"])
          and "destructiveHint" in d["summary"],
          "смена пометки destructiveHint названа", str(d)[:140])

    d = pin_mod.schema_delta(None, added)
    check(d["classification"] == "unknown" and "не сохранена" in d["reason"],
          "нет прежней формы — unknown с причиной", str(d))

    print("\n=== 2. Песочница: approve хранит форму, status называет расширение ===")
    base = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-stale-tool-"))
    v1 = make_corpus(base, MCP_V1)
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    pin_mod.ensure_schema(conn)
    res = pin_mod.approve(conn, v1, everything=True, by="проверка", kind="tool")
    check(res.get("total") == 2, "подтверждены оба инструмента", str(res.get("total")))
    forms = pin_mod._pinned_forms(conn, "tool")
    check(set(forms) == {"ragraf_alpha_tool", "ragraf_beta_tool"}
          and "schema" in forms["ragraf_alpha_tool"],
          "форма подтверждённого описания сохранена", str(list(forms)))
    quiet = pin_mod.status(conn, v1)
    check(quiet["totals_tools"]["mismatches"] == 0
          and quiet["totals_tools"]["expanded"] == 0
          and not quiet["schema_warnings"],
          "после подтверждения предупреждений нет", str(quiet["totals_tools"]))

    def variant(new_text: str) -> pathlib.Path:
        # Корпус-вариант живёт рядом; пин сравнивается с описанием ЕГО ЖЕ
        # каталога — поэтому расхождение проверяется на одном корне.
        (v1 / "src" / "ragraf" / "mcp_server.py").write_text(new_text, encoding="utf-8")
        return v1

    v1_expanded = MCP_V1.replace('"limit": {"type": "integer", "default": 10},',
                                 '"limit": {"type": "integer", "default": 10},\n'
                                 '                "depth": {"type": "integer"},')
    v1_expanded = v1_expanded.replace('"required": ["query"],', '"required": [],')
    variant(v1_expanded)
    st = pin_mod.status(conn, v1)
    check(st["totals_tools"]["mismatches"] == 1
          and st["totals_tools"]["expanded"] == 1,
          "mismatch один и он expanded", str(st["totals_tools"]))
    mm = st["tools"]["mismatches"][0]
    check(mm["op"] == "ragraf_alpha_tool"
          and mm["schema"]["classification"] == "expanded",
          "mismatch называет инструмент и класс expanded", str(mm)[:160])
    kinds = {ev["kind"] for ev in mm["schema"]["events"]}
    check({"added", "required_removed"} <= kinds,
          "события: новый аргумент и снятое обязательное", str(kinds))
    warn = st["schema_warnings"]
    check(len(warn) == 1 and warn[0]["op"] == "ragraf_alpha_tool"
          and warn[0]["classification"] == "expanded" and warn[0]["expanded"] is True,
          "schema_warnings называет инструмент", str(warn))
    limits_text = " ".join(st["limits"])
    check("одобрение устарело" in limits_text and "ragraf_alpha_tool" in limits_text,
          "limits: одобрение устарело и имя инструмента", limits_text[-160:])
    check(len(st["mismatches"]) == 0, "операции не затронуты (пустой набор)")

    print("\n=== 3. Переподтверждение обновляет форму и снимает предупреждение ===")
    pin_mod.approve(conn, v1, op="ragraf_alpha_tool", by="проверка", kind="tool")
    after = pin_mod.status(conn, v1)
    check(after["totals_tools"]["mismatches"] == 0
          and after["totals_tools"]["expanded"] == 0
          and not after["schema_warnings"],
          "после подтверждения расхождений и предупреждений нет",
          str(after["totals_tools"]))
    check("одобрение устарело" not in " ".join(after["limits"]),
          "строка limits ушла")

    print("\n=== 4. Сужение и смена пометки: классы названы, ложного «устарело» нет ===")
    v1_contracted = MCP_V1.replace(',\n                "kind": {"type": "string", "enum": ["code", "docs"]}', '')
    v1_contracted = v1_contracted.replace('"required": ["query"],', '"required": ["query"],')
    variant(v1_contracted)
    st2 = pin_mod.status(conn, v1)
    mm2 = st2["tools"]["mismatches"][0]
    check(mm2["schema"]["classification"] == "contracted"
          and st2["totals_tools"]["expanded"] == 0,
          "убранный аргумент → contracted, expanded=0",
          str(mm2["schema"]["classification"]))
    check("одобрение устарело" not in " ".join(st2["limits"]),
          "сужение не даёт предупреждения «одобрение устарело»")

    # Пометки меняются поверх ТЕКУЩЕЙ (подтверждённой в §3) формы, иначе в
    # дельту попали бы и правки схемы из §2 — проверяется именно смена пометок.
    v1_ann = v1_expanded.replace('"ragraf_alpha_tool": {"title": "Поиск", "readOnlyHint": True,\n'
                                 '                          "destructiveHint": False, "idempotentHint": True},',
                                 '"ragraf_alpha_tool": {"title": "Поиск", "readOnlyHint": False,\n'
                                 '                          "destructiveHint": True, "idempotentHint": True},')
    if v1_ann == v1_expanded:
        raise SystemExit("fixture: подмена пометок не сработала")
    variant(v1_ann)
    st3 = pin_mod.status(conn, v1)
    mm3 = st3["tools"]["mismatches"][0]
    check(mm3["schema"]["classification"] == "changed"
          and {a["flag"] for a in mm3["schema"]["annotations_changed"]}
          == {"readOnlyHint", "destructiveHint"},
          "смена пометок названа флагами", str(mm3["schema"]["annotations_changed"]))
    check(mm3["schema"]["expanded"] is False,
          "пометки — не расширение схемы входа")

    print("\n=== 5. Старый журнал: колонка догоняется, unknown назван, не выдуман ===")
    old_conn = sqlite3.connect(":memory:")
    old_conn.row_factory = sqlite3.Row
    old_conn.executescript("""
    CREATE TABLE op_pin (op TEXT PRIMARY KEY, hash TEXT NOT NULL,
      approved_at TEXT NOT NULL, approved_by TEXT NOT NULL, note TEXT,
      kind TEXT NOT NULL DEFAULT 'op');
    PRAGMA user_version = 1;
    """)
    old_hash = pin_mod.tool_hash_of(v1, "ragraf_alpha_tool")
    other_hash = pin_mod.tool_hash_of(v1, "ragraf_beta_tool")
    old_conn.execute(
        "INSERT INTO op_pin(op, hash, approved_at, approved_by, note, kind)"
        " VALUES(?,?,?,?,?,?)", ("ragraf_alpha_tool", other_hash,
                                 "2026-01-01T00:00:00Z", "старый", "", "tool"))
    old_conn.commit()
    check(old_hash != other_hash, "для теста взят заведомо другой хеш")
    old_conn.commit()
    pin_mod.ensure_schema(old_conn)
    cols = {row[1] for row in old_conn.execute("PRAGMA table_info(op_pin)")}
    check("form_json" in cols, "колонка form_json догоняющей миграцией добавлена",
          str(sorted(cols)))
    st_old = pin_mod.status(old_conn, v1)
    mm_old = [m for m in st_old["tools"]["mismatches"]
              if m["op"] == "ragraf_alpha_tool"][0]
    check(mm_old["schema"]["classification"] == "unknown",
          "старый пин без формы — unknown", str(mm_old["schema"]["classification"]))
    check(st_old["totals_tools"]["schema_unknown"] == 1
          and st_old["totals_tools"]["expanded"] == 0,
          "unknown считается отдельно от expanded", str(st_old["totals_tools"]))
    old_limits = " ".join(st_old["limits"])
    check("форма пина не сохранена" in old_limits
          and "одобрение устарело" not in old_limits,
          "limits: форма не сохранена (не «устарело»)", old_limits[-160:])

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    shutil.rmtree(base, ignore_errors=True)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
