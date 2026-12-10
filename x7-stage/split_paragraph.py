"""Развязка двух адресов одного абзаца и загрузка объявлений X7.

Причина правки (замерено): в абзаце стояли ДВА адреса с двумя признаками, и
проверка связывает признак с адресом по порядку — при правке одного числа
порядок ломался, и адреса «переезжали» между утверждениями. Лечится не новой
эвристикой, а формой текста: одно утверждение — один адрес в своём абзаце.
"""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "docs" / "AGENTS-context.md"
TOOL = ROOT / "tools" / "check_line_refs.py"

text = DOC.read_bytes().decode("utf-8")
old = (
    "(`src/ragraf/revisions.py:246-264`). При понижении покрытия CPG в отчёт пишется\n"
    "громкое предупреждение и метрики `cpg_downgrade` / `cpg_downgrade_note`\n"
    "(`src/ragraf/indexer.py:488`), а прежний текст «CPG отключена\n"
    "в конфигурации» заменён на «CPG в этом прогоне не собиралась (режим без CPG)»\n"
    "(`src/ragraf/indexer.py:446`): первое утверждало настройку, второе называет факт\n"
    "прогона.\n"
)
new = (
    "(`src/ragraf/revisions.py:246-264`).\n"
    "\n"
    "При понижении покрытия CPG в отчёт пишется громкое предупреждение и метрики\n"
    "`cpg_downgrade` / `cpg_downgrade_note` (`src/ragraf/indexer.py:1841`).\n"
    "\n"
    "Прежний текст «CPG отключена в конфигурации» заменён на «CPG в этом прогоне\n"
    "не собиралась (режим без CPG)» (`src/ragraf/indexer.py:446`): первое\n"
    "утверждало настройку, второе называет факт прогона.\n"
)
if text.count(old) != 1:
    print(f"[FAIL] абзац не найден: вхождений {text.count(old)}")
    sys.exit(1)
text = text.replace(old, new)
DOC.write_bytes(text.encode("utf-8"))
print("[ok ] абзац разделён: один адрес — одно утверждение")

tool = TOOL.read_bytes().decode("utf-8")
# 1. Объявления двух утверждений получают новую форму текста.
old_a = 'anchor="При понижении покрытия CPG"'
new_a = 'anchor="При понижении покрытия CPG в отчёт пишется громкое предупреждение"'
old_b = 'anchor="прежний текст «CPG отключена"'
new_b = 'anchor="Прежний текст «CPG отключена в конфигурации» заменён"'
for old_s, new_s in ((old_a, new_a), (old_b, new_b)):
    if tool.count(old_s) != 1:
        print(f"[FAIL] объявление не найдено: {old_s}")
        sys.exit(1)
    tool = tool.replace(old_s, new_s)
    print(f"[ok ] объявление: {new_s[:50]}")

# 2. Блок объявлений X7 обязан стоять ДО точки входа, иначе он не читается.
start = tool.find("# --- X7: каскад устаревания и трассы сбоев")
if start < 0:
    print("[FAIL] блок X7 не найден")
    sys.exit(1)
block = tool[start:]
head = tool[:start]
while block.rstrip().endswith(")") and "\n\n\n" in block:
    break
guard = head.find("def main() -> int:")
if guard < 0:
    print("[FAIL] точка входа main не найдена")
    sys.exit(1)
tool = head[:guard] + block.rstrip("\n") + "\n\n\n" + head[guard:]
TOOL.write_bytes(tool.encode("utf-8"))
import ast  # noqa: E402 — проверка разбора после правки

ast.parse(tool)
print("[ok ] блок объявлений перенесён до main; разбор чист")
