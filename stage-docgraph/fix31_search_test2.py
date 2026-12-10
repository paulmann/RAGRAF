# -*- coding: utf-8 -*-
"""Набор этапа 4: отказ CLI приходит от argparse, а не от `resolve_mode`.

Измерено: `query search <текст> --mode bogus` отвергается argparse раньше нашего
кода («invalid choice: 'bogus'», код 2), потому что `--mode` объявлен с общим
множеством значений. Это правильное поведение — отказ до запуска, — но текст
другой, и проверка обязана называть то, что действительно приходит.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "stage4"

OLD = '''    check("неверный параметр" in (cli.stderr or ""),
          "CLI: отказ объясняет параметр", (cli.stderr or "").strip()[:120])
'''

NEW = '''    # Отказ приходит от argparse (объявление `--mode` с закрытым перечнем), а не
    # от `resolve_mode`: проверка называет ФАКТИЧЕСКИЙ текст, иначе она охраняла бы
    # несуществующую ветку.
    check("invalid choice" in (cli.stderr or "")
          or "неверный параметр" in (cli.stderr or ""),
          "CLI: отказ объясняет допустимые значения",
          (cli.stderr or "").strip().splitlines()[-1][:160])
'''


def main() -> int:
    path = LIVE / "tests" / "test_docgraph_search.py"
    text = path.read_text(encoding="utf-8")
    count = text.count(OLD)
    if count != 1:
        raise SystemExit(f"вхождений {count} (нужно одно)")
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)
    path.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="\n")
    print("  tests/test_docgraph_search.py: отказ CLI проверяется по факту")
    return 0


if __name__ == "__main__":
    sys.exit(main())
