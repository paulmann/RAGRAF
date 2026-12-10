# -*- coding: utf-8 -*-
"""Проба: разбирается ли TOOLS и _TOOL_META как литерал, каковы пометки."""
import ast
import json
import pathlib

body = pathlib.Path("src/ragraf/mcp_server.py").read_text(encoding="utf-8")
tree = ast.parse(body)
found = {}
for node in tree.body:
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id in ("TOOLS", "_TOOL_META"):
                found[target.id] = node.value
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        if node.target.id in ("TOOLS", "_TOOL_META"):
            found[node.target.id] = node.value

print("узлы:", sorted(found))
for name, node in found.items():
    try:
        value = ast.literal_eval(node)
        print(name, "литерал ок:", type(value).__name__, len(value))
    except Exception as error:  # noqa: BLE001
        print(name, "НЕ литерал:", type(error).__name__, error)
        continue
    if name == "TOOLS":
        keys = set()
        nested = 0
        for tool in value:
            keys |= set(tool)
            props = (tool.get("inputSchema") or {}).get("properties") or {}
            for prop in props.values():
                if isinstance(prop, dict) and prop.get("type") == "object":
                    nested += 1
        print("  поля инструмента:", sorted(keys))
        print("  вложенных object-схем:", nested)
        print("  первый:", json.dumps(value[0], ensure_ascii=False)[:160])
    else:
        sample = list(value.items())[:3]
        print("  пример:", json.dumps(sample, ensure_ascii=False)[:300])
        keys = set()
        for item in value.values():
            if isinstance(item, dict):
                keys |= set(item)
        print("  поля меты:", sorted(keys))
