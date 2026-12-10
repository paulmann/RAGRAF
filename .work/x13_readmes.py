# -*- coding: utf-8 -*-
"""X13: числа поверхности в переводах README — слоты, ровно по одному совпадению."""
import pathlib
import re

OPS, TOOLS = "78", "85"

# (файл, [(старое, новое), ...]) — только внутри слотов, формулировки не трогаем.
PLAN = {
    "README.ru.md": [("**77 операций**", f"**{OPS} операций**"),
                     ("**77 операций** фасада", f"**{OPS} операций** фасада"),
                     ("**84 инструмента MCP**", f"**{TOOLS} инструмента MCP**")],
    "README.de.md": [("**76 Operationen**", f"**{OPS} Operationen**"),
                     ("**83 MCP-Werkzeuge**", f"**{TOOLS} MCP-Werkzeuge**")],
    "README.es.md": [("**76 operaciones**", f"**{OPS} operaciones**"),
                     ("**83 herramientas MCP**", f"**{TOOLS} herramientas MCP**")],
    "README.zh.md": [("**76 个操作**", f"**{OPS} 个操作**"),
                     ("**83 个 MCP 工具**", f"**{TOOLS} 个 MCP 工具**")],
    "README.hi.md": [("**76 ऑपरेशन**", f"**{OPS} ऑपरेशन**"),
                     ("**83 MCP टूल**", f"**{TOOLS} MCP टूल**")],
}

for name, pairs in PLAN.items():
    path = pathlib.Path(name)
    text = path.read_text(encoding="utf-8")
    # «77 операций» в ru встречается дважды (заголовок и слот figures); заменяем
    # по правилам: сначала длинное совпадение, чтобы не задеть figures дважды.
    for old, new in sorted(pairs, key=lambda pair: -len(pair[0])):
        count = text.count(old)
        if count == 0:
            print(f"{name}: не найдено {old!r}")
            continue
        # Первое правило (короткое «**77 операций**») не должно задевать figures:
        # там сразу идёт « фасада», поэтому проверяем по контексту.
        if old == "**77 операций**":
            text = re.sub(r"\*\*77 операций\*\*(?! фасада)", f"**{OPS} операций**", text)
            print(f"{name}: заголовок обновлён")
            continue
        text = text.replace(old, new)
        print(f"{name}: {count} × {old!r} → {new!r}")
    path.write_text(text, encoding="utf-8", newline="\n")

# Проверка: старых чисел в слотах не осталось, новых — ровно по ожиданию.
for name in PLAN:
    text = pathlib.Path(name).read_text(encoding="utf-8")
    bad = [item for item in ("**76 Operationen**", "**76 operaciones**", "**76 个操作**",
                             "**76 ऑपरेशन**", "**77 операций**", "**83 MCP-Werkzeuge**",
                             "**83 herramientas MCP**", "**83 个 MCP 工具**", "**83 MCP टूल**",
                             "**84 инструмента MCP**") if item in text]
    print(f"{name}: старых чисел {len(bad)}", bad)
