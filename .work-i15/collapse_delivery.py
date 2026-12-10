"""Одна закрытая поставка: издания и манифест.

Решение владельца 26.10.2026: переход Pro → Enterprise не требует установки —
активируется лицензия, функции расширяются. Поэтому:

  * поставка ОДНА — Enterprise; Pro остаётся УРОВНЕМ ЛИЦЕНЗИИ внутри неё;
  * манифест один: `manifest-enterprise.toml` наследует Community (цепочка 1) и
    объявляет закрытые модули (бывший `pro_only` Pro) плюс папку `enterprise/`;
  * `manifest-pro.toml` перестаёт быть поставкой и снимается по §8.23;
  * `editions/editions.toml` описывает два издания: Community и Enterprise.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
EDITIONS = ROOT / "editions/editions.toml"
ENTERPRISE_MANIFEST = ROOT / "tools/release/manifest-enterprise.toml"
CHECK_PRO = ROOT / "tools/release/check_pro_delivery.py"
REPORT = ROOT / "tools/release/editions_report.py"
TEST_EDITIONS = ROOT / "tests/test_editions.py"

PRO_EDITION_BLOCK = '''[edition.pro]
title = "Pro"
status = "shipped"
license = "proprietary"
channel = "private index ragraf-pro"
folder = "pro/"
manifest = "tools/release/manifest-pro.toml"
today = """
Поставляется с 25.10.2026 (ПРОМТ-И15). Пакет собирается манифестом
tools/release/manifest-pro.toml: он НАСЛЕДУЕТ манифест Community и добавляет
объявленную папку pro/ и объявленные закрытые модули (поле pro_only). Отличие
Pro от Community измеряется тремя вещами: закрытые материалы pro/, закрытые
модули в общем дереве (src/ragraf/shared_index.py — общий индекс команды) и
подписанный файл лицензии, который открывает написанные возможности платных
изданий (edition_baseline.json, статус shipped). Закрытый модуль объявлен
ОДИН раз и в обе стороны: он входит в поставку Pro и проверенно отсутствует в
Community-сборке; причина и границы — pro/PRO-DELIVERY.md, раздел «Чем Pro
отличается от Community».
Проверки: python tools/release/check_pro_delivery.py, 25-я проверка чекера.
"""

'''

ENTERPRISE_TODAY_OLD = '''Поставляется с 25.10.2026 (ПРОМТ-И16). Пакет собирается манифестом
tools/release/manifest-enterprise.toml: он наследует манифест Pro (цепочка из двух
звеньев, объявлена inherit_chain = 2) и добавляет только объявленную папку
enterprise/. Возможности sso, siem-export, offline-license, attestation написаны и
включаются лицензией; объявленные и ненаписанные (secret-broker, connectors,
fleet) принадлежат Pro и названы в missing с причиной. Общий индекс команды
(shared-index) написан в ПРОМТ-И15 и входит в Pro закрытым модулем
src/ragraf/shared_index.py.
Проверки: python tools/release/check_pro_delivery.py --manifest
tools/release/manifest-enterprise.toml; 25-я проверка чекера.'''

ENTERPRISE_TODAY_NEW = '''Поставляется с 25.10.2026; с 26.10.2026 — ЕДИНСТВЕННАЯ закрытая поставка
(решение владельца: переход с Pro на Enterprise не требует установки). Пакет
собирается манифестом tools/release/manifest-enterprise.toml: он наследует
манифест Community (одно звено, inherit_chain = 1), объявляет закрытые модули
(бывшее поле pro_only издания Pro) и папку enterprise/.
Уровней лицензии два, поставка одна: лицензия Pro открывает возможности уровня
pro (quality-loop, shared-index), лицензия Enterprise — их же плюс sso,
siem-export, offline-license, attestation. Объявленные и ненаписанные
(secret-broker, connectors, fleet) названы в missing с причиной, а не выданы за
доступные. Активация лицензии не требует ни одной новой установки: код всех
платных возможностей лежит в этом же пакете и закрыт подписанной лицензией.
Проверки: python tools/release/check_pro_delivery.py --manifest
tools/release/manifest-enterprise.toml; 25-я проверка чекера.'''

RETAINED_PRO_OLD = ('    { path = "pro", why = "закрытая часть Pro: в публикацию Community не входит '
                    'никогда, а входит в поставку Pro по tools/release/manifest-pro.toml" },\n')
RETAINED_PRO_NEW = ''

RETAINED_ENTERPRISE_OLD = ('    { path = "enterprise", why = "закрытая часть Enterprise: в публикацию '
                           'не входит никогда" },')
RETAINED_ENTERPRISE_NEW = ('    { path = "enterprise", why = "закрытая часть единственной коммерческой '
                           'поставки: в публикацию Community не входит никогда, а входит в пакет '
                           'по tools/release/manifest-enterprise.toml" },')

DELIVERY_OLD = ('delivery = "поставки: tools/release/manifest-pro.toml и tools/release/manifest-enterprise.toml '
                '(наследует Pro, inherit_chain = 2) + tools/release/check_pro_delivery.py --manifest <манифест>; '
                'состав и права — pro/PRO-DELIVERY.md, pro/inventory.toml, enterprise/ENTERPRISE-DELIVERY.md, '
                'enterprise/inventory.toml"')
DELIVERY_NEW = ('delivery = "поставка одна: tools/release/manifest-enterprise.toml (наследует Community, '
                'inherit_chain = 1) + tools/release/check_pro_delivery.py --manifest <манифест>; '
                'закрытые модули — поле pro_only того же манифеста (уровни лицензии pro и enterprise); '
                'состав и права — enterprise/ENTERPRISE-DELIVERY.md, enterprise/PRO-TIER.md, '
                'enterprise/inventory.toml"')

MANIFEST_HEAD_OLD_START = "# RAGRAF Enterprise — манифест поставки закрытого издания."
MANIFEST_INCLUDE_ANCHOR = '[[include]]\nfrom = "enterprise"\nto = "enterprise"\nkind = "tree"'

NEW_MANIFEST_HEAD = '''# RAGRAF Enterprise — манифест ЕДИНСТВЕННОЙ закрытой поставки.
#
# Решение владельца 26.10.2026: пользователь Enterprise при переходе с Pro не
# устанавливает ничего — активирует лицензию, и функции расширяются. Значит
# коммерческая поставка одна, а Pro — УРОВЕНЬ ЛИЦЕНЗИИ внутри неё, а не другой
# пакет.
#
# Что из этого следует для манифеста:
#
#   * цепочка наследования короткая: Community → Enterprise (inherit_chain = 1).
#     Прежняя цепочка из двух звеньев существовала ровно потому, что Pro был
#     отдельной поставкой; теперь звено одно, и это видно по файлу, а не по памяти;
#   * закрытые модули объявляются ЗДЕСЬ и в том же поле `pro_only`: оно означает
#     «файл лежит в общем дереве, но в Community-сборку не входит», а не «принадлежит
#     изданию Pro». Имя поля оставлено: переименование сломало бы проверку в обе
#     стороны (`check_pro_delivery.py`), не добавив ни одного свойства;
#   * в пакете едет одна закрытая папка `enterprise/`: документ поставки, документ
#     уровня Pro, единый инвентарь прав;
#   * сборка ОДНА: что из платных возможностей работает, решает подписанный файл
#     лицензии (гейт `src/ragraf/edition.py`), а не другой бинарник.
#
# Почему наследование, а не копия правил. Копия шестидесяти включений и тридцати
# исключений расходится на первой правке, и расхождение не видно глазами: сборка
# просто перестала бы совпадать с Community по составу.

[release]
product = "RAGRAF Enterprise"
# Основание — манифест Community: всё остальное объявлено здесь.
inherits = "tools/release/manifest.toml"
# Длина цепочки в звеньях: Enterprise наследует Community (1). Объявлена явно:
# без объявления загрузчик отказывает, и это правильно — «где кончаются правила»
# должно читаться из файла.
inherit_chain = 1

# Закрытые модули поставки (бывший список Pro + модули Enterprise). Каждое
# объявление проверяется в обе стороны: файл обязан быть в этой поставке и обязан
# отсутствовать в Community-сборке.
pro_only = [
    "src/ragraf/shared_index.py",
    "tests/test_shared_index.py",
    "src/ragraf/sso.py",
    "src/ragraf/siem.py",
    "src/ragraf/attest.py",
    "src/ragraf/license_offline.py",
    "tests/test_external_access.py",
    "tests/test_offline_attest.py",
    "src/ragraf/quality_loop.py",
    "tests/test_quality_loop.py",
]'''

NEW_INCLUDE = '''# Закрытые материалы поставки: документ, инвентарь прав, уровень Pro.
# В публикацию Community папка не входит никогда (`editions/editions.toml`,
# `[retained]`).

[[include]]
from = "enterprise"
to = "enterprise"
kind = "tree"'''


def edit(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ {path.name}: фрагмент встречается {count} раз: {old[:70]!r}")
            raise SystemExit(1)
        text = text.replace(old, new)
    path.write_bytes(text.encode("utf-8"))


def main() -> int:
    edit(EDITIONS, [
        (PRO_EDITION_BLOCK, ""),
        (ENTERPRISE_TODAY_OLD, ENTERPRISE_TODAY_NEW),
        (RETAINED_PRO_OLD, RETAINED_PRO_NEW),
        (RETAINED_ENTERPRISE_OLD, RETAINED_ENTERPRISE_NEW),
        (DELIVERY_OLD, DELIVERY_NEW),
    ])
    print("  editions/editions.toml: изданий два (community, enterprise), Pro — уровень лицензии")

    text = ENTERPRISE_MANIFEST.read_text(encoding="utf-8")
    head_end = text.index(MANIFEST_INCLUDE_ANCHOR)
    # Всё от начала до блока include заменяется целиком: прежняя шапка описывала
    # цепочку из двух звеньев, которой больше нет.
    text = NEW_MANIFEST_HEAD + "\n\n" + NEW_INCLUDE + text[head_end + len(MANIFEST_INCLUDE_ANCHOR):]
    ENTERPRISE_MANIFEST.write_bytes(text.encode("utf-8"))
    print("  tools/release/manifest-enterprise.toml: наследование Community (1), закрытые модули, папка enterprise")

    edit(CHECK_PRO, [
        ('MANIFEST = REPO / "tools/release/manifest-pro.toml"',
         'MANIFEST = REPO / "tools/release/manifest-enterprise.toml"'),
    ])
    print("  tools/release/check_pro_delivery.py: манифест по умолчанию — enterprise")

    edit(REPORT, [
        ('#: Файл, лежащий в папке объявленного издания, публикуется, и\n'
         '#: называть его удержанным значило бы врать о его судьбе: удержание — это\n'
         '#: «ни в одну поставку не входит», а он входит.\n'
         'MANIFEST_PRO = REPO / "tools/release/manifest-pro.toml"\n\n', ''),
    ])
    print("  tools/release/editions_report.py: константа снятого манифеста убрана")

    edit(TEST_EDITIONS, [
        ('delivery_text = (REPO / "pro/PRO-DELIVERY.md").read_text(encoding="utf-8")',
         'delivery_text = (REPO / "enterprise/PRO-TIER.md").read_text(encoding="utf-8")'),
    ])
    print("  tests/test_editions.py: путь документа уровня Pro обновлён")
    return 0


if __name__ == "__main__":
    sys.exit(main())
