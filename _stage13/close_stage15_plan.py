#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Закрытие этапа 15 в мастер-плане: раздел 17 в docs/00_plan/PLAN.md."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

SECTION = """
## 17. Этап 15 — закрыт 01.11.2026: издания и установка с нуля

**Предмет.** Три критерия: установка на чистой машине по документу без ручных
шагов; обновление без потери индекса; лицензионный гейт отказывает Community на
Pro-операции. Разбор с числами и протоколом —
`docs/03_implementation/INSTALL-FROM-SCRATCH.md`.

**Чистая машина** (тестовый Linux-хост, Debian 12, аккаунт без sudo, системный
Python 3.11.2, свежий venv, Python 3.13.18 из python-build-standalone). Путь
`venv + pip`, который README называл непроверенным, сначала не работал по
четырём причинам, все измерены:

1. `ragraf init` создавал конфигурацию в `venv/lib/python3.13/config/` — то есть
   реестр, настройки, секреты, лицензия и конфиги корпусов жили ВНУТРИ каталога
   интерпретатора (`paths.REPO = parents[2]`), и обновление venv уносило их;
2. `ragraf ensure` висел 10+ минут без вывода: тянул модель эмбеддингов, а флага
   «без векторов» у `ensure` не было;
3. в колесе была одна команда `ragraf`: `tools/` в пакет не попадает, MCP-сервер
   и панель на установке запускать было нечем;
4. лицензия искалась в `REPO/catalog/edition.license`, то есть в venv — платное
   издание не включилось бы никогда.

**Исправлено.** Три явных уровня пути состояния (переменная → рабочая копия →
`~/.ragraf`), тем же правилом переведены `edition.py`, `admin_server.py`,
`client_setup.py`, `attest.py`; `ensure --no-vectors` с проведением значения до
`Indexer.run` и строкой о загрузке модели; команды `ragraf-mcp` и `ragraf-admin`
в пакет.

**Замеры после правки.** `init` → `~/.ragraf/config/proj.yaml`; `ensure
--no-vectors` → корпус создан за 0,44 с, поиск по совпадающему слову находит
файл; `ragraf-mcp` из колеса отвечает на `initialize` (69 инструментов);
Community отказывает `ragraf_siem_export` строкой
`EditionRefusal … появляется в издании enterprise`, а на машине с лицензией
Enterprise та же операция разрешена. Обновление 0.5.0 → 0.5.6 (сборки 0.6.0 нет,
артефакт 0.5.0 реконструирован) сохраняет реестр, ревизию и поиск.

**Свойства.** `tests/test_install_layout.py` (15) и
`tests/test_install_from_scratch.py` (15), группа `core`. Подсадки: вернуть
`REPO/"catalog"` — 5 провалов; убрать `with_vectors` — 2; убрать `ragraf-admin`
из `[project.scripts]` — 1.

**Осталось за границей.** Предел ожидания загрузки модели не введён (нужен
watchdog над сетевой библиотекой); HTTP-транспорт MCP в колесо не входит; macOS
не замерялся; настоящего релиза 0.5.0 нет, поэтому обновление измерено на
сборке с тем же кодом и номером 0.5.0 в метаданных.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    path = Path(args.root) / "docs" / "00_plan" / "PLAN.md"
    text = path.read_text(encoding="utf-8")
    if "## 17. Этап 15 — закрыт" in text:
        print("раздел уже есть — ничего не меняю")
        return 0
    text = text.rstrip() + "\n" + SECTION
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
