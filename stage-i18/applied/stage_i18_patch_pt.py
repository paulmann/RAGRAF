# -*- coding: utf-8 -*-
"""PRO-TIER.md: закрытых модулей 12, брокер в таблице возможностей (этап И18).

Правки:
  * строка «закрытых модулей (pro_only) 0 | 10» → 12 (добавлены broker.py и его
    проверка);
  * таблица «что открывает лицензия» получает строку брокера, а абзац «объявлено
    и не написано — три» заменяется решением: брокер написан, две сняты;
  * та же поправка в разделе о поставке (строка про missing).
"""
from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(r"C:\AutoClaw\RAGRAF") / "enterprise" / "PRO-TIER.md"

MODULES_OLD = "| закрытых модулей (`pro_only`) | 0 | 10 |\n"
MODULES_NEW = "| закрытых модулей (`pro_only`) | 0 | 12 |\n"

HEAD_OLD = '''инвентарь Pro не пересказывает их, а ссылается. Замер 26.10.2026: написано и
включается лицензией Pro **8 возможностей** (пять базовых Community, `quality-loop`,
`shared-index`), объявлено и не написано — три.
'''
HEAD_NEW = '''инвентарь Pro не пересказывает их, а ссылается. Замер 26.10.2026 (этап И18):
написано и включается лицензией Pro **8 возможностей** (пять базовых Community,
`quality-loop`, `shared-index`, `secret-broker`), объявленных и не написанных нет.
'''
HEAD_NEW = HEAD_NEW.replace("**8 возможностей**", "**8 возможностей**")

ROW_SHARED_OLD = (
    "| `shared-index` | pro | `shared_index_status`, `shared_index_publish`, "
    "`shared_index_query` | `src/ragraf/shared_index.py` | `tests/test_shared_index.py` "
    "(69 свойств) |\n"
)
ROW_SHARED_NEW = (
    ROW_SHARED_OLD
    + "| `secret-broker` | pro | `broker_issue`, `broker_rotate` | `src/ragraf/broker.py` "
    "| `tests/test_broker.py` (44 свойства) |\n"
)

DECLARED_OLD = '''Объявлено и не написано (лицензия их не открывает — их нет в сборке):
`secret-broker`, `connectors`, `fleet`. Причина «чего именно не хватает» у каждой
названа в базовой линии (поле `planned`) и повторена в ответе операции `edition`
в разделе `missing`.
'''
DECLARED_NEW = '''Объявленных и не написанных возможностей нет: `secret-broker` написан, а
`connectors` и `fleet` сняты из предмета уровней и названы в разделе `roadmap`
базовой линии с причиной и датой решения. Лицензия не открывает ничего сверх
написанного: возможность без операций в сборке в `features` ответа не попадает.

**Почему брокер сделан, а две другие возможности сняты.** Брокер опирался на
готовый фундамент — хранилище с владельцем записи, сроком, правами и журналом с
цепочкой хэшей; не хватало службы (аренда, распорядитель, одноразовая выдача,
план смены), и это доказывается локально. Коннектору нужен контракт на каждый
внешний вид и живая внешняя система, а управлению парком — сам парк установок;
без них обе были бы заглушкой с видом работы.
'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if "secret-broker` | pro | `broker_issue`" in text:
        print("правка уже есть")
        return 0
    for old, new, label in ((MODULES_OLD, MODULES_NEW, "число закрытых модулей"),
                            (HEAD_OLD, HEAD_NEW, "число возможностей Pro"),
                            (ROW_SHARED_OLD, ROW_SHARED_NEW, "строка брокера"),
                            (DECLARED_OLD, DECLARED_NEW, "абзац об объявленных")):
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"ОШИБКА: {label}: фрагмент встречается {count} раз")
        text = text.replace(old, new, 1)
        print(f"правка: {label}")
    TARGET.write_text(text, encoding="utf-8", newline="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
