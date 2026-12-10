#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""README: раздел «Other platforms» переписан под измеренный путь (этап 15).

Что было: «pip-путь на Linux и macOS **не проверен**». Замер 01.11.2026 на
чистой Debian: путь не работал по четырём причинам (см.
docs/03_implementation/INSTALL-FROM-SCRATCH.md). После правок он проверен
целиком, поэтому README говорит факт, а не оговорку, и называет три вещи,
которых в нём не было:

  * откуда взять Python 3.13 там, где системный 3.11 (без sudo);
  * где живёт состояние (`~/.ragraf`), чтобы обновление venv его не унесло;
  * `ensure --no-vectors` — путь без загрузки модели (иначе первый прогон
    висит без вывода, если до HuggingFace не достучаться).

Тот же текст дублируется в русском README (community/README.ru.md) — по
правилу проекта переводы не отстают от оригинала.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

OLD = '''### Other platforms

One path that works wherever Python 3.13+ exists:

```bash
git clone https://github.com/paulmann/RAGRAF.git
cd RAGRAF
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\\Scripts\\Activate.ps1
pip install -e .                # or: pip install -r requirements.txt
ragraf --version
```

The product also runs without installing the package, through a wrapper that puts `src/` on the path itself:

```bash
python tools/ragraf.py --version
```

> `scripts/install.ps1` is verified on Windows (PowerShell 7.6, Python 3.14.7). The `pip` path on Linux and macOS is **not verified** — the product was developed and measured on Windows.
'''

NEW = '''### Other platforms (verified on Linux)

Measured on a clean Debian 12 machine (no sudo, system Python 3.11) on 2026-11-01;
the full protocol with numbers is in `docs/03_implementation/INSTALL-FROM-SCRATCH.md`.

```bash
# 1. Python 3.13 if the system has an older one (no root needed):
curl -sSL -o py.tar.gz https://github.com/astral-sh/python-build-standalone/releases/download/20261026/cpython-3.13.18+20261026-x86_64-unknown-linux-gnu-install_only.tar.gz
mkdir -p python && tar xzf py.tar.gz -C python --strip-components=1

# 2. Install and check:
./python/bin/python3 -m venv .venv
. .venv/bin/activate
pip install ragraf-0.5.6-py3-none-any.whl    # or: pip install -e .   (from a checkout)
ragraf --version

# 3. First corpus without downloading the embedding model:
ragraf init /path/to/project
ragraf ensure --no-vectors /path/to/project
ragraf -p ~/.ragraf/config/<name>.yaml query search "your query"
```

Three facts this path depends on:

- **State lives outside the interpreter**: `~/.ragraf/` holds the registry,
  settings, secrets, licence and corpus configs (`RAGRAF_HOME` overrides it). A
  checkout keeps using its own `catalog/` and `config/`; only an installed
  package uses the home directory. Updating the virtual environment therefore
  does not lose the index.
- **`ensure --no-vectors`** builds a lexical index with no model download.
  Semantic search needs the model; the first run with vectors downloads ~240 MB
  and says so in the report before starting.
- **Three commands** are installed: `ragraf`, `ragraf-mcp` (stdio MCP server) and
  `ragraf-admin` (panel). `tools/*.py` wrappers keep working in a checkout.

The product also runs without installing the package, through a wrapper that puts `src/` on the path itself:

```bash
python tools/ragraf.py --version
```

> `scripts/install.ps1` is verified on Windows (PowerShell 7.6, Python 3.14.7) and
> now uses the same `~/.ragraf` home. The `pip` path on Linux is verified as of
> 2026-11-01; macOS has not been measured (no Mac in the lab).
'''

OLD_RU = '''### Другие платформы

Один общий путь, работает везде, где есть Python 3.13+:

```bash
git clone https://github.com/paulmann/RAGRAF.git
cd RAGRAF
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\\Scripts\\Activate.ps1
pip install -e .                # или: pip install -r requirements.txt
ragraf --version
```
'''

NEW_RU = '''### Другие платформы (проверено на Linux)

Замер 01.11.2026 на чистой Debian 12 (без sudo, системный Python 3.11); полный
протокол с числами — `docs/03_implementation/INSTALL-FROM-SCRATCH.md`.

```bash
# 1. Python 3.13, если системный старше (права root не нужны):
curl -sSL -o py.tar.gz https://github.com/astral-sh/python-build-standalone/releases/download/20261026/cpython-3.13.18+20261026-x86_64-unknown-linux-gnu-install_only.tar.gz
mkdir -p python && tar xzf py.tar.gz -C python --strip-components=1

# 2. Установка и проверка:
./python/bin/python3 -m venv .venv
. .venv/bin/activate
pip install ragraf-0.5.6-py3-none-any.whl    # либо pip install -e . из рабочей копии
ragraf --version

# 3. Первый корпус без загрузки модели эмбеддингов:
ragraf init /путь/к/проекту
ragraf ensure --no-vectors /путь/к/проекту
ragraf -p ~/.ragraf/config/<имя>.yaml query search "ваш запрос"
```

Три свойства, на которых держится этот путь:

- **состояние живёт вне интерпретатора**: `~/.ragraf/` — реестр, настройки,
  секреты, лицензия и конфиги корпусов (`RAGRAF_HOME` отводит каталог целиком);
  рабочая копия продолжает пользоваться своими `catalog/` и `config/`, домашний
  каталог использует только установленный пакет. Поэтому обновление venv не
  уносит индекс;
- **`ensure --no-vectors`** строит лексический индекс без загрузки модели;
  смысловой поиск требует модели, и первый прогон с векторами скачивает ~240 МБ,
  сказав об этом в отчёте ДО начала;
- **три команды**: `ragraf`, `ragraf-mcp` (MCP-сервер stdio), `ragraf-admin`
  (панель). Обёртки `tools/*.py` в рабочей копии продолжают работать.
'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    root = Path(args.root)
    for rel, old, new in (("README.md", OLD, NEW),):
        path = root / rel
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        print(f"{rel}: якорей {count}")
        if count != 1:
            raise SystemExit(f"{rel}: раздел не найден однозначно — правка не применена")
        text = text.replace(old, new, 1)
        out = path.with_name(path.name + ".new")
        out.write_text(text, encoding="utf-8", newline="\n")
        os.replace(out, path)
        print(f"  записано: {path} {path.stat().st_size} байт")
    ru = root / "community" / "README.ru.md"
    text = ru.read_text(encoding="utf-8")
    count = text.count(OLD_RU)
    print(f"community/README.ru.md: якорей {count}")
    if count != 1:
        raise SystemExit("русский раздел не найден однозначно")
    text = text.replace(OLD_RU, NEW_RU, 1)
    out = ru.with_name(ru.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, ru)
    print(f"  записано: {ru} {ru.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
