# -*- coding: utf-8 -*-
"""X15: замер на копии живого журнала — пробы, условия, манифест, ворота."""
import json
import pathlib
import shutil
import sqlite3
import sys
import tempfile
import types

sys.path.insert(0, "src")
sys.path.insert(0, "tools/release")

from ragraf import facade as facade_mod  # noqa: E402
from ragraf import mcp_server, pin as pin_mod  # noqa: E402
import build_release as builder  # noqa: E402
import gate_release as gate  # noqa: E402

live = pathlib.Path(r"C:\AutoClaw\RAGRAF")
work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x15-"))
corpus = work / "corpus"
(corpus / ".ragraf").mkdir(parents=True)
shutil.copy2(live / ".ragraf" / "control.sqlite", corpus / ".ragraf" / "control.sqlite")
shutil.copytree("src", corpus / "src")

conn = sqlite3.connect(corpus / ".ragraf" / "control.sqlite")
pin_mod.ensure_schema(conn)

ready_map = {"config": True, "index": False, "journal": True}
taken = pin_mod.take(conn, corpus, call=lambda op, args: {
    "op_catalog": lambda: {"corpora": ["amd"]},
    "usage_summary": lambda **kw: {"calls": 7},
    "op_freshness": lambda **kw: {"stale": False},
    "op_index_status": lambda: {"rev": "rev-1"},
    "op_route": lambda **kw: {"candidates": ["ragraf"], "limit": kw.get("limit")},
}[pin_mod.probe_method(op)](),
    ready=lambda need: ready_map.get(need, False))
print("проба:", [(item["op"], item["status"], item["detail"][:40]) for item in taken["taken"]])
doc = pin_mod.samples_document(conn)
print("манифест: пробы", sorted(doc["probes"]), "| состояние", doc["state"]["state"])
verdict = pin_mod.compare(conn, corpus, call=lambda op, args: {
    "op_catalog": lambda: {"corpora": ["amd", "revoap"]},
    "usage_summary": lambda **kw: {"calls": 7},
    "op_freshness": lambda **kw: {"stale": False},
    "op_index_status": lambda: {"rev": "rev-1"},
    "op_route": lambda **kw: {"candidates": ["ragraf"], "limit": kw.get("limit")},
}[pin_mod.probe_method(op)](),
    ready=lambda need: ready_map.get(need, False))
print("сверка:", verdict["verdict"], verdict["totals"])
print("пути:", [item["paths"] for item in verdict["checks"] if item["paths"]])
conn.close()

# Манифест и сравнение двух выпусков.
sample_doc = builder.pins_document(corpus)
print("ops_pins.json: schema", sample_doc["schema"], "| samples.total",
      sample_doc["samples"]["total"], "| changed", sample_doc["samples"]["changed"])
before = work / "before.json"
after = work / "after.json"
before.write_text(json.dumps({"version": "0.10.0", "samples": {"probes": {
    "catalog": {"entries": [{"args": "a", "value": "1", "status": "sampled"}], "verdict": "same"},
    "route": {"entries": [{"args": "b", "value": "2", "status": "sampled"}], "verdict": "same"},
}, "pin_state": "agreed", "changed": 0, "total": 2}}, ensure_ascii=False), encoding="utf-8")
after.write_text(json.dumps({"version": "0.11.0", "samples": {"probes": {
    "catalog": {"entries": [{"args": "a", "value": "9", "status": "sampled"}], "verdict": "changed"},
    "route": {"entries": [{"args": "b", "value": "2", "status": "sampled"}], "verdict": "same"},
}, "pin_state": "agreed", "changed": 1, "total": 2}}, ensure_ascii=False), encoding="utf-8")
print("ворота по двум выпускам:", gate.check_samples_since(before, after))
print("ворота: без прошлого:", gate.check_samples_since(None, after))

tools = [str(item.get("name")) for item in mcp_server.TOOLS]
handlers = set(mcp_server.McpServer._handlers(types.SimpleNamespace(facade=None)).keys())
print("MCP:", len(tools), "| равны:", set(tools) == set(mcp_server._TOOL_META) == handlers)
shutil.rmtree(work, ignore_errors=True)
