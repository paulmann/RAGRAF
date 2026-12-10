# -*- coding: utf-8 -*-
"""X13: замер на КОПИИ журнала живого корпуса и сверка набора MCP."""
import json
import pathlib
import shutil
import sqlite3
import sys
import types

sys.path.insert(0, "src")
sys.path.insert(0, "tools/release")

from ragraf import facade as facade_mod  # noqa: E402
from ragraf import mcp_server, pin as pin_mod  # noqa: E402
import gate_release as gate  # noqa: E402

live = pathlib.Path(r"C:\AutoClaw\RAGRAF\.ragraf\control.sqlite")
copy = pathlib.Path(".work/live-control-x13.sqlite")
shutil.copy2(live, copy)
conn = sqlite3.connect(copy)
pin_mod.ensure_schema(conn)
print("журнал-копия:", copy, "| строк истории:", len(pin_mod.history(conn, limit=1000)))

stub = types.SimpleNamespace(
    control=types.SimpleNamespace(conn=conn),
    _config_hint=lambda: r"C:\AutoClaw\RAGRAF\config\ragraf.yaml",
    make_env=lambda op, provenance="": facade_mod.Envelope(
        op=op, index_rev="rev-1503", capability="cap", drift={}, provenance=provenance),
    _feature_module=lambda operation, module, feature: (pin_mod, None),
)
answer = facade_mod.Facade.op_contract_pin_history(stub, kind="all", limit=20)
print("found:", answer["found"], "| changes:", answer.get("changes"), "| total:", answer.get("changes_total"))
print("retention:", answer.get("retention"))
print("limits:", answer.get("limits"))
conn.close()

tools = [item.get("name") for item in mcp_server.TOOLS]
meta = set(mcp_server._TOOL_META)
handlers = set(getattr(mcp_server, "_handlers", {}) or {})
print("MCP: TOOLS", len(tools), "| META", len(meta), "| HANDLERS", len(handlers),
      "| совпадают:", set(tools) == meta == handlers)
print("ragraf_contract_pin_history в TOOLS:", "ragraf_contract_pin_history" in tools)
print("без --previous:", gate.check_changes_since(pathlib.Path(r"C:\AutoClaw\RAGRAF"), None))
