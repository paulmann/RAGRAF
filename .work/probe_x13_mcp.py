# -*- coding: utf-8 -*-
"""X13: набор MCP — TOOLS == _TOOL_META == обработчики (подставной фасад)."""
import sys
import types

sys.path.insert(0, "src")
from ragraf import mcp_server  # noqa: E402

tools = [str(item.get("name")) for item in mcp_server.TOOLS]
meta = set(mcp_server._TOOL_META)
fake = types.SimpleNamespace(facade=None)
handlers = set(mcp_server.McpServer._handlers(fake).keys())
print("TOOLS:", len(tools), "| META:", len(meta), "| HANDLERS:", len(handlers))
print("наборы равны:", set(tools) == meta == handlers)
print("новый в обработчиках:", "ragraf_contract_pin_history" in handlers)
print("разница:", sorted(set(tools) ^ handlers)[:5], sorted(set(tools) ^ meta)[:5])
