# -*- coding: utf-8 -*-
"""Локали сайта: убрать строки снятых возможностей, обновить тексты брокера.

Четыре каталога (ru/en/de/zh), по пять правок в каждом: удаляются ключи строк
коннекторов и парка, статуса `dev` и его легенды (ячеек такого вида на странице
больше нет), а тексты брокера и третьего пункта карточки Pro заменяются на
описание того, что действительно поставлено.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site") / "languages"

# ключ → (старый текст по локалям не нужен: строку удаляем целиком)
REMOVE_PREFIXES = (
    "'ui.page.editions.row.connectors'",
    "'ui.page.editions.row.fleet'",
    "'ui.page.editions.status.dev'",
    "'ui.page.editions.legend.dev'",
)

TEXTS = {
    "ru_RU": {
        "row": "'ui.page.editions.row.secret_broker' => 'Брокер секретов — аренда со сроком, "
               "распорядитель, одноразовая выдача, смена значения по плану',",
        "b3": "'ui.page.editions.card.pro.b3' => 'Брокер секретов: аренда со сроком, "
              "распорядитель, одноразовая выдача и смена значения по плану',",
    },
    "en_US": {
        "row": "'ui.page.editions.row.secret_broker' => 'Secret broker — time-boxed leases, an "
               "issuer, one-time hand-out and scheduled rotation',",
        "b3": "'ui.page.editions.card.pro.b3' => 'Secret broker: time-boxed leases, an issuer, "
              "one-time hand-out and scheduled rotation',",
    },
    "de_DE": {
        "row": "'ui.page.editions.row.secret_broker' => 'Secret-Broker — befristete Ausleihe, "
               "Ausgeber, einmalige Ausgabe und geplante Rotation',",
        "b3": "'ui.page.editions.card.pro.b3' => 'Secret-Broker: befristete Ausleihe, Ausgeber, "
              "einmalige Ausgabe und geplante Rotation',",
    },
    "zh_CN": {
        "row": "'ui.page.editions.row.secret_broker' => '密钥代理 —— 限时租借、发放人、"
               "一次性发放与计划轮换',",
        "b3": "'ui.page.editions.card.pro.b3' => '密钥代理：限时租借、发放人、"
              "一次性发放与计划轮换',",
    },
}


def main() -> int:
    for locale, texts in TEXTS.items():
        path = ROOT / f"site-{locale}.php"
        lines = path.read_text(encoding="utf-8", newline="").split("\n")
        kept: list[str] = []
        removed = 0
        replaced = 0
        for line in lines:
            stripped = line.strip()
            if any(stripped.startswith(prefix) for prefix in REMOVE_PREFIXES):
                removed += 1
                continue
            if stripped.startswith("'ui.page.editions.row.secret_broker'"):
                indent = line[: len(line) - len(line.lstrip())]
                kept.append(indent + texts["row"])
                replaced += 1
                continue
            if stripped.startswith("'ui.page.editions.card.pro.b3'"):
                indent = line[: len(line) - len(line.lstrip())]
                kept.append(indent + texts["b3"])
                replaced += 1
                continue
            kept.append(line)
        if removed != 4 or replaced != 2:
            print(f"ОШИБКА: {path.name}: удалено {removed} (ожидалось 4), заменено {replaced} (2)")
            return 2
        path.write_text("\n".join(kept), encoding="utf-8", newline="")
        print(f"правка: {path.name} (удалено 4, заменено 2)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
