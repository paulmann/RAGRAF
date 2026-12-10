# -*- coding: utf-8 -*-
"""Базовая линия изданий: secret-broker написан, connectors и fleet — в roadmap.

Этап И18. Правка текстовая (не перезапись JSON), чтобы разница читалась: у
каждой возможности ровно один статус, а снятое не исчезает из истории.
Строки собираются списками: тройные кавычки в этом файле однажды уже съели
текст, и повторять эту ошибку незачем.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
TARGET = ROOT / "src" / "ragraf" / "edition_baseline.json"


def block(*lines: str) -> str:
    return "\n".join(lines) + "\n"


SECRET_OLD = block(
    '    {',
    '      "name": "secret-broker",',
    '      "title": "брокер секретов: выдача доступа по запросу и плановая смена",',
    '      "edition": "pro",',
    '      "status": "declared",',
    '      "planned": "выдача доступа по запросу и плановая смена: не написан брокер как служба (срок, владелец, отзыв); хранилище секретов есть, автоматической выдачи по запросу и плановой смены нет",',
    '      "operations": [',
    '        "broker_issue",',
    '        "broker_rotate"',
    '      ]',
    '    },',
)

SECRET_NEW = block(
    '    {',
    '      "name": "secret-broker",',
    '      "title": "брокер секретов: выдача доступа по запросу (аренда со сроком, распорядителем и причиной) и плановая смена значения",',
    '      "edition": "pro",',
    '      "status": "shipped",',
    '      "operations": [',
    '        "broker_issue",',
    '        "broker_rotate"',
    '      ]',
    '    },',
)

CONNECTORS_OLD = block(
    '    {',
    '      "name": "connectors",',
    '      "title": "коннекторы к внешним системам: перечень и запуск",',
    '      "edition": "pro",',
    '      "status": "declared",',
    '      "planned": "перечень и запуск коннекторов к внешним системам: не написан контракт запуска для каждого вида внешней системы (адрес, права, повторы), без него «запуск» был бы заглушкой с видом работы",',
    '      "operations": [',
    '        "connector_list",',
    '        "connector_run"',
    '      ]',
    '    },',
)

FLEET_OLD = block(
    '    {',
    '      "name": "fleet",',
    '      "title": "управление парком установок: состояние и применение настроек",',
    '      "edition": "pro",',
    '      "status": "declared",',
    '      "planned": "состояние и применение настроек парка установок: не написан канал управления установками и подписанный пакет настроек; зарегистрированных установок, которыми можно управлять, в этой сборке нет",',
    '      "operations": [',
    '        "fleet_status",',
    '        "fleet_apply"',
    '      ]',
    '    },',
)

TAIL_OLD = block(
    '      ]',
    '    }',
    '  ]',
    '}',
)

TAIL_NEW = block(
    '      ]',
    '    }',
    '  ],',
    '  "roadmap": [',
    '    {',
    '      "name": "connectors",',
    '      "title": "коннекторы к внешним системам: перечень и запуск",',
    '      "decided": "2026-10-26",',
    '      "why": "Снято из предмета уровней лицензии: коннектор без внешней системы, на которой его поведение можно доказать, был бы заглушкой с видом работы. Возврат в состав возможен только вместе с контрактом запуска (адрес, права, повторы) и живой проверкой на настоящей системе.",',
    '      "operations_left": [',
    '        "connector_list",',
    '        "connector_run"',
    '      ]',
    '    },',
    '    {',
    '      "name": "fleet",',
    '      "title": "управление парком установок: состояние и применение настроек",',
    '      "decided": "2026-10-26",',
    '      "why": "Снято из предмета уровней лицензии: канал управления установками и подписанный пакет настроек не написаны, а зарегистрированных установок, которыми можно управлять, в этой сборке нет. Обещать управление парком, не имея ни канала, ни парка, значило бы продавать отсутствующее.",',
    '      "operations_left": [',
    '        "fleet_status",',
    '        "fleet_apply"',
    '      ]',
    '    }',
    '  ]',
    '}',
)


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОШИБКА: {label}: фрагмент встречается {count} раз, ожидался 1")
    return text.replace(old, new, 1)


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if '"roadmap"' in text:
        print("roadmap уже есть — правка не нужна")
        return 0
    text = replace_once(text, SECRET_OLD, SECRET_NEW, "secret-broker → shipped")
    text = replace_once(text, CONNECTORS_OLD, "", "connectors → roadmap")
    text = replace_once(text, FLEET_OLD, "", "fleet → roadmap")
    text = replace_once(text, TAIL_OLD, TAIL_NEW, "раздел roadmap")
    TARGET.write_text(text, encoding="utf-8", newline="")
    print(f"готово; всего {len(text)} символов")
    return 0


if __name__ == "__main__":
    sys.exit(main())
