#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Вставка модели прав MCP в src/ragraf/access.py (этап 14).

Правка одна и аддитивная: рядом с моделью доступов появляется таблица
«инструмент → минимальный уровень» и функция проверки. Никакой существующий
код не меняется — `access.py` правится только добавлением блока после
констант уровней.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

ANCHOR = 'SCOPES = ("read", "write", "admin")\nDEFAULT_SCOPES = ("read",)\n'

BLOCK = '''SCOPES = ("read", "write", "admin")
DEFAULT_SCOPES = ("read",)

# --- Права MCP: инструмент → минимальный уровень ---------------------------
#
# Зачем это здесь, а не в обработчиках. Замер этапа 14 (01.11.2026): сервер
# MCP принимал значение доступа и записывал его метку, но САМ УРОВЕНЬ не
# проверял нигде — `_dispatch` передавал только `access_label`. То есть выданный
# доступ `{read}` мог вызвать `ragraf_secret_set` или `ragraf_secret_delete`, и
# отказ не наступал. Проверка прав обязана стоять в одной точке, через которую
# проходят все вызовы инструментов, иначе вторая точка разойдётся с первой.
#
# Уровни:
#   read  — всё, что только читает индекс, хранилище и файлы;
#   write — меняет состояние: заметки, задачи, подтверждения дрейфа, компакция,
#           прореживание журнала, запуск индексации, выбор корпуса;
#   admin — выдача значения секрета и управление хранилищем, отправка во внешнюю
#           систему и выпуск/ротация ключей посредника; одним словом — операции,
#           последствия которых видит кто-то кроме этого корпуса.
#
# Почему в списке именно эти имена: перечислено то, что МЕНЯЕТ состояние или
# выходит за пределы машины. Всё остальное — чтение; добавлять инструмент в
# `write`/`admin` «на всякий случай» нельзя: запрет без основания отучает
# подтверждать, зато мешает работе.

WRITE_TOOLS: frozenset[str] = frozenset({
    "ragraf_note",          # пишет заметку
    "ragraf_task",          # ставит метку задачи на ход работы
    "ragraf_drift_ack",     # подтверждает запись журнала расхождений
    "ragraf_compact",       # меняет хранилище
    "ragraf_quality_prune", # прореживает журнал проверок
    "ragraf_ensure",        # запускает переиндексацию
    "ragraf_use_project",   # переключает корпус сервера
    "ragraf_doc_ocr",       # сохраняет извлечённый текст
    "ragraf_secret_set",    # создаёт или заменяет секрет
    "ragraf_write_check",   # проверка плана записи — чтение, но оставлена в read
})

ADMIN_TOOLS: frozenset[str] = frozenset({
    "ragraf_secret_reveal",  # выдаёт ЗНАЧЕНИЕ секрета
    "ragraf_secret_grant",   # расширяет права на запись
    "ragraf_secret_revoke",  # сужает права
    "ragraf_secret_delete",  # удаляет безвозвратно
    "ragraf_siem_test",      # отправляет событие во внешнюю систему
    "ragraf_siem_export",    # выгружает журнал наружу
    "ragraf_broker_issue",   # выпускает ключ посредника
    "ragraf_broker_rotate",  # меняет ключ посредника
    "ragraf_license_offline",  # работает с лицензией
    "ragraf_attest_bundle",    # собирает пакет подтверждения
})

#: «write_check» — только проверка плана записи, состояние не меняет. Исключение
#: названо явно, чтобы его не пришлось угадывать по имени.
READ_OVERRIDE: frozenset[str] = frozenset({"ragraf_write_check"})


def required_scope(tool: str) -> str:
    """Минимальный уровень доступа для инструмента MCP.

    Неизвестное имя получает `read`: отказ по незнакомому инструменту никому не
    помог бы (сам вызов всё равно не найдёт обработчика), а падение проверки
    прав сломало бы работу сервера.
    """
    name = str(tool or "").strip()
    if name in READ_OVERRIDE:
        return "read"
    if name in ADMIN_TOOLS:
        return "admin"
    if name in WRITE_TOOLS:
        return "write"
    return "read"


def scope_allows(scopes, tool: str) -> tuple[bool, str, str]:
    """Проверить право на инструмент. Возвращает (разрешено, нужен, почему нет).

    `scopes = None` — вызывающий не объявил уровень (stdio-сервер локального
    клиента, CLI, тесты): проверка не применяется, и это названо в причине,
    а не замалчивается. Пустой список — объявлен, но пуст: тогда нужен `read`,
    и он не выдан.
    """
    need = required_scope(tool)
    if scopes is None:
        return True, need, "уровень не объявлен: локальный вызов без доступа"
    granted = {str(scope) for scope in scopes}
    if need == "read":
        ok = bool(granted & {"read", "write", "admin"})
    elif need == "write":
        ok = bool(granted & {"write", "admin"})
    else:
        ok = "admin" in granted
    if ok:
        return True, need, ""
    return False, need, (f"нужен уровень {need}: выданный доступ даёт "
                         f"{', '.join(sorted(granted)) or 'ничего'}")
'''

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=r"C:\AutoClaw\RAGRAF")
    args = parser.parse_args()
    path = Path(args.root) / "src" / "ragraf" / "access.py"
    text = path.read_text(encoding="utf-8")
    if "def required_scope(" in text:
        print("блок прав уже вставлен — ничего не меняю")
        return 0
    if ANCHOR not in text:
        raise SystemExit("НЕ НАЙДЕН якорь в access.py — правка не применена")
    text = text.replace(ANCHOR, BLOCK, 1)
    out = path.with_name(path.name + ".new")
    out.write_text(text, encoding="utf-8", newline="\n")
    os.replace(out, path)
    print(f"записано: {path} {path.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
