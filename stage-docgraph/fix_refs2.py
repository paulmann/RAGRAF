# -*- coding: utf-8 -*-
"""Поправить ссылки «файл:строка», сдвинувшиеся от правок этапа 2.

Сдвиг измерен `tools/check_line_refs.py`: пять пар «утверждение → объект» перестали
попадать в объект. Правка адресуется по признаку В КОДЕ, а не по старому номеру:
новый номер ищется поиском того же признака в живом файле, поэтому повторный
прогон после следующей правки снова назовёт верное место.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs2"

#: (документ, старый текст ссылки, файл, признак в коде, что взять — начало диапазона)
PAIRS = [
    ("AGENTS.md", "src/ragraf/indexer.py:776", "src/ragraf/indexer.py",
     "corpus.scan(", "line"),
    ("AGENTS.md", "src/ragraf/cli.py:382", "src/ragraf/cli.py",
     "record_index_run", "line"),
    ("docs/AGENTS-context.md", "src/ragraf/indexer.py:1734-1742", "src/ragraf/indexer.py",
     "cpg_downgrade", "range"),
    ("docs/AGENTS-context.md", "src/ragraf/indexer.py:410", "src/ragraf/indexer.py",
     "CPG в этом прогоне не собиралась", "range"),
    ("docs/AGENTS-context.md", "src/ragraf/cli.py:33", "src/ragraf/cli.py",
     "EXIT_UNAVAILABLE = ", "line"),
]


def find_line(path: Path, marker: str) -> int:
    lines = path.read_text(encoding="utf-8").splitlines()
    hits = [i for i, line in enumerate(lines, 1) if marker in line]
    if not hits:
        raise SystemExit(f"{path}: признак не найден: {marker}")
    return hits[0]


def main() -> int:
    BACKUP.mkdir(parents=True, exist_ok=True)
    changed = 0
    for doc, old_ref, code_file, marker, kind in PAIRS:
        doc_path = LIVE / doc
        text = doc_path.read_text(encoding="utf-8")
        if text.count(old_ref) != 1:
            raise SystemExit(f"{doc}: ссылка {old_ref} встречается "
                             f"{text.count(old_ref)} раз(а)")
        line = find_line(LIVE / code_file, marker)
        if kind == "range":
            suffix = f"{line}-{line + 8}"
        else:
            suffix = str(line)
        new_ref = f"{code_file}:{suffix}"
        shutil.copy2(doc_path, BACKUP / doc_path.name)
        doc_path.write_text(text.replace(old_ref, new_ref, 1),
                            encoding="utf-8", newline="\n")
        print(f"  {doc}: {old_ref} -> {new_ref} ({marker})")
        changed += 1
    print(f"исправлено ссылок: {changed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
