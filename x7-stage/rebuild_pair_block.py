"""Чистка объявлений X7 и сборка одного блока заново.

Что случилось: блок объявлений дописывался в конец файла, то есть ПОСЛЕ точки
входа, и не читался; повторные прогоны добавили ещё несколько. Здесь все блоки
X7 удаляются, а затем строится один — перед `def main()`.
"""

from __future__ import annotations

import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
TOOL = ROOT / "tools" / "check_line_refs.py"
DOCS = ("docs/03_implementation/STALE-CASCADE.md",
        "docs/03_implementation/QUALITY-TRACES.md",
        "docs/03_implementation/DELIVERY-MAP.md",
        "docs/03_implementation/STAGES-X7.md")
REF = re.compile(r"(?P<path>(?:src|tools|tests|docs|community|enterprise|plugin)/"
                 r"[\w./-]+?\.(?:py|md|toml|json|ps1)):(?P<start>\d+)"
                 r"(?:-(?P<end>\d+))?")

tool = TOOL.read_bytes().decode("utf-8")

# 1. Удалить все блоки X7 (включая дописанные после точки входа).
removed = 0
while True:
    start = tool.find("# --- X7: каскад устаревания и трассы сбоев")
    if start < 0:
        break
    end = tool.find("\n)\n", start)
    if end < 0:
        print("[FAIL] конец блока не найден")
        sys.exit(1)
    tool = tool[:start] + tool[end + 3:]
    removed += 1
print(f"[ok ] удалено блоков: {removed}")

# 2. Два объявления абзаца CPG получают новую форму текста.
fixes = [
    ('anchor="При понижении покрытия CPG"',
     'anchor="При понижении покрытия CPG в отчёт пишется громкое предупреждение"'),
    ('anchor="прежний текст «CPG отключена"',
     'anchor="Прежний текст «CPG отключена в конфигурации» заменён"'),
]
for old, new in fixes:
    if tool.count(old) != 1:
        print(f"[warn] объявление не найдено: {old}")
        continue
    tool = tool.replace(old, new)
    print(f"[ok ] объявление: {new[:52]}")

# 3. Свежий блок объявлений по трём документам.
entries: list[str] = []
seen: set[tuple[str, str, str]] = set()
for rel in DOCS:
    path = ROOT / rel
    lines = path.read_bytes().decode("utf-8").split("\n")
    for line in lines:
        refs = list(REF.finditer(line))
        if len(refs) != 1:
            # Абзац с несколькими адресами объявлять нельзя: признак и адрес
            # связываются по порядку, и при правке одного числа порядок ломается.
            continue
        match = refs[0]
        target_path = ROOT / match.group("path")
        if not target_path.exists():
            continue
        target = target_path.read_bytes().decode("utf-8").split("\n")
        number = int(match.group("start"))
        if number < 1 or number > len(target):
            print(f"[warn] {rel}: адрес вне файла {match.group(0)}")
            continue
        marker = target[number - 1].strip() or next(
            (item.strip() for item in target[number - 1:number + 3]
             if item.strip()), "")
        if not marker:
            continue
        anchor = line.strip()
        key = (rel, anchor, match.group("path"))
        if key in seen:
            continue
        seen.add(key)
        entries.append(
            f'    dict(doc="{rel}",\n'
            f"         anchor={anchor!r},\n"
            f'         path="{match.group("path")}", marker={marker[:120]!r}),\n')

print(f"[ok ] объявлений собрано: {len(entries)}")
block = ("# --- X7: каскад устаревания, трассы сбоев, карта поставки ----\n"
         "PAIRS = PAIRS + (\n" + "".join(entries) + ")\n")
guard = tool.find("def main() -> int:")
if guard < 0:
    print("[FAIL] точка входа main не найдена")
    sys.exit(1)
tool = tool[:guard] + block + "\n\n" + tool[guard:]
TOOL.write_bytes(tool.encode("utf-8"))
ast.parse(tool)
print("[ok ] блок вставлен до main; разбор чист")
