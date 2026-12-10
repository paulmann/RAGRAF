#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Этап 15: состояние RAGRAF не должно жить внутри каталога установки.

Замер 01.11.2026 на чистой машине (Debian, venv, python 3.13.18, колесо 0.5.6):

    $ ragraf init proj
    конфигурация уже существует: /home/cbs-test/i15-clean/venv/lib/python3.13/config/proj.yaml

То есть конфигурация корпуса легла ВНУТРЬ каталога интерпретатора, а не в
проект и не в домашний каталог пользователя. Причина одна: `paths.REPO`
считается как `parents[2]` от `src/ragraf/paths.py`; в рабочей копии это корень
репозитория, а в установленном колесе — `<venv>/lib/python3.13`, поэтому
`catalog/` (реестр, настройки, секреты, ЛИЦЕНЗИЯ) и `config/` попадают туда.

Последствия, которые это создаёт:
  * `init` отказывает на втором запуске («конфигурация уже существует»), потому
    что видит собственный файл в venv;
  * обновление venv (`pip install -U`) уносит реестр, секреты и лицензию
    вместе с интерпретатором — это ровно то, что запрещает критерий этапа 15
    «обновление без потери индекса»;
  * лицензия ищется в venv (`edition.LICENSE_FILE`), поэтому платное издание на
    установке не включается никогда.

Правка — три уровня выбора пути, все явные:

    1. переменная окружения (`RAGRAF_CATALOG_DIR`, `RAGRAF_CONFIG_DIR`,
       `RAGRAF_HOME`) — сильнее всего;
    2. рабочая копия (рядом с кодом есть `pyproject.toml` и `src/ragraf`) —
       путь остаётся прежним, как на этой машине;
    3. установка — `~/.ragraf/` (или `RAGRAF_HOME`), НЕ каталог интерпретатора.

Плюс те же правила применяются к четырём местам, которые считали путь сами:
`edition.py` (лицензия и открытый ключ), `admin_server.py` (снимки панели),
`client_setup.py` (конфиг для автозапуска), `attest.py` (конфиг по умолчанию).
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

PATHS_OLD_CATALOG = '''def catalog_dir() -> Path:
    """Каталог состояния: реестр разработок, настройки, журнал состава.

    Без переменной окружения — `catalog/` рядом с установленным RAGRAF, как
    было всегда. `RAGRAF_CATALOG_DIR` должен указывать на КАТАЛОГ; путь к
    файлу вместо каталога — ошибка вызывающей стороны, и здесь она не
    «исправляется» молча.
    """
    override = os.environ.get(CATALOG_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return REPO / "catalog"'''

PATHS_NEW_CATALOG = '''def home_dir() -> Path:
    """Домашний каталог состояния: `~/.ragraf`.

    Зачем отдельный уровень. Замер 01.11.2026 на чистой установке: `REPO`
    (два уровня вверх от этого файла) в установленном колесе — это
    `<venv>/lib/python3.13`, поэтому `catalog/` и `config/` попадали ВНУТРЬ
    каталога интерпретатора. Следствия: `init` отказывал на втором запуске,
    а обновление venv уносило реестр, секреты и лицензию.

    `RAGRAF_HOME` отводит домашний каталог целиком (песочница, перенос состояния
    на другую машину). Значение по умолчанию — `~/.ragraf`, тот же корень, куда
    `scripts/install.ps1` ставит свой venv: у продукта один дом, а не два.
    """
    override = os.environ.get(HOME_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".ragraf"


def is_checkout() -> bool:
    """Рядом с кодом лежит рабочая копия проекта, а не установка.

    Признак взят по двум файлам сразу: `pyproject.toml` в корне и каталог
    `src/ragraf`. В установленном колесе нет ни одного: `parents[2]` там —
    каталог интерпретатора.
    """
    root = install_root()
    return (root / "pyproject.toml").is_file() and (root / "src" / "ragraf").is_dir()


def install_root() -> Path:
    """Откуда запущен код: рабочая копия либо каталог установки."""
    return REPO


def catalog_dir() -> Path:
    """Каталог состояния: реестр разработок, настройки, журнал состава.

    Порядок: переменная окружения → рабочая копия (`<корень>/catalog`) →
    домашний каталог (`~/.ragraf/catalog`). `RAGRAF_CATALOG_DIR` должен
    указывать на КАТАЛОГ; путь к файлу вместо каталога — ошибка вызывающей
    стороны, и здесь она не «исправляется» молча.
    """
    override = os.environ.get(CATALOG_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    if is_checkout():
        return REPO / "catalog"
    return home_dir() / "catalog"'''

PATHS_OLD_CONFIG = '''    override = os.environ.get(CONFIG_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return REPO / "config"'''

PATHS_NEW_CONFIG = '''    override = os.environ.get(CONFIG_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    if is_checkout():
        return REPO / "config"
    return home_dir() / "config"'''

PATHS_OLD_DESCRIBE = '''        "catalog_dir": str(catalog_dir()),
        "catalog_source": "env" if env_catalog else "install",
        "settings_path": str(settings_path()),
        "settings_source": "env" if env_settings else (
            "env" if env_catalog else "install"),
        "config_dir": str(config_dir()),
        "config_source": "env" if env_config else "install",
    }'''

PATHS_NEW_DESCRIBE = '''        "catalog_dir": str(catalog_dir()),
        "catalog_source": source_of(env_catalog, env_settings),
        "settings_path": str(settings_path()),
        "settings_source": source_of(env_settings or env_catalog),
        "config_dir": str(config_dir()),
        "config_source": source_of(env_config),
        "install_root": str(install_root()),
        "home_dir": str(home_dir()),
        "layout": "checkout" if is_checkout() else "install",
    }


def source_of(env_used: str) -> str:
    """Откуда путь: переменная, рабочая копия или домашний каталог.

    Три значения, а не два: до этапа 15 ответ говорил «install» про путь,
    который на установке оказывался каталогом интерпретатора, — и разбор
    начинался с догадок.
    """
    if env_used:
        return "env"
    return "checkout" if is_checkout() else "home"'''

HOME_CONST_OLD = '''CONFIG_ENV = "RAGRAF_CONFIG_DIR"'''
HOME_CONST_NEW = '''CONFIG_ENV = "RAGRAF_CONFIG_DIR"

#: Имя переменной, отводящей домашний каталог состояния целиком (`~/.ragraf`).
#: Нужна там, где одна установка обслуживает несколько независимых наборов
#: состояния: песочница, перенос на другую машину, второй профиль.
HOME_ENV = "RAGRAF_HOME"'''

# --- места, которые считали путь сами -------------------------------------
EDIT_OLD_LICENSE = '''LICENSE_FILE = REPO / "catalog" / "edition.license"'''
EDIT_NEW_LICENSE = '''# Лицензия и открытый ключ живут в каталоге СОСТОЯНИЯ, а не рядом с кодом:
# на чистой установке `REPO` — это `<venv>/lib/python3.13`, и лицензия,
# положенная туда, теряется при обновлении venv (замер 01.11.2026).
def license_file() -> Path:
    return paths.state_file("edition.license")


def pubkey_file() -> Path:
    return paths.state_file("edition.pub")


LICENSE_FILE = license_file()'''

ADMIN_OLD_SLOW = '''_SLOW_SNAPSHOT = REPO / "catalog" / "admin_snapshot.json"'''
ADMIN_NEW_SLOW = '''def _slow_snapshot() -> Path:
    """Снимок панели: в каталоге состояния, а не рядом с кодом (этап 15)."""
    return paths.state_file("admin_snapshot.json")


_SLOW_SNAPSHOT = _slow_snapshot()'''

ADMIN_OLD_DETAIL = '''_DETAIL_SNAPSHOT = REPO / "catalog" / "admin_detail.json"'''
ADMIN_NEW_DETAIL = '''def _detail_snapshot() -> Path:
    return paths.state_file("admin_detail.json")


_DETAIL_SNAPSHOT = _detail_snapshot()'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    root = Path(args.root)

    def patch(rel: str, pairs: list[tuple[str, str]], *, need_import: bool = True,
              anchor: str = "from . import util") -> None:
        path = root / rel
        text = path.read_text(encoding="utf-8")
        for old, new in pairs:
            count = text.count(old)
            if count != 1:
                raise SystemExit(f"{rel}: якорь найден {count} раз — правка не применена\n{old[:80]}")
            text = text.replace(old, new, 1)
        if need_import and "from . import paths" not in text:
            if anchor not in text:
                raise SystemExit(f"{rel}: нет места для импорта paths")
            text = text.replace(anchor, "from . import paths\n" + anchor, 1)
        out = path.with_name(path.name + ".new")
        out.write_text(text, encoding="utf-8", newline="\n")
        os.replace(out, path)
        print(f"  записано: {path} {path.stat().st_size} байт")

    print("src/ragraf/paths.py:")
    patch("src/ragraf/paths.py",
          [(HOME_CONST_OLD, HOME_CONST_NEW),
           (PATHS_OLD_CATALOG, PATHS_NEW_CATALOG),
           (PATHS_OLD_CONFIG, PATHS_NEW_CONFIG),
           (PATHS_OLD_DESCRIBE, PATHS_NEW_DESCRIBE)],
          need_import=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
