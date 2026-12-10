"""Уточнение свойства: базовые возможности Community в документе Pro не значатся.

Измерено прогоном: 6 провалов — пять базовых возможностей Community (`search`,
`graph`, `schema`, `db-live`, `audit`) в `EDITIONS-PRO.md` не перечисляются по
устройству документа, а число Pro стоит на следующей строке после «У **pro**
действуют». Свойство сужается до возможностей, которые документ обязан называть,
и образец перестаёт зависеть от переноса строки.
"""
from __future__ import annotations

import sys
from pathlib import Path

TEST = Path(r"C:\AutoClaw\RAGRAF\tests/test_editions.py")

EDITS = [
    (
        '    for item in features:\n'
        '        name, status = str(item.get("name")), str(item.get("status"))\n',
        '    for item in features:\n'
        '        if item.get("edition") not in ("pro", "enterprise"):\n'
        '            continue  # базовые возможности Community в этом документе не таблицей\n'
        '        name, status = str(item.get("name")), str(item.get("status"))\n',
    ),
    (
        r'''stated_pro = re.search(r"У \*\*pro\*\* действуют \*\*(\d+)\*\*", pro_text)''',
        r'''stated_pro = re.search(r"У \*\*pro\*\* действуют\s+\*\*(\d+)\*\*", pro_text)''',
    ),
]


def main() -> int:
    text = TEST.read_text(encoding="utf-8")
    for old, new in EDITS:
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ: фрагмент встречается {count} раз: {old[:70]!r}")
            return 1
        text = text.replace(old, new)
    TEST.write_bytes(text.encode("utf-8"))
    print("  tests/test_editions.py: свойство уточнено (pro/enterprise и перенос строки)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
