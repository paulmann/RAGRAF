# -*- coding: utf-8 -*-
"""Этап И19: версия 0.4.0 и раздел CHANGELOG (шаг 1 задания).

Правки точечные, каждая привязана к единственному анкору; при несовпадении
скрипт НЕ пишет файл и печатает причину. Режим --dry только печатает.

Запуск: python bump_040.py [--dry]   (корень — переменная RAGRAF_ROOT)
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

# Корень задаётся переменной, чтобы ТА ЖЕ операция могла быть прогнана
# в песочнице (правило §0.0): меняется только корень, анкоры и правки те же.
REPO = Path(os.environ.get("RAGRAF_ROOT", r"C:\AutoClaw\RAGRAF"))

CHANGELOG_SECTION = """## [0.4.0] — 2026-10-26

### Added — брокер секретов: выдача по запросу и плановая смена значения
- `secret-broker` стал **написанной** возможностью уровня Pro: `src/ragraf/broker.py`
  плюс две операции (`broker_issue` — аренда значения со сроком, распорядителем и
  причиной; `broker_rotate` — плановая смена значения). Свойств проверки — 44
  (`tests/test_broker.py`).
- Схема хранилища секретов **не менялась**: аренда и ротация работают поверх
  записей, которые уже ведутся, `SCHEMA_VERSION` прежний. Обновление — замена
  файлов, миграции нет.
- В Community-сборке брокера нет: `broker.py` исключён манифестом, а `broker_issue`
  и `broker_rotate` отвечают отказом `FeatureUnavailable` с названной причиной.
  Граница держится отсутствием файла, а не проверкой права.

### Changed — уровень Pro перечисляет три написанные возможности
- `quality-loop`, `shared-index`, `secret-broker` — все три написаны и проверены.
  Объявленных и не написанных возможностей в сборке не осталось ни одной.
- `enterprise/README.md` приведён к факту: брокер больше не «объявлен, не написан»,
  и уровень Pro назван тремя возможностями, а не двумя.

### Removed — `connectors` и `fleet` сняты из предмета уровней
- Решение 26.10.2026: обе позиции перенесены в раздел `roadmap` файла
  `src/ragraf/edition_baseline.json` — с причиной и датой. Они не продаются,
  не обещаются и в ответе уровня не появляются.
- Условия возврата названы прямо: коннектору нужен контракт запуска (адрес, права,
  повторы) и живая внешняя система, на которой поведение можно доказать; управлению
  парком — канал доставки настроек и парк зарегистрированных установок.
- Снятое не удалено: перечень операций, которые понадобятся при возврате
  (`connector_list`, `connector_run`, `fleet_status`, `fleet_apply`), остался в
  `roadmap`, а формулировки — в `community/ROADMAP.md` (R-VIS-6, R-VIS-7).

"""

EDITS: list[tuple[str, str, str]] = [
    ("src/ragraf/__init__.py", '__version__ = "0.3.1"', '__version__ = "0.4.0"'),
    ("community/CITATION.cff", 'version: "0.3.1"', 'version: "0.4.0"'),
    (
        "community/CHANGELOG.md",
        "## [0.3.1] — 2026-10-26\n",
        CHANGELOG_SECTION + "## [0.3.1] — 2026-10-26\n",
    ),
]

ROADMAP_ROW_ANCHOR = "| **R-VIS-5** |"
ROADMAP_ADDITION = """| **R-VIS-6** | **Connectors to external systems** — removed from the licence subject on **2026-10-26** (it was a promise, not code: no launch contract, no external system to prove behaviour on). Returns only together with a launch contract (endpoint, permissions, retries) **and** a live external system on which the behaviour is demonstrated. Reserved operations: `connector_list`, `connector_run` (`src/ragraf/edition_baseline.json` → `roadmap`) |
| **R-VIS-7** | **Fleet management** — removed from the licence subject on **2026-10-26** (there is no settings-delivery channel and no fleet of registered installs to manage). Returns only together with a signed settings-delivery channel **and** a fleet of registered installs. Reserved operations: `fleet_status`, `fleet_apply` (`src/ragraf/edition_baseline.json` → `roadmap`) |
"""

ENTERPRISE_EDITS: list[tuple[str, str]] = [
    (
        "Уровни Pro и Enterprise объявлены и поставляются; ниже — то, чего в них ещё нет.\n"
        "Список ведётся здесь, чтобы урезание не выглядело как «уже сделано»:",
        "Уровни Pro и Enterprise объявлены и поставляются; ниже — то, чего в них ещё нет,\n"
        "и то, что снято с обещаний. Список ведётся здесь, чтобы урезание не выглядело\n"
        "как «уже сделано», а снятое — как «скоро будет»:",
    ),
    (
        "Активация лицензии не устанавливает ничего: лицензия `pro` открывает две\n"
        "написанные возможности уровня Pro, лицензия `enterprise` — их же плюс четыре\n"
        "enterprise.",
        "Активация лицензии не устанавливает ничего: лицензия `pro` открывает три\n"
        "написанные возможности уровня Pro (`quality-loop`, `shared-index`, `secret-broker`),\n"
        "лицензия `enterprise` — их же плюс четыре enterprise.",
    ),
    (
        "enterprise. Смена уровня — это замена файла лицензии и перезапуск, а не установка.",
        "enterprise.\nСмена уровня — это замена файла лицензии и перезапуск, а не установка.",
    ),
    (
        "| Брокер секретов для команды: области, внешние хранилища ключей, ротация, срок, break-glass | объявлен, не написан (`secret-broker`) |",
        "| Брокер секретов: выдача доступа по запросу (срок, распорядитель, причина) и плановая смена значения | **написан и проверен** (`secret-broker`): `broker_issue`, `broker_rotate`, 44 свойства. Областей, внешних хранилищ ключей и break-glass в нём нет |",
    ),
    (
        "| Корпоративные коннекторы: SharePoint, Confluence, Jira, S3 с политиками | объявлены, не написаны (`connectors`) |",
        "| Корпоративные коннекторы: SharePoint, Confluence, Jira, S3 с политиками | **снято из предмета уровней (26.10.2026)**: названо в разделе `roadmap` базовой линии. Возврат — только с контрактом запуска и живой внешней системой |",
    ),
    (
        "| Управление парком индексов: приоритеты, политики, расписание на десятки корпусов | объявлено, не написано (`fleet`) |",
        "| Управление парком индексов: приоритеты, политики, расписание на десятки корпусов | **снято (26.10.2026)**: названо в разделе `roadmap`. Возврат — только с каналом управления установками и самим парком |",
    ),
]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def apply(path: Path, pairs: list[tuple[str, str]], dry: bool) -> bool:
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    crlf = "\r\n" in text
    for old, new in pairs:
        if text.count(old) != 1:
            print(f"  ОТКАЗ {path}: анкор встречается {text.count(old)} раз: {old[:60]!r}")
            return False
    for old, new in pairs:
        text = text.replace(old, new)
    if dry:
        print(f"  [dry] {path}: правок {len(pairs)}, было {len(raw)} б")
        return True
    path.write_bytes(text.encode("utf-8"))
    print(f"  {path}: {digest(raw)} → {digest(path.read_bytes())}, правок {len(pairs)}")
    return True


def main() -> int:
    dry = "--dry" in sys.argv
    ok = True
    for name, old, new in EDITS:
        ok &= apply(REPO / name, [(old, new)], dry)

    # ROADMAP: две строки после R-VIS-5 (анкор — сама строка целиком)
    roadmap = REPO / "community/ROADMAP.md"
    text = roadmap.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    index = next((i for i, line in enumerate(lines) if line.startswith(ROADMAP_ROW_ANCHOR)), None)
    if index is None:
        print(f"  ОТКАЗ {roadmap}: строки {ROADMAP_ROW_ANCHOR} нет")
        return 1
    if "R-VIS-6" in text:
        print(f"  {roadmap}: строки R-VIS-6 уже есть, пропуск")
    else:
        lines.insert(index + 1, ROADMAP_ADDITION)
        if dry:
            print(f"  [dry] {roadmap}: вставка двух строк после R-VIS-5")
        else:
            before = digest(roadmap.read_bytes())
            roadmap.write_bytes("".join(lines).encode("utf-8"))
            print(f"  {roadmap}: {before} → {digest(roadmap.read_bytes())}, вставлено 2 строки")

    ok &= apply(REPO / "enterprise/README.md", ENTERPRISE_EDITS, dry)
    print("ИТОГ:", "ок" if ok else "есть отказы")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
