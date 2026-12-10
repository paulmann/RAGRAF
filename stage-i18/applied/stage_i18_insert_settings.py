# -*- coding: utf-8 -*-
"""Вставка блока настроек брокера в src/ragraf/settings.py (этап И18).

Скрипт идемпотентен: повторный запуск не добавляет второй блок.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
TARGET = ROOT / "src" / "ragraf" / "settings.py"

ANCHOR = (
    '        "резервные копии и в панель.",\n'
    "})\n"
    "\n"
    "STORE_KEYS = EDITABLE + GLOBAL_ONLY\n"
)

MARKER = "# Брокер секретов: выдача по запросу и плановая смена (этап И18)"

BLOCK = '''# ---------------------------------------------------------------------------
# Брокер секретов: выдача по запросу и плановая смена (этап И18)
# ---------------------------------------------------------------------------
# Отдельный блок по той же причине, что у хранилища, изданий и внешнего доступа:
# эти ключи отвечают не «как индексировать», а «на сколько и по чьему разрешению
# выдаётся секрет». Свойство УСТАНОВКИ, а не отдельного корпуса: аренда и план
# смены одни на установку.
#
# Каждый ключ ЧТО-ТО МЕНЯЕТ; переключатель, который ничего не меняет, — дефект.
_BROKER_DEFAULTS = {
    # Брокер включён. Выключение останавливает ВЫДАЧУ и СМЕНУ, но не хранилище:
    # `secret_reveal` продолжает работать по правам записи. Так «выключить
    # брокера» не запирает владельца без доступа к его же паролям.
    "broker_enabled": True,
    # Причина выдачи обязательна. Выключение разрешает выдачу без причины, и это
    # видно в журнале: причина остаётся пустой, а не выдумывается.
    "broker_require_reason": True,
    # Срок аренды по умолчанию, если вызывающий его не назвал.
    "broker_default_ttl_minutes": 60,
    # Предел срока аренды: бессрочной выдачи нет.
    "broker_max_ttl_minutes": 1440,
    # Срок плановой смены по умолчанию, если он не назван при планировании.
    "broker_rotate_default_days": 90,
    # Длина генерируемого значения при смене (байт до кодирования).
    "broker_rotate_value_bytes": 24,
}

DEFAULTS.update(_BROKER_DEFAULTS)

BOUNDS.update({
    "broker_default_ttl_minutes": (1, 10080),
    "broker_max_ttl_minutes": (1, 10080),
    "broker_rotate_default_days": (1, 3650),
    "broker_rotate_value_bytes": (8, 256),
})

EDITABLE = EDITABLE + tuple(_BROKER_DEFAULTS)

GLOBAL_ONLY = GLOBAL_ONLY + tuple(_BROKER_DEFAULTS)

BOOLEAN_KEYS = BOOLEAN_KEYS + (
    "broker_enabled",
    "broker_require_reason",
)

DESCRIPTIONS.update({
    "broker_enabled":
        "Брокер секретов включён. Выключение останавливает выдачу по запросу и "
        "плановую смену, но не хранилище: `secret_reveal` продолжает работать по "
        "правам записи, поэтому выключение брокера не запирает владельца без "
        "доступа к его же паролям.",
    "broker_require_reason":
        "Требовать причину при выдаче аренды. Причина попадает в журнал доступа "
        "хранилища той же цепочкой хэшей. Выключение разрешает выдачу без "
        "причины, и пустая причина остаётся пустой, а не выдумывается.",
    "broker_default_ttl_minutes":
        "Срок аренды по умолчанию, если вызывающий его не назвал. По истечении "
        "срока аренда не действует и значение по ней не выдаётся.",
    "broker_max_ttl_minutes":
        "Предел срока аренды: запрос большего срока получает отказ bad_ttl. "
        "Бессрочной выдачи секрета нет — это и есть отличие аренды от права.",
    "broker_rotate_default_days":
        "Срок плановой смены по умолчанию. План хранится у записи; просроченные "
        "видны в режиме status операции broker_rotate.",
    "broker_rotate_value_bytes":
        "Длина генерируемого значения при смене (байт до кодирования). "
        "Применяется, когда новое значение не передано явно.",
})

STORE_KEYS = EDITABLE + GLOBAL_ONLY
'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if MARKER in text:
        print("блок уже есть — правка не нужна")
        return 0
    if text.count(ANCHOR) != 1:
        print(f"ОШИБКА: якорь встречается {text.count(ANCHOR)} раз, ожидался 1")
        return 2
    updated = text.replace(ANCHOR, BLOCK + "\n")
    TARGET.write_text(updated, encoding="utf-8", newline="")
    print(f"вставлено: {len(updated) - len(text)} символов; всего {len(updated)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
