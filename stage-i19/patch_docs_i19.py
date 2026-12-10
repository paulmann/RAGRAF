# -*- coding: utf-8 -*-
"""Этап И19: правка формулировки CHANGELOG и раздел выпуска 0.4.0 в RELEASE-PIPELINE.

Обе правки привязаны к единственному анкору; при несовпадении файл не пишется.
Корень — переменная RAGRAF_ROOT (правило §0.0: та же операция в песочнице).
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

REPO = Path(os.environ.get("RAGRAF_ROOT", r"C:\AutoClaw\RAGRAF"))

CHANGELOG_OLD = """- В Community-сборке брокера нет: `broker.py` исключён манифестом, а `broker_issue`
  и `broker_rotate` отвечают отказом `FeatureUnavailable` с названной причиной.
  Граница держится отсутствием файла, а не проверкой права."""

CHANGELOG_NEW = """- В Community-сборке брокера нет: `broker.py` исключён манифестом, импорт
  `ragraf.broker` невозможен, а `broker_issue` и `broker_rotate` отвечают отказом
  с названной причиной. Отказ приходит двумя путями, и путать их нельзя:
  `EditionRefusal` — когда действует лицензия `community` (право проверяется
  раньше наличия файла); `FeatureUnavailable` с названием отсутствующего модуля —
  когда уровень лицензии открыт, а кода в сборке нет. Граница держится
  отсутствием файла, а не проверкой права."""

PIPELINE_ANCHOR = "* PyPI-публикация, сайт `ragraf.ru`, вики — вне конвейера.\n"

PIPELINE_SECTION = """
## 9. Выпуск 0.4.0 (этап И19, 26.10.2026)

Предмет выпуска: `secret-broker` стал **написанной** возможностью уровня Pro
(`src/ragraf/broker.py`, операции `broker_issue` и `broker_rotate`), а `connectors`
и `fleet` сняты из предмета уровней лицензии и названы в разделе `roadmap`
(`src/ragraf/edition_baseline.json`). Версия 0.4.0 — minor, потому что добавлена
возможность, а не исправление.

Порядок тот же, что в разделе 2, и он необратим: сборка → проверка → публикация →
пересчёт таблицы источников на НОВОЙ голове. Обратный порядок оставил бы таблицу
описанием прошлого.

| шаг | чем | замер 26.10.2026 |
|---|---|---|
| сборка | `build_release.py --out <вне дерева>` | 681 файл, около 8,9 МБ, `checksums.sha256` на 680 строк |
| пригодность | `verify_release.py --tree <сборка>` | 9 правил, осмотрено 5 574 объекта, код 0 |
| гейт | `gate_release.py` | 5 порч из 5 поймано, 2 приманки из 2 отработано |
| граница изданий | проба собранного дерева | `broker.py` и `tests/test_broker.py` отсутствуют, импорт `ragraf.broker` падает, обе операции отвечают отказом (см. ниже) |
| публикация | быстрая отправка в `main`, без `--force` | голова названа в `RELEASE-SOURCES.md`, тег `v0.4.0` — на ней же |
| таблица источников | `sources_table.py --mode post` | 23 строки, все «да» |

Две вещи названы прямо, потому что их легко выдать за сделанное:

* отказ Community на операции брокера приходит как **`EditionRefusal`**, а не
  `FeatureUnavailable`: право проверяется раньше наличия файла. `FeatureUnavailable`
  — второй рубеж, он срабатывает, когда уровень лицензии открыт, а модуля в сборке
  нет. Замерено вызовом на собранном дереве: 18 наблюдений, 0 провалов;
* число файлов от правки существующего файла не меняется, а размер — меняется,
  поэтому размер назван приблизительно, а `checksums.sha256` пересобирается
  каждой сборкой.
"""

EDITS = [
    ("community/CHANGELOG.md", CHANGELOG_OLD, CHANGELOG_NEW),
    ("docs/03_implementation/RELEASE-PIPELINE.md", PIPELINE_ANCHOR, PIPELINE_ANCHOR + PIPELINE_SECTION),
]


def main() -> int:
    dry = "--dry" in sys.argv
    ok = True
    for name, old, new in EDITS:
        path = REPO / name
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            print(f"  ОТКАЗ {name}: анкор встречается {count} раз")
            ok = False
            continue
        if dry:
            print(f"  [dry] {name}: правка найдена, было {len(text.encode('utf-8'))} б")
            continue
        before = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        path.write_bytes(text.replace(old, new).encode("utf-8"))
        after = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        print(f"  {name}: {before} → {after}")
    print("ИТОГ:", "ок" if ok else "есть отказы")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
