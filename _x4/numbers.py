"""Числа поверхности после X4: 71 операция, 78 инструментов.

Две вещи делаются здесь, и обе — следствие замера, а не вкуса:

1. Русские шаблоны маркеров. Прежняя форма «**{ops} операций**» верна только для
   чисел, оканчивающихся на 0/5–9. Стало 71 — и шаблон начал печатать
   «71 операций». Поэтому число в русских шаблонах ставится ПОСЛЕ называния
   («операций фасада — **{ops}**»): такая форма верна для любого числа, а не
   только для удобного.
2. Литеральные числа вне маркеров: паспорт проекта, контекст, навык, alt-тексты
   баннеров. Они не пересчитываются шаблоном, поэтому правятся здесь — по
   одному образцу на место, с проверкой, что образец ровно один.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. Шаблоны маркеров (только русский: остальные языки не склоняют) --------
templates = ROOT / "tools" / "surface_templates.json"
text = templates.read_text(encoding="utf-8")
replacements = [
    ('"ops_heading": "**{ops} операций** над репозиторием"',
     '"ops_heading": "Операций над репозиторием — **{ops}**"'),
    ('"tools_mcp": "**{tools} инструментов MCP** (`ragraf_*`)"',
     '"tools_mcp": "инструменты MCP — **{tools}** (`ragraf_*`)"'),
    ('"figures": "**{ops} операций** фасада, **{tools} инструментов MCP**, '
     '**{cli}** подкоманд CLI, **{tree}** языков деревом и **{text}** текстом '
     '(включая `document`), **{formats}** формата данных в реестре',
     '"figures": "операций фасада — **{ops}**, инструментов MCP — **{tools}**, '
     'подкоманд CLI — **{cli}**, языков деревом — **{tree}**, текстом — '
     '**{text}** (включая `document`), форматов данных в реестре — **{formats}**'),
]
for old, new in replacements:
    count = text.count(old)
    if count != 1:
        print(f"!! шаблон не найден ровно один раз ({count}): {old[:60]}")
        continue
    text = text.replace(old, new, 1)
    print(f"шаблон: {old[:40]}… -> {new[:40]}…")
templates.write_text(text, encoding="utf-8", newline="\n")

# --- 2. Литеральные числа вне маркеров ---------------------------------------
EDITS = [
    # Паспорт проекта: действующие числа поверхности.
    ("AGENTS.md", "- работа идёт через фасад (`src/ragraf/facade.py`, 70 операций `op_*`) и",
     "- работа идёт через фасад (`src/ragraf/facade.py`, 71 операция `op_*`) и"),
    ("AGENTS.md", "MCP-сервер (`src/ragraf/mcp_server.py`, 77 инструментов с префиксом `ragraf_`);",
     "MCP-сервер (`src/ragraf/mcp_server.py`, 78 инструментов с префиксом `ragraf_`);"),
    # Контекст для агентов.
    ("docs/AGENTS-context.md", "**70 операций фасада, 77 инструментов MCP** (шесть из них — `ragraf_db_*`,",
     "**71 операция фасада, 78 инструментов MCP** (шесть из них — `ragraf_db_*`,"),
    ("docs/AGENTS-context.md", "**Что измерено.** Все 70 операций фасада проверены двумя способами: деревом разбора",
     "**Что измерено.** Все операции фасада (71) проверены двумя способами: деревом разбора"),
    ("docs/AGENTS-context.md", "**CLI.** 26 подкоманд: `index`, `reindex`, `drift`, `query` (70 операций), `status`,",
     "**CLI.** 26 подкоманд: `index`, `reindex`, `drift`, `query` (71 операция), `status`,"),
    ("docs/AGENTS-context.md", "2. **Числа операций: действующие и исторические.** Действующие — 77 инструментов MCP",
     "2. **Числа операций: действующие и исторические.** Действующие — 78 инструментов MCP"),
    ("docs/AGENTS-context.md", "   и 70 операций фасада (`src/ragraf/mcp_server.py`, `src/ragraf/facade.py`:",
     "   и 71 операция фасада (`src/ragraf/mcp_server.py`, `src/ragraf/facade.py`:"),
    # Навык: источник, который синхронизируется в копии.
    ("docs/skills/ragraf-core/reference/operations.md",
     "Фасад объявляет **70 операций** вида `op_*` (`src/ragraf/facade.py`). Поверхность",
     "Фасад объявляет **71 операцию** вида `op_*` (`src/ragraf/facade.py`). Поверхность"),
    ("docs/skills/ragraf-core/reference/operations.md",
     "инструментов агента — **77 инструментов** с префиксом `ragraf_`",
     "инструментов агента — **78 инструментов** с префиксом `ragraf_`"),
    ("docs/skills/ragraf-core/SKILL.md",
     "   называли 18, 16 и 21. Действующие числа на 09.11.2026 — **77 инструментов**",
     "   называли 18, 16 и 21. Действующие числа на 09.11.2026 — **78 инструментов**"),
    ("docs/skills/ragraf-core/SKILL.md",
     "   и **70 операций** (`src/ragraf/mcp_server.py`, `src/ragraf/facade.py`): к",
     "   и **71 операция** (`src/ragraf/mcp_server.py`, `src/ragraf/facade.py`): к"),
    # Alt-тексты баннеров: число инструментов названо в описании картинки.
    ("README.md", "77 MCP tools, verifiable facts", "78 MCP tools, verifiable facts"),
    ("community/README.ru.md", "77 инструментов MCP, проверяемые факты",
     "78 инструментов MCP, проверяемые факты"),
    ("community/README.de.md", "77 MCP-Werkzeuge, überprüfbare Fakten",
     "78 MCP-Werkzeuge, überprüfbare Fakten"),
    ("community/README.es.md", "77 herramientas MCP, hechos verificables",
     "78 herramientas MCP, hechos verificables"),
    ("community/README.zh.md", "77 个 MCP 工具、带 file:line 引用的可验证事实",
     "78 个 MCP 工具、带 file:line 引用的可验证事实"),
]

for rel, old, new in EDITS:
    path = ROOT / rel
    if not path.exists():
        print(f"!! нет файла {rel}")
        continue
    body = path.read_text(encoding="utf-8")
    count = body.count(old)
    if count != 1:
        print(f"!! {rel}: образец встречается {count} раз: {old[:50]}")
        continue
    path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: обновлено")
