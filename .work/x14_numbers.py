# -*- coding: utf-8 -*-
"""X14: числа поверхности в 5 переводах README, справках и навыке."""
import pathlib
import re

OPS, TOOLS = "79", "86"

TRANSLATED = {
    "README.ru.md": [("**78 операций** фасада", f"**{OPS} операций** фасада"),
                     ("**85 инструмента MCP**", f"**{TOOLS} инструмента MCP**"),
                     ("**78 операций**", f"**{OPS} операций**")],
    "README.de.md": [("**78 Operationen**", f"**{OPS} Operationen**"),
                     ("**85 MCP-Werkzeuge**", f"**{TOOLS} MCP-Werkzeuge**")],
    "README.es.md": [("**78 operaciones**", f"**{OPS} operaciones**"),
                     ("**85 herramientas MCP**", f"**{TOOLS} herramientas MCP**")],
    "README.zh.md": [("**78 个操作**", f"**{OPS} 个操作**"),
                     ("**85 个 MCP 工具**", f"**{TOOLS} 个 MCP 工具**")],
    "README.hi.md": [("**78 ऑपरेशन**", f"**{OPS} ऑपरेशन**"),
                     ("**85 MCP टूल**", f"**{TOOLS} MCP टूल**")],
}

for name, pairs in TRANSLATED.items():
    path = pathlib.Path(name)
    text = path.read_text(encoding="utf-8")
    for old, new in sorted(pairs, key=lambda pair: -len(pair[0])):
        if old == "**78 операций**":
            text, count = re.subn(r"\*\*78 операций\*\*(?! фасада)", f"**{OPS} операций**", text)
            print(name, "заголовок:", count)
            continue
        count = text.count(old)
        if not count:
            print(name, "не найдено:", old)
            continue
        text = text.replace(old, new)
        print(name, f"{count} × {old} → {new}")
    path.write_text(text, encoding="utf-8", newline="\n")

# Справки с числами поверхности.
for name in ("docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
             "docs/03_implementation/AUTOCLAW_INTEGRATION.md"):
    path = pathlib.Path(name)
    text = path.read_text(encoding="utf-8")
    before = text
    text = text.replace("85 инструментов MCP, 78 операций фасада",
                        f"{TOOLS} инструментов MCP, {OPS} операций фасада")
    text = text.replace("85 инструментов", f"{TOOLS} инструментов")
    text = text.replace("78 операций", f"{OPS} операций")
    if text != before:
        path.write_text(text, encoding="utf-8", newline="\n")
        print(name, "обновлён")

# Навык: числа и строка про пробу.
path = pathlib.Path("docs/skills/ragraf-core/reference/operations.md")
text = path.read_text(encoding="utf-8")
pairs = [("Фасад объявляет **78 операций** вида", f"Фасад объявляет **{OPS} операций** вида"),
         ("инструментов агента — **85 инструментов** с префиксом",
          f"инструментов агента — **{TOOLS} инструментов** с префиксом")]
for old, new in pairs:
    if text.count(old) != 1:
        raise SystemExit(f"якорь навыка не найден один раз: {old!r} ({text.count(old)})")
    text = text.replace(old, new)
row = ("| Совпало ли ПОВЕДЕНИЕ, а не только вид | `contract_pin_sample` "
       "(издание enterprise) | проба вызывает операцию на фиксированном наборе "
       "аргументов и хеширует ответ без изменчивых полей (ревизия, свежесть, "
       "длительности, номера сеансов); `mode=take` пишет пробу, `mode=compare` "
       "сверяет с прошлой и называет расхождения | формы: правка, меняющая и "
       "форму, видна пину; всё, что нельзя вызвать без индекса, названо "
       "`not_sampled` с причиной, а не сочтено совпадением; пустая проба не "
       "доказательство |\n")
if "contract_pin_sample`" not in text:
    anchor = "| Кто и когда менял контракт | `contract_pin_history` (издание enterprise) |"
    if text.count(anchor) != 1:
        raise SystemExit("якорь таблицы навыка не найден один раз")
    text = text.replace(anchor, row + anchor)
    print("operations.md: строка про пробу добавлена")
path.write_text(text, encoding="utf-8", newline="\n")

path = pathlib.Path("docs/skills/ragraf-core/SKILL.md")
text = path.read_text(encoding="utf-8")
for old, new in (("**85 инструментов**", f"**{TOOLS} инструментов**"),
                 ("**78 операций**", f"**{OPS} операций**")):
    count = text.count(old)
    print("SKILL.md", old, count)
    if count != 1:
        raise SystemExit(f"ожидалось одно совпадение {old!r}: {count}")
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
print("готово")
