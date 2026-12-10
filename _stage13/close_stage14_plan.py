#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Закрытие этапа 14 в мастер-плане: строка итога в docs/00_plan/PLAN.md.

Зачем скриптом, а не руками: файл на 135 КБ, и правка «по месту» уже терялась
при параллельной правке другим агентом (случай 31.10.2026). Здесь — аддитивная
вставка раздела в конец файла, с проверкой «уже есть» и записью через
`<файл>.new` + `os.replace`.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

SECTION = """
## 16. Этап 14 — закрыт 01.11.2026: безопасность и границы

**Предмет.** Три отрицательных утверждения: ни один секрет не попадает в ответ
операции; аудит показывает каждую выдачу; права MCP ограничены и проверены
отказом. Разбор с числами и командами —
`docs/03_implementation/SECURITY-BOUNDARIES.md`.

**Измерено.** Значения 128 записей хранилища (3 короче 8 символов исключены как
ложные совпадения) искались в 20 ответах операций чтения, 65 509 текстах чанков,
88 160 именах узлов, 55 063 сигнатурах, 67 106 путях и записи карты
секретоносных мест: **совпадений 0**. Аудит: три выдачи — 450 → 453 строки с
причиной, выдача без причины — отказ `reason_required` и строка `denied`
(453 → 454).

**Найденный дефект.** Уровень выданного доступа записывался в журнал, но не
проверялся нигде: `ragraf-mcp-http.py` передавал серверу только метку
(`access_label`), поэтому доступ `{read}` мог вызвать `ragraf_secret_set` и
`ragraf_secret_delete`. Исправлено: таблица «инструмент → уровень»
(`access.py`), проверка в `mcp_server._call_tool` ДО обработчика, передача
`principal.scopes` из транспорта. Замер матрицы `read`/`write`/`admin`/`None` и
подсадка — в отчёте.

**Свойства.** `tests/test_secret_isolation.py` (30 проверок, герметичен:
хранилище и реестр в `%TEMP%`), группа `core` раннера. Подсадки: снять проверку
уровня — 4 провала; вернуть значение в `show` — 3 провала.

**Находки, не исправления.** `op_freshness` на корпусе без индекса отвечает
`OperationalError` вместо «индекса нет»; локальный CLI всегда получает права
владельца (так задумано, граница названа); проба прав оставила три заметки
`probe` в живом журнале — удалены после проверки в песочнице.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    path = Path(args.root) / "docs" / "00_plan" / "PLAN.md"
    text = path.read_text(encoding="utf-8")
    if "## 16. Этап 14 — закрыт" in text:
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
