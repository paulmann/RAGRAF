# -*- coding: utf-8 -*-
"""Регистрация инструментов брокера в src/ragraf/mcp_server.py (этап И18).

Три места, как у любой операции поверхности: описание инструмента, пометки
(readOnly/destructive) и обработчик. Скрипт идемпотентен.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
TARGET = ROOT / "src" / "ragraf" / "mcp_server.py"

MARKER = '"name": "ragraf_broker_issue"'

TOOLS_ANCHOR = '    {\n        "name": "ragraf_quality_suite",\n'
TOOLS_BLOCK = '''    {
        "name": "ragraf_broker_issue",
        "description": (
            "Выдача секрета по запросу: аренда со сроком, распорядителем и "
            "причиной. Значение отдаётся ОДИН раз: повтор получает lease_used, "
            "смена значения — lease_stale, истечение срока — lease_expired. "
            "Свою запись агент получает по правам хранилища, чужую — только от "
            "её автора. Возможность уровня pro (secret-broker); в сборке без "
            "модуля отвечает причиной, а не пустым ответом."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "secret": {"type": "string", "description": "имя секрета в хранилище"},
                "agent": {
                    "type": "string",
                    "description": "кому выдаётся аренда; пусто — вызывающему",
                },
                "ttl_minutes": {
                    "type": "integer", "default": 0,
                    "description": "срок аренды в минутах; 0 — как настроено, не «бессрочно»",
                },
                "reason": {"type": "string", "description": "причина выдачи (в журнал доступа)"},
                "reveal": {
                    "type": "boolean", "default": True,
                    "description": "погасить аренду сразу и вернуть значение",
                },
            },
            "required": ["secret"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_broker_rotate",
        "description": (
            "Плановая смена секрета: status — что запланировано и что просрочено, "
            "plan — задать срок смены, run — сменить значение сейчас (версия "
            "поднимается, все аренды записи отзываются). Значение в ответ не "
            "возвращается. Возможность уровня pro (secret-broker)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "secret": {"type": "string", "description": "имя секрета (нужно для plan и run)"},
                "mode": {
                    "type": "string", "enum": ["status", "plan", "run"],
                    "default": "status", "description": "вид работы",
                },
                "every_days": {
                    "type": "integer", "default": 0,
                    "description": "срок смены в сутках; 0 — как настроено",
                },
                "value": {
                    "type": "string",
                    "description": "новое значение; пусто — сгенерировать",
                },
                "reason": {"type": "string", "description": "причина смены (в журнал доступа)"},
            },
            "additionalProperties": False,
        },
    },
'''

ANNOT_ANCHOR = '    "ragraf_quality_suite": {\n'
ANNOT_BLOCK = '''    "ragraf_broker_issue": {
        "title": "Брокер секретов: аренда со сроком и распорядителем",
        "readOnlyHint": False, "destructiveHint": False, "idempotentHint": False,
        "openWorldHint": False,
    },
    "ragraf_broker_rotate": {
        "title": "Брокер секретов: план и смена значения",
        "readOnlyHint": False, "destructiveHint": True, "idempotentHint": False,
        "openWorldHint": False,
    },
'''

HANDLER_ANCHOR = ('            "ragraf_secret_policy": lambda a: self._op_vault'
                  '("secret_policy", a),\n')
HANDLER_BLOCK = '''            # Брокер секретов (этап И18): через фасад, потому что гейт издания
            # один и стоит на `op_*`. Значение проходит в ответ и не пишется ни
            # в журнал обращений, ни в журнал доступа.
            "ragraf_broker_issue": lambda a: f().op_broker_issue(
                secret=str(a.get("secret") or ""),
                agent=str(a.get("agent") or ""),
                ttl_minutes=int(a.get("ttl_minutes") or 0),
                reason=str(a.get("reason") or ""),
                reveal=bool(a.get("reveal", True)),
            ),
            "ragraf_broker_rotate": lambda a: f().op_broker_rotate(
                secret=str(a.get("secret") or ""),
                mode=str(a.get("mode") or "status"),
                every_days=int(a.get("every_days") or 0),
                value=str(a.get("value") or ""),
                reason=str(a.get("reason") or ""),
            ),
'''


def insert_once(text: str, anchor: str, block: str, label: str) -> str:
    count = text.count(anchor)
    if count != 1:
        raise SystemExit(f"ОШИБКА: якорь {label} встречается {count} раз")
    return text.replace(anchor, block + anchor, 1)


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if MARKER in text:
        print("инструменты уже зарегистрированы — правка не нужна")
        return 0
    before = len(text)
    text = insert_once(text, TOOLS_ANCHOR, TOOLS_BLOCK, "tools")
    text = insert_once(text, ANNOT_ANCHOR, ANNOT_BLOCK, "annotations")
    text = insert_once(text, HANDLER_ANCHOR, HANDLER_BLOCK, "handlers")
    TARGET.write_text(text, encoding="utf-8", newline="")
    print(f"вставлено: {len(text) - before} символов; всего {len(text)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
