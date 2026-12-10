# -*- coding: utf-8 -*-
"""Якоря пар и адрес строки 6 карты поставки после X10."""
import pathlib

# 1) Якоря двух строк таблицы в CONTRACT-PIN.md (номера сдвинулись правкой mcp_server).
tool = pathlib.Path("tools/check_line_refs.py")
text = tool.read_text(encoding="utf-8")
pairs = [
    ("anchor=\"| MCP, неизвестный инструмент | `src/ragraf/mcp_server.py:3313`\"",
     "anchor=\"| MCP, неизвестный инструмент | `src/ragraf/mcp_server.py:3347`\""),
    ("anchor=\"| MCP, ошибка аргументов | `src/ragraf/mcp_server.py:2427`\"",
     "anchor=\"| MCP, ошибка аргументов | `src/ragraf/mcp_server.py:2457`\""),
]
for old, new in pairs:
    count = text.count(old)
    print("якорь:", count, old[:60])
    if count != 1:
        raise SystemExit("правка остановлена: якорь не найден один раз")
    text = text.replace(old, new)
tool.write_text(text, encoding="utf-8", newline="\n")

# 2) Строка 6 карты поставки: пара требует адрес вида путь:строка.
old_cell = "`src/ragraf/pin.py` — состояние набора и хеши; `src/ragraf/contract_diff.py` — "
text = tool.read_text(encoding="utf-8")
count = text.count(old_cell)
print("ячейка в чекере:", count)
if count != 3:
    raise SystemExit("ожидалось три объявления пары")
tool.write_text(text.replace(old_cell,
                             "`src/ragraf/pin.py:580` — состояние набора; хеши — `src/ragraf/pin.py`; "),
                encoding="utf-8", newline="\n")

doc = pathlib.Path("docs/03_implementation/DELIVERY-MAP.md")
body = doc.read_text(encoding="utf-8")
count = body.count(old_cell)
print("ячейка в документе:", count)
if count != 1:
    raise SystemExit("в документе ячейка не найдена один раз")
doc.write_text(body.replace(old_cell,
                            "`src/ragraf/pin.py:580` — состояние набора; хеши — `src/ragraf/pin.py`; "),
               encoding="utf-8", newline="\n")
print("готово")
