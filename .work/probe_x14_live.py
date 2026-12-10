# -*- coding: utf-8 -*-
"""X14: замер на копии журнала живого корпуса + набор MCP + строка ворот."""
import shutil
import sqlite3
import sys
import types

sys.path.insert(0, "src")
sys.path.insert(0, "tools/release")

from ragraf import facade as facade_mod  # noqa: E402
from ragraf import mcp_server, pin as pin_mod  # noqa: E402
import gate_release as gate  # noqa: E402

live = r"C:\AutoClaw\RAGRAF\.ragraf\control.sqlite"
copy = ".work/live-control-x14.sqlite"
shutil.copy2(live, copy)
conn = sqlite3.connect(copy)
pin_mod.ensure_schema(conn)

calls = {
    "catalog": lambda: {"corpora": ["amd"], "index_rev": "rev-1503"},
    "usage": lambda: {"calls": 16050, "index_rev": "rev-1503", "age_seconds": 5},
    "freshness": lambda: {"stale": False, "checked_at": "2026-11-10T18:00:00+03:00"},
}


def call(op, args):
    if op not in calls:
        raise RuntimeError("индекс не собран: операция требует корпуса")
    return calls[op]()


taken = pin_mod.take(conn, live, call=call)
print("проба:", [(item["op"], item["status"], item["value_hash"]) for item in taken["taken"]])
print("повтор:", [(item["op"], item["value_hash"])
                  for item in pin_mod.take(conn, live, call=call)["taken"]])
verdict = pin_mod.compare(conn, live, call=call)
print("сверка:", verdict["verdict"], verdict["totals"])
changed = pin_mod.compare(conn, live, call=lambda op, a: (
    {"corpora": ["amd"], "index_rev": "другая ревизия"} if op == "catalog"
    else calls[op]()))
print("после правки поведения:", changed["changed"], changed["verdict"])
print("состояние для ворот:", pin_mod.sample_state(conn))
conn.close()

# Ворота читают готовый итог (журнал корпуса только на чтение: таблицы может не быть).
print("ворота о поведении:", gate.check_behaviour(__import__("pathlib").Path(r"C:\AutoClaw\RAGRAF")))

tools = [str(item.get("name")) for item in mcp_server.TOOLS]
handlers = set(mcp_server.McpServer._handlers(types.SimpleNamespace(facade=None)).keys())
print("MCP:", len(tools), "| обработчиков:", len(handlers), "| равны:",
      set(tools) == set(mcp_server._TOOL_META) == handlers)
print("новый инструмент:", "ragraf_contract_pin_sample" in handlers)
