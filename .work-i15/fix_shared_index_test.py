"""Свойство общего индекса: объявление закрытых модулей — надмножество, не равенство.

Измерено прогоном после сведения поставки к одной: `pro_only` теперь объявляет все
десять закрытых путей (бывший список Pro плюс модули Enterprise), а проверка
требовала РОВНО два — свойство было про конкретную поставку Pro, которой больше
нет. Настоящий инвариант: оба пути общего индекса обязаны быть объявлены (иначе
модуль уедет в Community), и каждый объявленный путь обязан существовать.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
TEST = ROOT / "tests/test_shared_index.py"

OLD = '''    declared = rel.load_manifest(REPO / "tools/release/manifest-enterprise.toml", REPO).pro_only
    check(set(declared) == {module_rel, test_rel},
          "pro_only объявляет ровно два пути", str(declared))'''

NEW = '''    declared = rel.load_manifest(REPO / "tools/release/manifest-enterprise.toml", REPO).pro_only
    # Поставка одна (26.10.2026): в `pro_only` объявлены все закрытые модули, и
    # требовать «ровно два» значило бы проверять состав прежней поставки Pro.
    check({module_rel, test_rel} <= set(declared),
          "pro_only объявляет модуль общего индекса и его проверку", str(sorted(declared)))
    check(all((REPO / path).is_file() for path in declared),
          "каждый объявленный закрытый путь существует",
          str([path for path in declared if not (REPO / path).is_file()]))'''


def main() -> int:
    text = TEST.read_text(encoding="utf-8")
    if text.count(OLD) != 1:
        print(f"ОТКАЗ: фрагмент встречается {text.count(OLD)} раз")
        return 1
    TEST.write_bytes(text.replace(OLD, NEW).encode("utf-8"))
    print("  tests/test_shared_index.py: свойство про объявление закрытых модулей уточнено")
    return 0


if __name__ == "__main__":
    sys.exit(main())
