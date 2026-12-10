# -*- coding: utf-8 -*-
"""README: операции брокера в перечне, число инструментов, дубль предложения.

Три правки:
  1. в таблицу операций добавлена строка брокера (издание pro) — иначе новая
     операция есть в коде и отсутствует в описании возможностей;
  2. «59 инструментов MCP» → 61 (замер: tools/measure_surface.py);
  3. строка 76 несла ДВА одинаковых предложения про операции общего индекса —
     дубль убран, вместо него назван брокер.
"""
from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(r"C:\AutoClaw\RAGRAF") / "README.md"

ROW_ANCHOR = (
    "| `shared_index_status` / `shared_index_publish` / `shared_index_query` | общий индекс "
    "команды (издание pro): опубликовать корпус для чтения по сети, допустить клиента и "
    "задать вопрос опубликованному индексу |\n"
)
ROW_ADD = (
    ROW_ANCHOR
    + "| `broker_issue` / `broker_rotate` | брокер секретов (издание pro): выдать секрет по "
    "запросу — аренда со сроком, распорядителем и причиной, — и сменить значение по плану "
    "(аренды записи при этом отзываются) |\n"
)

TOOLS_OLD = "Те же операции доступны как **59 инструментов MCP**"
TOOLS_NEW = "Те же операции доступны как **61 инструмент MCP**"

DUP_OLD = (
    "Три операции общего индекса (тоже pro) в набор MCP не входят: они управляют "
    "публикацией и сетевым каналом, а не чтением индекса, и работают процессом "
    "`python -m ragraf.shared_index` (см. `docs/03_implementation/SHARED-INDEX.md`). "
    "Три операции общего индекса (тоже pro) в набор MCP не входят: они управляют "
    "публикацией и сетевым каналом, а не чтением индекса, и работают процессом "
    "`python -m ragraf.shared_index` (см. `docs/03_implementation/SHARED-INDEX.md`)."
)
DUP_NEW = (
    "Три операции общего индекса (тоже pro) в набор MCP не входят: они управляют "
    "публикацией и сетевым каналом, а не чтением индекса, и работают процессом "
    "`python -m ragraf.shared_index` (см. `docs/03_implementation/SHARED-INDEX.md`). "
    "Брокер секретов (pro) представлен двумя инструментами — `ragraf_broker_issue` "
    "(аренда: срок, распорядитель, причина, одноразовое погашение) и "
    "`ragraf_broker_rotate` (состояние плана, планирование, смена значения с отзывом "
    "аренд); состояние аренд лежит в `catalog/broker.json`, схема хранилища не меняется."
)


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if "broker_issue` / `broker_rotate" in text:
        print("правка уже есть")
        return 0
    for old, new, label in ((ROW_ANCHOR, ROW_ADD, "строка брокера в таблице"),
                            (TOOLS_OLD, TOOLS_NEW, "число инструментов"),
                            (DUP_OLD, DUP_NEW, "дубль предложения")):
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"ОШИБКА: {label}: фрагмент встречается {count} раз")
        text = text.replace(old, new, 1)
        print(f"правка: {label}")
    TARGET.write_text(text, encoding="utf-8", newline="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
