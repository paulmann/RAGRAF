# -*- coding: utf-8 -*-
"""Страница изданий сайта: брокер написан, две возможности сняты (этап И18).

Правки в src/Sections/Editions.php:
  * факты: 54 операции, 61 инструмент, 12 из 12 возможностей написано;
  * карточка Pro: вместо «три объявлены и кода не имеют» — брокер секретов;
  * матрица: брокер становится `yes` на Pro и Enterprise, строки коннекторов и
    парка снимаются (они больше не возможности, а план развития);
  * статус `dev` и его легенда удаляются: ячеек такого вида не осталось, а
    легенда без ячеек — обещание, которого никто не проверяет.

Локали правятся отдельно (patch_site_locales.py): пять ключей строк, статуса и
легенды удаляются из всех четырёх каталогов.
"""
from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site") / "src" / "Sections" / "Editions.php"

PATCHES: list[tuple[str, str, str]] = [
    (
        " *   - `dev` means \"declared in the baseline, no code in the build\" — three rows\n"
        " *     are in that state today (secret broker, connectors, fleet) and the note\n"
        " *     under the table says so in words;\n",
        " *   - there is no `dev` state any more: after the 26.10.2026 decision every\n"
        " *     capability in the baseline either ships (and is sold) or is named in the\n"
        " *     roadmap and is NOT on this page. A row that says \"declared, no code\"\n"
        " *     would be a promise the page cannot check;\n",
        "шапка: состояние dev",
    ),
    (
        " * and the product baseline (src/ragraf/edition_baseline.json): 52 facade\n"
        " * operations, 59 MCP tools, 11 of 14 capabilities shipped, BSL change date of\n"
        " * four years. The live site is checked against the code, so a stale number here\n"
        " * is a defect, not a slogan.\n",
        " * and the product baseline (src/ragraf/edition_baseline.json): 54 facade\n"
        " * operations, 61 MCP tools, 12 of 12 capabilities shipped, BSL change date of\n"
        " * four years. The live site is checked against the code, so a stale number here\n"
        " * is a defect, not a slogan.\n",
        "шапка: числа поверхности",
    ),
    (
        "        'value' => '52',\n",
        "        'value' => '54',\n",
        "факт: операции",
    ),
    (
        "        'value' => '59',\n",
        "        'value' => '61',\n",
        "факт: инструменты",
    ),
    (
        "        'value' => '11 / 14',\n"
        "        'label' => Ui::t('page.editions.fact.caps', 'возможностей написано'),\n"
        "        'note' => Ui::t('page.editions.fact.caps.note', 'Объявлено 14; три ждут кода и названы в таблице'),\n",
        "        'value' => '12 / 12',\n"
        "        'label' => Ui::t('page.editions.fact.caps', 'возможностей написано'),\n"
        "        'note' => Ui::t('page.editions.fact.caps.note', 'Объявлено 12; все написаны и открываются лицензией своего уровня'),\n",
        "факт: возможности",
    ),
    (
        "            Ui::t('page.editions.card.pro.b3', 'Три возможности объявлены заранее и кода не имеют: брокер секретов, коннекторы, управление парком'),\n",
        "            Ui::t('page.editions.card.pro.b3', 'Брокер секретов: аренда со сроком, распорядитель, одноразовая выдача и смена значения по плану'),\n",
        "карточка Pro: третий пункт",
    ),
    (
        " * входит; dev — объявлено, кода нет.\n",
        " * входит. Статуса «объявлено, кода нет» больше нет: снятое в матрицу не\n"
        " * попадает, а написанное помечается `yes`.\n",
        "комментарий матрицы",
    ),
    (
        "            [Ui::t('page.editions.row.secret_broker', 'Брокер секретов — выдача доступа по запросу и плановая смена'), 'no', 'dev', 'dev'],\n"
        "            [Ui::t('page.editions.row.connectors', 'Коннекторы — запуск обращений к внешним системам по контракту'), 'no', 'dev', 'dev'],\n"
        "            [Ui::t('page.editions.row.fleet', 'Парк установок — состояние и применение настроек на многих машинах'), 'no', 'dev', 'dev'],\n",
        "            [Ui::t('page.editions.row.secret_broker', 'Брокер секретов — аренда со сроком, распорядитель, одноразовая выдача, смена значения по плану'), 'no', 'yes', 'yes'],\n",
        "матрица: строка брокера",
    ),
    (
        "        'dev' => [\n"
        "            Ui::t('page.editions.status.dev', 'объявлено, кода нет'),\n"
        "            'border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400',\n"
        "        ],\n",
        "",
        "статус dev",
    ),
    (
        "            <li class=\"flex items-center gap-2\"><?= $badge('dev') ?><?= Html::e(Ui::t('page.editions.legend.dev', 'объявлено заранее: в сборке этого издания такого кода нет')) ?></li>\n",
        "",
        "строка легенды dev",
    ),
]


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if "Брокер секретов — аренда" in text:
        print("правка уже есть")
        return 0
    for old, new, label in PATCHES:
        count = text.count(old)
        if count != 1:
            print(f"ОШИБКА: {label}: фрагмент встречается {count} раз")
            return 2
        text = text.replace(old, new, 1)
        print(f"правка: {label}")
    TARGET.write_text(text, encoding="utf-8", newline="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
