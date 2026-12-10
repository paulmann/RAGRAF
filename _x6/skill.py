"""Навык `ragraf-core`: действующие числа и две новые операции в справочнике.

Числа навыка сверяются правилом `numbers_match_code` (source_rules), поэтому
правка обязательна; список операций обязан назвать новые, иначе агент будет
искать контракт пина в обход навыка.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

p = ROOT / "docs" / "skills" / "ragraf-core" / "reference" / "operations.md"
text = p.read_text(encoding="utf-8")
old = """Фасад объявляет **72 операции** вида `op_*` (`src/ragraf/facade.py`). Поверхность
инструментов агента — **79 инструментов** с префиксом `ragraf_`"""
new = """Фасад объявляет **74 операции** вида `op_*` (`src/ragraf/facade.py`). Поверхность
инструментов агента — **81 инструмент** с префиксом `ragraf_`"""
assert text.count(old) == 1
text = text.replace(old, new, 1)

# Строка таблицы: рядом с подготовкой корпуса, потому что это тот же слой
# «состояние продукта о себе».
anchor = "| Подготовка корпуса к индексации | `preflight` (издание pro) |"
rows = ("| Изменился ли контракт операции и знает ли об этом клиент | "
        "`contract_pin_status`, `contract_pin_approve` (издание enterprise) | "
        "`status`: пины с возрастом, расхождения с ОБОИМИ хешами, неподтверждённые "
        "операции и события журнала (`pin_mismatch` — описание разошлось с пином, "
        "`pin_break` — вызов имени, которого уже нет в описании); `approve`: пин на "
        "текущее описание, автор обязателен | поведения: пин описывает объявление, а "
        "не то, что операция делает; ключей ответа у операций, собранных из "
        "переменной |\n")
if anchor in text and "`contract_pin_status`" not in text:
    index = text.index(anchor)
    text = text[:index] + rows + text[index:]
    print("operations.md: строка contract_pin_*")
p.write_text(text, encoding="utf-8", newline="\n")
print("operations.md: числа и строки обновлены")

p = ROOT / "docs" / "skills" / "ragraf-core" / "SKILL.md"
text = p.read_text(encoding="utf-8")
old = """называли 18, 16 и 21. Действующие числа на 09.11.2026 — **79 инструментов**
   и **72 операции** (`src/ragraf/mcp_server.py`, `src/ragraf/facade.py`): к
   прежним добавились документный слой (`doc_*`), документный граф
   (`entity_neighbors`, `doc_relations`) и внешний доступ."""
new = """называли 18, 16 и 21. Действующие числа на 09.11.2026 — **81 инструмент**
   и **74 операции** (`src/ragraf/mcp_server.py`, `src/ragraf/facade.py`): к
   прежним добавились документный слой (`doc_*`), документный граф
   (`entity_neighbors`, `doc_relations`), подготовка корпуса (`preflight`),
   внешний доступ и пиннинг подписи операций (`contract_pin_*`)."""
assert text.count(old) == 1
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("SKILL.md: числа обновлены")
