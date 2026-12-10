# -*- coding: utf-8 -*-
"""Проба разбора режимов: у `search` теперь СВОЙ режим по умолчанию.

Измерено: `tests/test_cli_ops_dispatch.py` проверял, что у операции без режимов
значение по умолчанию — `full`, и брал `search` примером такой операции. После этапа 4
у `search` есть режимы (`auto`, `code`, `docs`, `themes`), и умолчание — `auto`.
Проба была верна для прежнего кода и стала неверной; правится она, а не код: подменять
поведение под устаревшую пробу значило бы держать `search` без режимов.

Заодно пример «операции без режимов» берётся у операции, у которой режимов правда нет
(`symbol`), — иначе следующая правка снова сделает эту пробу неверной.
"""

from __future__ import annotations

import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
TEST = LIVE / "tests" / "test_cli_ops_dispatch.py"

OLD = '''check(cli.resolve_mode("search", None) == "full",
      "операция без режимов получает значение по умолчанию")
'''

NEW = '''# С этапа 4 у `search` свои режимы (dual-level), и умолчание — `auto`. Пример
# «операции без режимов» поэтому взят у `symbol`: у неё режимов действительно нет.
check(cli.resolve_mode("search", None) == "auto",
      "поиск по умолчанию идёт в режиме auto (прежнее поведение)")
check(cli.resolve_mode("search", "docs") == "docs", "поиск принимает docs")
check(cli.resolve_mode("search", "themes") == "themes", "поиск принимает themes")
check(cli.resolve_mode("search", "code") == "code", "поиск принимает code")
check(cli.resolve_mode("symbol", None) == "full",
      "операция без режимов получает значение по умолчанию")
'''


def main() -> int:
    text = TEST.read_text(encoding="utf-8")
    if 'resolve_mode("search", None) == "auto"' in text:
        print("  проба уже правильная — пропуск")
        return 0
    if text.count(OLD) != 1:
        raise SystemExit(f"якорь: вхождений {text.count(OLD)} (нужно одно)")
    TEST.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
    print("  tests/test_cli_ops_dispatch.py: умолчание search = auto, пример — symbol")
    return 0


if __name__ == "__main__":
    sys.exit(main())
