"""Русские числовые формы в шаблонах + остальные литеральные числа поверхности.

Почему форма выбирается кодом. Прежний шаблон читался «**{ops} операций**» и был
верен только для чисел, оканчивающихся на 0 и 5–9. Стало 71 — и он начал печатать
«71 операций»: ошибка не в числе, а в том, что форма слова была зашита. Теперь
шаблон называет слот `{ops_phrase}`, а число и форму слова подбирает `render`
(«71 операция», «72 операции», «75 операций»).
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. render: формы слова для русского -------------------------------------
p = ROOT / "tools" / "surface_gen.py"
text = p.read_text(encoding="utf-8")
old = '''def render(template: str, counts: dict[str, int]) -> str:
    text = template
    for key, value in counts.items():
        text = text.replace("{" + key + "}", str(value))
    return text
'''
new = '''def ru_plural(value: int, one: str, few: str, many: str) -> str:
    """Форма русского слова для числа. Без неё шаблон верен лишь части чисел.

    Замер: маркер печатал «**71 операций**», потому что форма слова стояла в
    шаблоне. Русское склонение зависит от числа, поэтому решает код, а текст
    документа остаётся текстом.
    """
    number = abs(int(value)) % 100
    if 11 <= number <= 14:
        return many
    last = number % 10
    if last == 1:
        return one
    if 2 <= last <= 4:
        return few
    return many


def phrase_slots(counts: dict[str, int]) -> dict[str, str]:
    """Числовые фразы для шаблонов, которым нужен язык, а не цифра."""
    ops = int(counts.get("ops") or 0)
    tools = int(counts.get("tools") or 0)
    return {
        "ops_phrase": f"{ops} {ru_plural(ops, 'операция', 'операции', 'операций')}",
        "tools_phrase": (f"{tools} "
                         f"{ru_plural(tools, 'инструмент', 'инструмента', 'инструментов')}"),
    }


def render(template: str, counts: dict[str, int]) -> str:
    text = template
    for key, value in counts.items():
        text = text.replace("{" + key + "}", str(value))
    for key, value in phrase_slots(counts).items():
        text = text.replace("{" + key + "}", value)
    return text
'''
assert text.count(old) == 1
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("surface_gen: формы слова добавлены")

# --- 2. Русские шаблоны: число и слово вместе, форма из кода ------------------
templates = ROOT / "tools" / "surface_templates.json"
body = templates.read_text(encoding="utf-8")
pairs = [
    ('"ops_heading": "Операций над репозиторием — **{ops}**"',
     '"ops_heading": "**{ops_phrase}** над репозиторием"'),
    ('"tools_mcp": "инструменты MCP — **{tools}** (`ragraf_*`)"',
     '"tools_mcp": "**{tools_phrase} MCP** (`ragraf_*`)"'),
    ('"figures": "операций фасада — **{ops}**, инструментов MCP — **{tools}**, '
     'подкоманд CLI — **{cli}**, языков деревом — **{tree}**, текстом — '
     '**{text}** (включая `document`), форматов данных в реестре — **{formats}**',
     '"figures": "**{ops_phrase}** фасада, **{tools_phrase} MCP**, **{cli}** '
     'подкоманд CLI, **{tree}** языков деревом и **{text}** текстом (включая '
     '`document`), **{formats}** формата данных в реестре'),
]
for old_s, new_s in pairs:
    count = body.count(old_s)
    if count != 1:
        print(f"!! шаблон {count} раз: {old_s[:50]}")
        continue
    body = body.replace(old_s, new_s, 1)
    print(f"шаблон обновлён: {new_s[:48]}…")
templates.write_text(body, encoding="utf-8", newline="\n")

# --- 3. Литеральные числа в документах интеграции и статье -------------------
EDITS = [
    ("docs/03_implementation/HARNESS_INTEGRATION.md",
     "сервер отдаёт **77 инструментов**,\nфасад — 70 операций, CLI — 26 подкоманд",
     "сервер отдаёт **78 инструментов**,\nфасад — 71 операция, CLI — 26 подкоманд"),
    ("docs/03_implementation/AUTOCLAW_INTEGRATION.md",
     "сервер отдаёт **77 инструментов**, фасад —\n70 операций, CLI — 26 подкоманд.",
     "сервер отдаёт **78 инструментов**, фасад —\n71 операция, CLI — 26 подкоманд."),
    ("docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
     "77 инструментов MCP, 70 операций фасада, 26 подкоманд",
     "78 инструментов MCP, 71 операция фасада, 26 подкоманд"),
    ("docs/05_article/RAGRAF_ARTICLE.md",
     'subgraph FACADE["Фасад: 70 операций"]',
     'subgraph FACADE["Фасад: 71 операция"]'),
    ("community/README.hi.md", ": 77 MCP टूल,", ": 78 MCP टूल,"),
]
for rel, old_s, new_s in EDITS:
    path = ROOT / rel
    if not path.exists():
        print(f"!! нет файла {rel}")
        continue
    current = path.read_text(encoding="utf-8")
    count = current.count(old_s)
    if count != 1:
        print(f"!! {rel}: образец {count} раз: {old_s[:50]}")
        continue
    path.write_text(current.replace(old_s, new_s, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: обновлено")
