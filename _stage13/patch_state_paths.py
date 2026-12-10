#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Этап 15, часть 2: лицензия, снимки панели и конфиг автозапуска — в каталог состояния.

Замер 01.11.2026: `edition.py:58` держал `LICENSE_FILE = REPO / "catalog" /
"edition.license"`. На установке `REPO` — это `<venv>/lib/python3.13`, поэтому
платная лицензия, положенная рядом с кодом, не находится вообще, а положенная в
venv — теряется при его обновлении. Тот же класс ошибки у `admin_server.py`
(снимки панели) и `client_setup.py` (путь конфига для автозапуска).

Правка: все четыре места берут путь через `paths`, то есть в рабочей копии
остаются как были, а на установке уходят в `~/.ragraf/`.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

ED_OLD = '''LICENSE_FILE = REPO / "catalog" / "edition.license"'''
ED_NEW = '''def license_file() -> Path:
    """Лицензия: в каталоге СОСТОЯНИЯ, а не рядом с кодом.

    На установке `REPO` — это `<venv>/lib/python3.13`. Лицензия, положенная
    туда, не находится вовсе, а найденная теряется при обновлении venv.
    Замер 01.11.2026 на чистой установке.
    """
    return paths.state_file("edition.license")


def pubkey_file() -> Path:
    """Открытый ключ проверки лицензии: там же, где лицензия."""
    return paths.state_file("edition.pub")


LICENSE_FILE = license_file()'''

PUB_OLD = '''PUBKEY_FILE = REPO / "catalog" / "edition.pub"'''
PUB_NEW = '''PUBKEY_FILE = pubkey_file()'''

ED_IMPORT_ANCHOR = "from . import signing, util"
ED_IMPORT_NEW = "from . import paths, signing, util"

ADMIN_OLD = '''_SLOW_SNAPSHOT = REPO / "catalog" / "admin_snapshot.json"'''
ADMIN_NEW = '''# Снимки панели — тоже состояние: путь через `paths` (этап 15), иначе на
# установке они писались в каталог интерпретатора.
_SLOW_SNAPSHOT = paths.state_file("admin_snapshot.json")'''

ADMIN_OLD_DET = '''_DETAIL_SNAPSHOT = REPO / "catalog" / "admin_detail.json"'''
ADMIN_NEW_DET = '''_DETAIL_SNAPSHOT = paths.state_file("admin_detail.json")'''

ADMIN_IMPORT_ANCHOR = "from ragraf import access as access_mod  # noqa: E402"
ADMIN_IMPORT_NEW = ("from ragraf import access as access_mod  # noqa: E402\n"
                    "from ragraf import paths as paths_mod  # noqa: E402")

CLIENT_OLD = '''ADMIN_CONFIG = REPO / "config" / "ragraf.yaml"'''
CLIENT_NEW = '''# Конфиг корпуса для автозапуска клиента: путь через `paths` (этап 15).
ADMIN_CONFIG = paths.config_dir() / "ragraf.yaml"'''

ATTEST_OLD = '''                else REPO / "config" / "ragraf.yaml")'''
ATTEST_NEW = '''                else paths.config_dir() / "ragraf.yaml")'''


def patch(root: Path, rel: str, pairs: list[tuple[str, str]],
          import_line: str | None = None, anchor: str = "") -> None:
    path = root / rel
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{rel}: якорь найден {count} раз — правка не применена: {old[:70]!r}")
        text = text.replace(old, new, 1)
    if import_line and import_line not in text:
        if anchor not in text:
            raise SystemExit(f"{rel}: нет якоря импорта")
        text = text.replace(anchor, import_line, 1)
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"  записано: {path} {path.stat().st_size} байт")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    root = Path(args.root)
    print("src/ragraf/edition.py:")
    patch(root, "src/ragraf/edition.py",
          [(ED_OLD, ED_NEW), (PUB_OLD, PUB_NEW)],
          import_line=ED_IMPORT_NEW, anchor=ED_IMPORT_ANCHOR)
    print("src/ragraf/admin_server.py:")
    patch(root, "src/ragraf/admin_server.py",
          [(ADMIN_OLD, ADMIN_NEW), (ADMIN_OLD_DET, ADMIN_NEW_DET)],
          import_line=ADMIN_IMPORT_NEW, anchor=ADMIN_IMPORT_ANCHOR)
    print("src/ragraf/client_setup.py:")
    text = (root / "src/ragraf/client_setup.py").read_text(encoding="utf-8")
    if "from . import paths" not in text and "from ragraf import paths" not in text:
        # в этом модуле импорт относительный
        if "from . import util" in text:
            patch(root, "src/ragraf/client_setup.py", [(CLIENT_OLD, CLIENT_NEW)],
                  import_line="from . import paths\nfrom . import util",
                  anchor="from . import util")
        else:
            raise SystemExit("client_setup.py: не найден импорт util")
    else:
        patch(root, "src/ragraf/client_setup.py", [(CLIENT_OLD, CLIENT_NEW)])
    print("src/ragraf/attest.py:")
    text = (root / "src/ragraf/attest.py").read_text(encoding="utf-8")
    if "from . import paths" not in text:
        raise SystemExit("attest.py: нет импорта paths — добавьте вручную")
    patch(root, "src/ragraf/attest.py", [(ATTEST_OLD, ATTEST_NEW)])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
