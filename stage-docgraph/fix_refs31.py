# -*- coding: utf-8 -*-
"""Документ этапа 3.1: адреса в тексте — полные, и объявленные с причиной.

Измерено сразу после вставки раздела: `check_line_refs` увидел 5 неверных ссылок —
три из них были мои. Две — короткие имена (`SKILL.md:102-103`,
`reference/repair.md:201`): проверка справедливо считает их путями от корня и не
находит файла. Третья — полный путь, но без пары и без причины.

Причина для всех трёх одна и та же и честная: адрес фиксирует ПРЕЖНЕЕ состояние
(в файлах теперь другие числа по тем же строкам), объект исправлен. Это ключ `C`
списка причин, а не «проверять нечего».
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

BT = chr(96)
LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage31"

TEXT_PAIRS = [
    (f"{BT}SKILL.md:102-103{BT}", f"{BT}docs/skills/ragraf-core/SKILL.md:102-103{BT}"),
    (f"{BT}reference/repair.md:201{BT}",
     f"{BT}docs/skills/ragraf-core/reference/repair.md:201{BT}"),
]

DECLARED_OLD = '''    # docs/AGENTS-context.md
    dict(doc="docs/AGENTS-context.md", ref="tools/ragraf.py:15-19", key="E"),
'''

DECLARED_NEW = '''    # docs/AGENTS-context.md
    # Адреса прежнего состояния навыка (этап 3.1): числа по этим строкам исправлены,
    # ссылка фиксирует дефект, а не текущее содержимое.
    dict(doc="docs/AGENTS-context.md",
         ref="docs/skills/ragraf-core/reference/operations.md:8-9", key="C"),
    dict(doc="docs/AGENTS-context.md",
         ref="docs/skills/ragraf-core/SKILL.md:102-103", key="C"),
    dict(doc="docs/AGENTS-context.md",
         ref="docs/skills/ragraf-core/reference/repair.md:201", key="C"),
    dict(doc="docs/AGENTS-context.md", ref="tools/ragraf.py:15-19", key="E"),
'''


def main() -> int:
    BACKUP.mkdir(parents=True, exist_ok=True)
    context = LIVE / "docs" / "AGENTS-context.md"
    text = context.read_text(encoding="utf-8")
    for old, new in TEXT_PAIRS:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{old}: вхождений {count} (нужно одно)")
        text = text.replace(old, new, 1)
        print(f"  AGENTS-context.md: {old} → {new}")
    shutil.copy2(context, BACKUP / context.name)
    context.write_text(text, encoding="utf-8", newline="\n")

    checker = LIVE / "tools" / "check_line_refs.py"
    code = checker.read_text(encoding="utf-8")
    count = code.count(DECLARED_OLD)
    if count != 1:
        raise SystemExit(f"якорь DECLARED: вхождений {count} (нужно одно)")
    shutil.copy2(checker, BACKUP / checker.name)
    checker.write_text(code.replace(DECLARED_OLD, DECLARED_NEW, 1),
                       encoding="utf-8", newline="\n")
    print("  check_line_refs.py: три адреса объявлены с причиной C")
    return 0


if __name__ == "__main__":
    sys.exit(main())
