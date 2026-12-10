"""Где RAGRAF хранит СОСТОЯНИЕ: каталог управления и файл глобальных настроек.

Назначение
    Один выбор пути на весь продукт. До этого модуля путь к `catalog/`
    вычислялся в семи местах независимо (`access.py`, `db_access.py`,
    `settings.py`, `sources.py`, `sso.py`, `vault.py`, `catalog.py`), и все семь
    указывали на каталог УСТАНОВКИ. Следствие измерено 30.10.2026: прогон
    проверок в песочнице писал в живой `catalog/settings.json` и в живой реестр
    разработок — то есть прогон менял состояние, на котором сам же и проверяет.

Два уровня переопределения
    1. `RAGRAF_CATALOG_DIR` — каталог состояния целиком (реестр, настройки,
       журнал состава, токены доступа). Им пользуется прогон проверок и любая
       песочница: одна переменная отводит все записи в отдельный каталог.
    2. `RAGRAF_SETTINGS_PATH` — только файл настроек. Нужен, когда песочнице
       требуется свой файл настроек, но реестр берётся настоящий.

    Переменные читаются при КАЖДОМ обращении, а не один раз при импорте:
    проверке это позволяет завести своё состояние уже после `import ragraf`,
    не перезапуская процесс.

Границы
    Модуль отвечает только за ПУТЬ. Он ничего не создаёт, не читает и не
    переносит: отсутствующий файл — это «настроек нет», а не повод завести
    каталог.
"""

from __future__ import annotations

import os
from pathlib import Path

#: Корень установки RAGRAF: два уровня вверх от `src/ragraf/paths.py`.
REPO = Path(__file__).resolve().parents[2]

#: Имя переменной, отводящей весь каталог состояния в другое место.
CATALOG_ENV = "RAGRAF_CATALOG_DIR"

#: Имя переменной, отводящей только файл глобальных настроек.
SETTINGS_ENV = "RAGRAF_SETTINGS_PATH"


def catalog_dir() -> Path:
    """Каталог состояния: реестр разработок, настройки, журнал состава.

    Без переменной окружения — `catalog/` рядом с установленным RAGRAF, как
    было всегда. `RAGRAF_CATALOG_DIR` должен указывать на КАТАЛОГ; путь к
    файлу вместо каталога — ошибка вызывающей стороны, и здесь она не
    «исправляется» молча.
    """
    override = os.environ.get(CATALOG_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return REPO / "catalog"


def settings_path() -> Path:
    """Файл глобальных настроек.

    `RAGRAF_SETTINGS_PATH` сильнее каталога состояния: если заданы обе
    переменные, настройки берутся из файла, названного явно. Так песочница
    может держать настоящий реестр и свои настройки — или наоборот.
    """
    override = os.environ.get(SETTINGS_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return catalog_dir() / "settings.json"


def state_file(name: str) -> Path:
    """Файл состояния по имени: `state_file("catalog.json")`.

    Короткая форма нужна, чтобы потребители не собирали путь сами: сборка
    пути в другом месте — это и есть способ снова разойтись.
    """
    return catalog_dir() / name


def describe() -> dict[str, str]:
    """Откуда взят путь: для ответа операции и для разбора прогона.

    Возвращает источник (`env` / `install`) рядом с путём — по одному пути
    нельзя понять, почему он такой, и разбор начинается с догадок.
    """
    env_catalog = os.environ.get(CATALOG_ENV, "").strip()
    env_settings = os.environ.get(SETTINGS_ENV, "").strip()
    return {
        "catalog_dir": str(catalog_dir()),
        "catalog_source": "env" if env_catalog else "install",
        "settings_path": str(settings_path()),
        "settings_source": "env" if env_settings else (
            "env" if env_catalog else "install"),
    }
