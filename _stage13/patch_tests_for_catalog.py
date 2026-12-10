#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Этап 14, вторая часть: привести наборы в согласие с отводом каталога.

Что случилось. После правки «`vault`, `access`, `db_access` слушают
`RAGRAF_CATALOG_DIR`» раннер показал 5 упавших наборов из 64. Причина не в
продукте, а в двух местах, которые молча опирались на то, что эти три модуля
отвод ИГНОРИРУЮТ:

1. `tests/test_access_live.py` отводил живой `catalog/access_tokens.json` в
   сторону (`rename`) и ждал, что админ-панель создаст новый файл ИМЕННО в
   живом `catalog/`. Теперь панель пишет туда, куда указывает отвод (у раннера
   это каталог набора), поэтому файл по живому пути не появлялся —
   `FileNotFoundError`.
   Правка: тест берёт тот же каталог, что и панель, — из отвода, иначе живой.
   Логика «отвести и вернуть» остаётся: она защищает состояние и когда отвода
   нет (запуск руками).

2. Раннер копирует в каталог набора файлы состояния (`LIVE_STATE`), но в списке
   не было `db_access.json`. Пока модуль доступа к базам отвод игнорировал, набор
   читал живой файл; теперь он читает копию, где файла нет, — и четыре набора
   про базы падали на «нет такой таблицы» и «живая схема: 0 строк».
   Правка: `db_access.json` добавлен в `LIVE_STATE` (это настройка доступа, а не
   данные; копируется как `settings.json`).
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

ACCESS_OLD_HEAD = "    saved: list[tuple[Path, Path]] = []\n"
ACCESS_NEW_HEAD = '''    # Каталог, в который пишет админ-панель, — тот же, что выбирает отвод
    # (`RAGRAF_CATALOG_DIR`). Раньше тест знал только живой путь и потому
    # ломался, как только `access.py` начал отвод слушать: панель писала в
    # каталог набора, а файл искали в живом `catalog/`.
    state_dir = Path(os.environ.get("RAGRAF_CATALOG_DIR") or (REPO / "catalog"))
    saved: list[tuple[Path, Path]] = []
'''

LIVE_STATE_OLD = '''LIVE_STATE = ("settings.json", "catalog.json", "registry_history.jsonl",
              "sources.json", "access_tokens.json")'''

LIVE_STATE_NEW = '''LIVE_STATE = ("settings.json", "catalog.json", "registry_history.jsonl",
              "sources.json", "access_tokens.json", "db_access.json")'''


def patch(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        print(f"  {path.name}: вхождений {count} — {old.strip().splitlines()[0][:60]!r}")
        if count < 1:
            raise SystemExit(f"якорь не найден в {path}: {old[:60]!r}")
        text = text.replace(old, new)
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"  записано: {path} {path.stat().st_size} байт")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    root = Path(args.root)
    print("tests/test_access_live.py:")
    test = root / "tests" / "test_access_live.py"
    text = test.read_text(encoding="utf-8")
    # 1) каталог состояния берётся из отвода; 2) все пути теста — через него.
    if "state_dir = Path(os.environ.get" not in text:
        if "import os\n" not in text:
            text = text.replace("import json\n", "import json\nimport os\n", 1)
        text = text.replace(ACCESS_OLD_HEAD, ACCESS_NEW_HEAD, 1)
    before = text.count('REPO / "catalog"')
    text = text.replace('REPO / "catalog" / name', 'state_dir / name')
    text = text.replace('(REPO / "catalog" / "access_tokens.json")',
                        '(state_dir / "access_tokens.json")')
    print(f"  путей «REPO / catalog» было {before}, осталось {text.count('REPO / \"catalog\"')}")
    out = test.with_name(test.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, test)
    print(f"  записано: {test} {test.stat().st_size} байт")
    print("tools/check_all.py:")
    patch(root / "tools" / "check_all.py", [(LIVE_STATE_OLD, LIVE_STATE_NEW)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
