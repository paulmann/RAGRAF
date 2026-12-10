# -*- coding: utf-8 -*-
"""Почему правка текста описания меняет хеш инструмента в песочнице."""
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import pin as pin_mod  # noqa: E402
from ragraf import surface  # noqa: E402

stub = (REPO / "tests" / "test_contract_pin.py").read_text(encoding="utf-8")
start = stub.index("MCP_STUB = '''") + len("MCP_STUB = '''")
end = stub.index("'''", start)
text = stub[start:end]

sandbox = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-wording-"))
path = sandbox / "mcp_server.py"
path.write_text(text, encoding="utf-8")
base = pin_mod.tool_hashes(sandbox)
print("база:", base["ragraf_alpha_tool"][:16], "mtime", path.stat().st_mtime)

wording = text.replace('"description": "поиск"', '"description": "поиск по документам и таблицам"')
path.write_text(wording, encoding="utf-8")
print("mtime после:", path.stat().st_mtime)
print("описание из файла:", surface.tools_from_file(path)[0]["schema"].get("properties", {}).keys())
after = pin_mod.tool_hashes(sandbox)
print("после:", after["ragraf_alpha_tool"][:16], "равны:", after == base)
print("tool_description:", pin_mod.tool_description(surface.tools_from_file(path)[0]))
