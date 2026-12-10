# -*- coding: utf-8 -*-
"""EULA, карта изданий и документы поставки: статусы после этапа И18.

Правки по смыслу, а не по словам: объявленных возможностей не осталось,
`secret-broker` стал написанным, `connectors` и `fleet` сняты в roadmap.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")


def patch(path: pathlib.Path, pairs: list[tuple[str, str, str]]) -> int:
    text = path.read_text(encoding="utf-8", newline="")
    for old, new, label in pairs:
        count = text.count(old)
        if count != 1:
            print(f"ОШИБКА: {path.name}: {label}: фрагмент встречается {count} раз")
            return 2
        text = text.replace(old, new, 1)
        print(f"правка: {path.name}: {label}")
    path.write_text(text, encoding="utf-8", newline="")
    return 0


# --- 1. EULA ---------------------------------------------------------------
EULA = ROOT / "community" / "EULA.md"

EULA_TABLE_OLD = (
    "| Pro | уровень Community плюс `quality-loop` (контур качества: `quality_suite`, "
    "`quality_diff`, `quality_prune`) и `shared-index` (общий индекс: `shared_index_status`, "
    "`shared_index_publish`, `shared_index_query`) |\n"
)
EULA_TABLE_NEW = (
    "| Pro | уровень Community плюс `quality-loop` (контур качества: `quality_suite`, "
    "`quality_diff`, `quality_prune`), `shared-index` (общий индекс: `shared_index_status`, "
    "`shared_index_publish`, `shared_index_query`) и `secret-broker` (брокер секретов: "
    "`broker_issue`, `broker_rotate`) |\n"
)

EULA_DECLARED_OLD = (
    "Объявленные и не написанные возможности — `secret-broker`, `connectors`, `fleet` —\n"
    "относятся к уровню Pro, но предметом этого соглашения не являются, пока их код не\n"
    "войдёт в поставку. Оплата уровня Pro не даёт права требовать их ранее: они названы\n"
    "заранее, чтобы состав уровня был известен, а не чтобы считаться поставленными.\n"
)
EULA_DECLARED_NEW = (
    "Возможности `connectors` (коннекторы к внешним системам) и `fleet` (управление\n"
    "парком установок) в предмет этого соглашения не входят ни на одном уровне и\n"
    "названы в плане развития (раздел `roadmap` базовой линии изданий) с причиной.\n"
    "Оплата любого уровня не даёт права требовать их: без кода и без проверенного\n"
    "поведения они не являются предметом поставки.\n"
)

EULA_HISTORY_OLD = (
    "- Редакция 2026-10-26: поставка одна, Pro и Enterprise — уровни лицензии внутри\n"
    "  неё; добавлены разделы о уровнях и о переходе между ними. Прежняя редакция\n"
    "  описывала Pro и Enterprise как две сборки — это расходилось с поставкой.\n"
)
EULA_HISTORY_NEW = (
    "- Редакция 2026-10-26: поставка одна, Pro и Enterprise — уровни лицензии внутри\n"
    "  неё; добавлены разделы о уровнях и о переходе между ними. Прежняя редакция\n"
    "  описывала Pro и Enterprise как две сборки — это расходилось с поставкой.\n"
    "- Редакция 2026-10-26 (та же дата, состав): `secret-broker` переведён в предмет\n"
    "  уровня Pro — его код входит в поставку и проверен; `connectors` и `fleet` сняты\n"
    "  из предмета всех уровней и перенесены в план развития. Прежняя редакция называла\n"
    "  три возможности запланированными: две из них теперь вне предмета, одна написана.\n"
)

# --- 2. editions/editions.toml ---------------------------------------------
EDITIONS = ROOT / "editions" / "editions.toml"

TOM_OLD = (
    "Уровней лицензии два, поставка одна: лицензия Pro открывает возможности уровня\n"
    "pro (quality-loop, shared-index), лицензия Enterprise — их же плюс sso,\n"
    "siem-export, offline-license, attestation. Объявленные и ненаписанные\n"
    "(secret-broker, connectors, fleet) названы в missing с причиной, а не выданы за\n"
    "доступные. Активация лицензии не требует ни одной новой установки: код всех\n"
    "платных возможностей лежит в этом же пакете и закрыт подписанной лицензией.\n"
)
TOM_NEW = (
    "Уровней лицензии два, поставка одна: лицензия Pro открывает возможности уровня\n"
    "pro (quality-loop, shared-index, secret-broker), лицензия Enterprise — их же плюс\n"
    "sso, siem-export, offline-license, attestation. Объявленных и ненаписанных\n"
    "возможностей нет (решение 26.10.2026): secret-broker написан, connectors и fleet\n"
    "сняты и названы в разделе roadmap файла src/ragraf/edition_baseline.json с\n"
    "причиной и датой. Активация лицензии не требует ни одной новой установки: код всех\n"
    "платных возможностей лежит в этом же пакете и закрыт подписанной лицензией.\n"
)

# --- 3. enterprise/ENTERPRISE-DELIVERY.md ----------------------------------
DELIVERY = ROOT / "enterprise" / "ENTERPRISE-DELIVERY.md"

DEL_OLD = (
    "Объявлено и не написано (`shared-index`, `secret-broker`, `connectors`, `fleet`\n"
    "— все уровня Pro): лицензия их не открывает, потому что их нет в сборке. Причина\n"
    "у каждой названа в базовой линии (поле `planned`) и повторена в ответе операции\n"
    "`edition` в разделе `missing`.\n"
)
DEL_NEW = (
    "Объявленных и не написанных возможностей нет (этап И18, 26.10.2026): `shared-index`\n"
    "и `secret-broker` написаны, а `connectors` и `fleet` сняты из предмета уровней и\n"
    "названы в разделе `roadmap` базовой линии с причиной и датой решения. Лицензия\n"
    "открывает только то, чей код есть в сборке: возможность без операций в `features`\n"
    "ответа не попадает.\n"
)

# --- 4. docs/03_implementation/EDITIONS.md ---------------------------------
ED = ROOT / "docs" / "03_implementation" / "EDITIONS.md"

ED_LIST_OLD = (
    "**Возможность** (feature) — не операция, а группа операций, отвечающая на один\n"
    "вопрос: `search`, `graph`, `schema`, `db-live`, `audit` (базовые); `shared-index` (написан, ПРОМТ-И15),\n"
    "`secret-broker`, `connectors`, `fleet`, `quality-loop` (Pro); `sso`,\n"
    "`siem-export`, `offline-license`, `attestation` (Enterprise).\n"
)
ED_LIST_NEW = (
    "**Возможность** (feature) — не операция, а группа операций, отвечающая на один\n"
    "вопрос: `search`, `graph`, `schema`, `db-live`, `audit` (базовые); `shared-index` (написан, ПРОМТ-И15),\n"
    "`secret-broker` (написан, этап И18), `quality-loop` (Pro); `sso`,\n"
    "`siem-export`, `offline-license`, `attestation` (Enterprise). Снятые в roadmap —\n"
    "`connectors` и `fleet`: они не возможности, а записи плана развития.\n"
)

ED_STATUS_OLD = (
    "**Платные возможности: шесть написаны, три нет — и это измерено, а не\n"
    "обещано** (26.10.2026). Написаны и включаются лицензией: уровень Pro —\n"
    "`quality-loop`, `shared-index` (общий индекс команды,\n"
    "`src/ragraf/shared_index.py`); уровень Enterprise — `sso`, `siem-export`,\n"
    "`offline-license`, `attestation`. Статус `shipped` в `edition_baseline.json`,\n"
    "файлы перечислены в `enterprise/inventory.toml`, поведение проверяют 27–29-я\n"
    "проверки чекера. Не написаны: `secret-broker`, `connectors`, `fleet` — статус\n"
    "`declared`, причина у каждой в поле `planned`.\n"
)
ED_STATUS_NEW = (
    "**Платные возможности: семь написаны, объявленных и не написанных нет** (этап\n"
    "И18, 26.10.2026). Написаны и включаются лицензией: уровень Pro — `quality-loop`,\n"
    "`shared-index` (общий индекс команды, `src/ragraf/shared_index.py`) и\n"
    "`secret-broker` (брокер секретов, `src/ragraf/broker.py`); уровень Enterprise —\n"
    "`sso`, `siem-export`, `offline-license`, `attestation`. Статус `shipped` в\n"
    "`edition_baseline.json`, файлы перечислены в `enterprise/inventory.toml`,\n"
    "поведение проверяют 27–29-я проверки чекера. Сняты в `roadmap` с причиной и\n"
    "датой: `connectors`, `fleet` — у них нет ни контракта запуска, ни парка\n"
    "установок, на которых поведение можно доказать.\n"
)


def main() -> int:
    eula = EULA.read_text(encoding="utf-8")
    if "перенесены в план развития" in eula:
        print("EULA уже правлен")
        return 0
    for path, pairs in (
        (EULA, [(EULA_TABLE_OLD, EULA_TABLE_NEW, "строка Pro в таблице уровней"),
                (EULA_DECLARED_OLD, EULA_DECLARED_NEW, "абзац об объявленных"),
                (EULA_HISTORY_OLD, EULA_HISTORY_NEW, "история редакций")]),
        (EDITIONS, [(TOM_OLD, TOM_NEW, "описание поставки")]),
        (DELIVERY, [(DEL_OLD, DEL_NEW, "объявленное и не написанное")]),
        (ED, [(ED_LIST_OLD, ED_LIST_NEW, "перечень возможностей"),
              (ED_STATUS_OLD, ED_STATUS_NEW, "статусы платных возможностей")]),
    ):
        code = patch(path, pairs)
        if code:
            return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
