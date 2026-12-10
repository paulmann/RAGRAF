# -*- coding: utf-8 -*-
"""Инвентарь прав: брокер переведён в shipped, connectors и fleet убраны.

Этап И18. Инвентарь называет ГДЕ лежит код: у написанной возможности обязаны быть
файлы и проверка, у снятой строки в инвентаре нет вовсе — её место в разделе
`roadmap` базовой линии, а не здесь.
"""
from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(r"C:\AutoClaw\RAGRAF") / "enterprise" / "inventory.toml"

DECLARED_OLD = '''[[declared]]
feature = "secret-broker"
edition = "pro"
why = """
Многопользовательский брокер секретов. Хранилище на диске (`src/ragraf/vault.py`)
есть и остаётся в Community; здесь не хватает службы выдачи по запросу,
владельца, срока и отзыва — это по границам изданий и есть Pro.
"""

[[declared]]
feature = "connectors"
edition = "pro"
why = """
Коннекторы к внешним системам (SharePoint, Confluence, Jira, S3). Файлов нет:
не написан контракт запуска для каждого вида системы, а «запуск» без контракта
был бы заглушкой с видом работы.
"""

[[declared]]
feature = "fleet"
edition = "pro"
why = """
Управление парком установок: состояние и применение настроек. Файлов нет: нет
канала управления установками и подписанного пакета настроек, а зарегистрированных
установок, которыми можно управлять, в этой сборке нет.
"""
'''

SHIPPED_NEW = '''[[shipped]]
feature = "secret-broker"
edition = "pro"
files = ["src/ragraf/broker.py"]
tests = ["tests/test_broker.py"]
why = """
Брокер секретов: аренда со сроком, распорядитель, причина в журнале доступа,
одноразовое погашение, отказ при смене значения, план смены и её выполнение.
Хранилище (`src/ragraf/vault.py`, `src/ragraf/vault_ops.py`) остаётся в Community:
базовая безопасность не платная. Платное здесь — служба, которая решает «на
сколько и по чьему разрешению», а не «разрешено ли вообще».

Состояние аренд и планов лежит отдельным файлом `catalog/broker.json`: схема
`secrets.sqlite` не меняется. Ошибка здесь — не «неудобство», а тихое расширение
доступа, поэтому проверка `tests/test_broker.py` (44 свойства) доказывает
поведением: одноразовость, предел срока, отказ чужому распорядителю, отказ
просроченной и отозванной аренде, отказ аренде, выданной до смены значения,
и отказ на битом файле состояния (а не «начать с чистого листа»).
"""
'''

TAIL_OLD = '''# Объявленных и не написанных возможностей уровня Enterprise в базовой линии нет:
# четыре объявленные (`shared-index`, `secret-broker`, `connectors`, `fleet`)
# принадлежат уровню Pro и описаны здесь же, блоком ниже.
'''

TAIL_NEW = '''# Объявленных и не написанных возможностей в базовой линии больше нет (этап И18):
# `shared-index` и `secret-broker` написаны, `connectors` и `fleet` сняты из
# предмета уровней и названы в разделе `roadmap` файла
# `src/ragraf/edition_baseline.json` — с причиной, датой решения и операциями,
# которые понадобятся при возврате. Инвентарь снятое не описывает: инвентарь
# отвечает на вопрос «где лежит код», а кода нет.
'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if 'feature = "secret-broker"\n' in text and '[[declared]]' not in text:
        print("правка уже есть")
        return 0
    for old, new, label in ((DECLARED_OLD, SHIPPED_NEW, "broker → shipped, снятие двух"),
                            (TAIL_OLD, TAIL_NEW, "хвостовой комментарий")):
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"ОШИБКА: {label}: фрагмент встречается {count} раз")
        text = text.replace(old, new, 1)
        print(f"правка: {label}")
    TARGET.write_text(text, encoding="utf-8", newline="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
