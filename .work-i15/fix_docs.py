"""Документы под одну поставку: Enterprise. Pro — уровень лицензии.

Каждая замена проверяется на уникальность. Ничего не «пересказывается заново»:
правится то, что стало неправдой 26.10.2026 (отдельный пакет Pro, две закрытые
папки, две цепочки наследования, два инвентаря).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

EDITS: dict[str, list[tuple[str, str]]] = {}

EDITS["enterprise/ENTERPRISE-DELIVERY.md"] = [
    (
        "## 2. Чем Enterprise отличается от Pro (замер 25.10.2026)\n"
        "\n"
        "| что | Community | Pro | Enterprise |\n"
        "|---|---|---|---|\n"
        "| файлов в собранном дереве (включая `checksums.sha256`) | 680 | 683 | 686 |\n"
        "| манифест | `tools/release/manifest.toml` | `manifest-pro.toml` (наследует Community) | `manifest-enterprise.toml` (наследует Pro, `inherit_chain = 2`) |\n"
        "| собственных включений в манифесте | 39 | 1 (`pro/`) | 1 (`enterprise/`) |\n"
        "| правил в цепочке (включений / исключений) | 38 / 28 | 39 / 28 | 40 / 28 |\n"
        "| лицензия | BUSL-1.1 | проприетарная, по договору | проприетарная, по договору, с SLA |\n"
        "| возможностей открывает лицензия | 5 базовых | 5 базовых + 1 Pro (`quality-loop`) | 5 базовых + 1 Pro + 4 Enterprise |",
        "## 2. Чем закрытая поставка отличается от Community (замер 26.10.2026)\n"
        "\n"
        "| что | Community | Enterprise (единственная закрытая поставка) |\n"
        "|---|---|---|\n"
        "| файлов в собранном дереве (включая `checksums.sha256`) | печатает сборщик | 689 |\n"
        "| манифест | `tools/release/manifest.toml` | `manifest-enterprise.toml` (наследует Community, `inherit_chain = 1`) |\n"
        "| собственных включений в манифесте | 39 | 1 (`enterprise/`) |\n"
        "| правил в цепочке (включений / исключений) | 38 / 28 | 39 / 28 |\n"
        "| лицензия | BUSL-1.1 | проприетарная, по договору; SLA — на уровне Enterprise |\n"
        "| уровней лицензии | — | `pro` (2 написанные возможности), `enterprise` (все 6) |\n"
        "| возможностей открывает лицензия | 5 базовых | 5 базовых + 6 платных по уровню лицензии |",
    ),
    (
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-community\n"
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-pro --manifest tools\\release\\manifest-pro.toml\n"
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-ent --manifest tools\\release\\manifest-enterprise.toml",
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-community\n"
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-ent --manifest tools\\release\\manifest-enterprise.toml",
    ),
    (
        "Возможности Pro приходят в Enterprise **по наследованию прав**: лицензия\n"
        "Enterprise старше Pro, поэтому `quality-loop` тоже действует. Инвентари прав\n"
        "разделены по изданиям (`pro/inventory.toml`, `enterprise/inventory.toml`), и\n"
        "проверка собирает их по цепочке: возможность обязана быть названа РОВНО в одном\n"
        "инвентаре, а инвентарь не имеет права обещать право другого издания.",
        "Возможности уровня Pro приходят в Enterprise **по лестнице прав**: лицензия\n"
        "Enterprise старше, поэтому `quality-loop` и `shared-index` тоже действуют, и\n"
        "переход не требует установки — только активации нового файла лицензии. Инвентарь\n"
        "прав ОДИН (`enterprise/inventory.toml`): возможность названа ровно один раз, а\n"
        "поле `edition` в её строке — уровень лицензии, обязанный совпасть с\n"
        "`src/ragraf/edition_baseline.json`.",
    ),
    (
        "`pro/PRO-DELIVERY.md` §5 и закрыт 25.10.2026.",
        "`enterprise/PRO-TIER.md` §5 и закрыт 25.10.2026.",
    ),
    (
        "2. правки инвентаря Pro (четыре строки Enterprise возвращаются в\n"
        "   `pro/inventory.toml`);",
        "2. разделение единого инвентаря на два файла (`pro/inventory.toml` и\n"
        "   `enterprise/inventory.toml`; склеенный лежит в\n"
        "   `.ragraf/backup-i15/enterprise_inventory.toml`);",
    ),
]

EDITS["enterprise/PRO-TIER.md"] = [
    (
        "| файл живого дерева | основание «это Pro» | где проверяется |\n"
        "|---|---|---|\n"
        "| `pro/PRO-DELIVERY.md` | этот документ: состав и границы поставки | `tools/release/check_pro_delivery.py` |\n"
        "| `pro/inventory.toml` | машинный инвентарь прав: возможность → файлы → операции | там же, сверка с `src/ragraf/edition_baseline.json` |\n"
        "| `pro/README.md` | описание закрытой части и границ между изданиями | там же |",
        "| файл живого дерева | основание «это уровень Pro» | где проверяется |\n"
        "|---|---|---|\n"
        "| `enterprise/PRO-TIER.md` | этот документ: что открывает уровень Pro | `tools/release/check_pro_delivery.py` |\n"
        "| `enterprise/inventory.toml` | единый инвентарь прав: возможность → уровень → файлы → операции | там же, сверка с `src/ragraf/edition_baseline.json` |\n"
        "| `enterprise/README.md` | описание закрытой части и границ с Community | там же |",
    ),
    (
        "Больше в закрытой папке сегодня нет ни одного файла — и это сказано, а не\n"
        "скрыто: `editions/editions.toml` объявляет `pro/` удерживающим для Community, а",
        "Больше в закрытой папке сегодня нет ни одного файла — и это сказано, а не\n"
        "скрыто: `editions/editions.toml` объявляет `enterprise/` удерживающим для Community, а",
    ),
    (
        "места» было ноль. Классы «публикуется в Pro» и «публикуется в Enterprise»\n"
        "появились в ней потому, что файл из `pro/` и из `enterprise/` теперь публикуется —\n"
        "в другое издание; издание берётся из объявления, а не из списка в коде.",
        "места» было ноль. Класс «публикуется в Enterprise» появился в ней потому, что файл\n"
        "из `enterprise/` публикуется — в закрытую поставку; поставка берётся из объявления,\n"
        "а не из списка в коде.",
    ),
]

EDITS["docs/03_implementation/EDITIONS.md"] = [
    (
        "* `pro/`, `enterprise/` — закрытая часть, в публикацию не входит никогда;",
        "* `enterprise/` — закрытая часть единственной коммерческой поставки, в публикацию\n"
        "  Community не входит никогда;",
    ),
    (
        "**Платные возможности: пять написаны, четыре нет — и это измерено, а не\n"
        "обещано** (25.10.2026). Написаны и включаются лицензией: `quality-loop` (Pro),\n"
        "`sso`, `siem-export`, `offline-license`, `attestation` (Enterprise) — статус\n"
        "`shipped` в `edition_baseline.json`, файлы перечислены в `pro/inventory.toml`,\n"
        "поведение проверяют 27–29-я проверки чекера. Написан в ПРОМТ-И15 и входит в\n"
        "Pro закрытым модулем: `shared-index` (общий индекс команды,\n"
        "`src/ragraf/shared_index.py`). Не написаны:\n"
        "`secret-broker`, `connectors`, `fleet` — статус `declared`, причина у каждой в\n"
        "поле `planned`.",
        "**Платные возможности: шесть написаны, три нет — и это измерено, а не\n"
        "обещано** (26.10.2026). Написаны и включаются лицензией: уровень Pro —\n"
        "`quality-loop`, `shared-index` (общий индекс команды,\n"
        "`src/ragraf/shared_index.py`); уровень Enterprise — `sso`, `siem-export`,\n"
        "`offline-license`, `attestation`. Статус `shipped` в `edition_baseline.json`,\n"
        "файлы перечислены в `enterprise/inventory.toml`, поведение проверяют 27–29-я\n"
        "проверки чекера. Не написаны: `secret-broker`, `connectors`, `fleet` — статус\n"
        "`declared`, причина у каждой в поле `planned`.",
    ),
    (
        "**Поставка Pro** собирается манифестом `tools/release/manifest-pro.toml`\n"
        "(наследует манифест Community, добавляет папку `pro/`) и проверяется\n"
        "`tools/release/check_pro_delivery.py`: воспроизводимость двух прогонов, состав,\n"
        "привязка лицензии в СОБРАННОМ дереве. Состав, права и границы —\n"
        "`pro/PRO-DELIVERY.md`; машинный инвентарь прав — `pro/inventory.toml`, он\n"
        "сверяется с базовой линией свойством, а не доверием.",
        "**Закрытая поставка одна** — Enterprise: собирается манифестом\n"
        "`tools/release/manifest-enterprise.toml` (наследует манифест Community, добавляет\n"
        "папку `enterprise/` и закрытые модули) и проверяется\n"
        "`tools/release/check_pro_delivery.py`: воспроизводимость двух прогонов, состав,\n"
        "привязка лицензии в СОБРАННОМ дереве. Переход Pro → Enterprise не требует\n"
        "установки: активируется лицензия, функции расширяются. Состав и границы —\n"
        "`enterprise/ENTERPRISE-DELIVERY.md`, уровень Pro — `enterprise/PRO-TIER.md`;\n"
        "единый инвентарь прав — `enterprise/inventory.toml`, он сверяется с базовой\n"
        "линией свойством, а не доверием.",
    ),
]

EDITS["docs/03_implementation/RELEASE-PIPELINE.md"] = [
    (
        "| `tools/release/manifest-pro.toml` | манифест закрытого издания: наследует манифест Community и добавляет папку `pro/` | не описывает права лицензии: это `edition_baseline.json` |",
        "| `tools/release/manifest-enterprise.toml` | манифест единственной закрытой поставки: наследует манифест Community, объявляет закрытые модули и папку `enterprise/` | не описывает права лицензии: это `edition_baseline.json` |",
    ),
    (
        "| `tools/release/check_pro_delivery.py` | поставка Pro: воспроизводимость, состав, привязка лицензии в собранном дереве | не выполняет платные операции: проверяется разрешение, а не провайдер |",
        "| `tools/release/check_pro_delivery.py` | закрытая поставка: воспроизводимость, состав, привязка лицензии в собранном дереве | не выполняет платные операции: проверяется разрешение, а не провайдер |",
    ),
    (
        "| состав | `build_release.py --manifest tools/release/manifest-pro.toml` | Pro = Community + объявленная папка `pro/`; манифест наследует правила, а не повторяет их |\n"
        "| пригодность | `verify_release.py --tree <сборка> --manifest …manifest-pro.toml` | те же девять правил применены к Pro (`правил применено: 9`) |\n"
        "| гейт | `gate_release.py --manifest …manifest-pro.toml` | пять порч пойманы, две приманки отработаны |",
        "| состав | `build_release.py --manifest tools/release/manifest-enterprise.toml` | закрытая поставка = Community + объявленная папка `enterprise/` + закрытые модули; манифест наследует правила, а не повторяет их |\n"
        "| пригодность | `verify_release.py --tree <сборка> --manifest …manifest-enterprise.toml` | те же девять правил применены к закрытой поставке (`правил применено: 9`) |\n"
        "| гейт | `gate_release.py --manifest …manifest-enterprise.toml` | пять порч пойманы, две приманки отработаны |",
    ),
]

EDITS["docs/03_implementation/SHARED-INDEX.md"] = [
    (
        "Модуль `src/ragraf/shared_index.py` — **закрытая часть Pro**. В поставке Community\n"
        "его нет: граница издания — отсутствие кода, а не проверка права в рантайме.\n"
        "Объявление одно — `pro_only` в `tools/release/manifest-pro.toml`; оно и публикует\n"
        "файл в Pro, и требует его отсутствия в Community:",
        "Модуль `src/ragraf/shared_index.py` — **закрытая часть коммерческой поставки**\n"
        "(уровень лицензии Pro; в Enterprise работает по той же лицензии). В поставке\n"
        "Community его нет: граница поставки — отсутствие кода, а не проверка права в\n"
        "рантайме. Объявление одно — `pro_only` в `tools/release/manifest-enterprise.toml`;\n"
        "оно и публикует файл в закрытой поставке, и требует его отсутствия в Community:",
    ),
    (
        "python tools\\release\\build_release.py --manifest tools\\release\\manifest-pro.toml --out $env:TEMP\\pro",
        "python tools\\release\\build_release.py --manifest tools\\release\\manifest-enterprise.toml --out $env:TEMP\\ent",
    ),
    (
        "python tools\\release\\verify_release.py --tree $env:TEMP\\pro --manifest tools\\release\\manifest-pro.toml",
        "python tools\\release\\verify_release.py --tree $env:TEMP\\ent --manifest tools\\release\\manifest-enterprise.toml",
    ),
]

EDITS["docs/AGENTS-context.md"] = [
    (
        "**Манифест закрытого издания наследует манифест предыдущего, а не повторяет его.**\n"
        "`tools/release/manifest-pro.toml` объявляет `inherits` манифеста Community и\n"
        "добавляет только `pro/`; `tools/release/manifest-enterprise.toml` наследует Pro и\n"
        "добавляет только `enterprise/`. Копия правил разошлась бы на первой правке, и\n"
        "расхождение не видно глазами: пакет перестал бы совпадать с предыдущим изданием\n"
        "по составу.",
        "**Манифест закрытой поставки наследует манифест Community, а не повторяет его.**\n"
        "С 26.10.2026 поставка одна: `tools/release/manifest-enterprise.toml` объявляет\n"
        "`inherits` манифеста Community (`inherit_chain = 1`), закрытые модули в `pro_only`\n"
        "и папку `enterprise/`. Pro — уровень лицензии внутри этой поставки, а не второй\n"
        "пакет. Копия правил разошлась бы на первой правке, и расхождение не видно\n"
        "глазами: пакет перестал бы совпадать с Community по составу.",
    ),
    (
        "`pro/PRO-DELIVERY.md` §5 и закрыт 25.10.2026 (ПРОМТ-И16).",
        "`enterprise/PRO-TIER.md` §5 и закрыт 25.10.2026 (ПРОМТ-И16).",
    ),
    (
        "`check_edition_step`). Документы поставки — `pro/PRO-DELIVERY.md` и\n"
        "`enterprise/ENTERPRISE-DELIVERY.md`; машинные инвентари прав —\n"
        "`pro/inventory.toml` и `enterprise/inventory.toml` (сверяются с\n"
        "`src/ragraf/edition_baseline.json`). Числа 25.10.2026: Community 680 файлов\n"
        "сборки, Pro 683, Enterprise 686 (включая `checksums.sha256`).",
        "`check_edition_step`). Документы поставки — `enterprise/ENTERPRISE-DELIVERY.md`\n"
        "(пакет) и `enterprise/PRO-TIER.md` (уровень Pro); машинный инвентарь прав один —\n"
        "`enterprise/inventory.toml` (сверяется с `src/ragraf/edition_baseline.json`).\n"
        "Числа 26.10.2026: Community печатает сборщик, закрытая поставка 689 файлов\n"
        "(включая `checksums.sha256`).",
    ),
    (
        "**Поставка.** Файл модуля — закрытая часть Pro: манифест Community его исключает,\n"
        "`manifest-pro.toml` объявляет в `pro_only`, и `check_pro_delivery.py` проверяет\n"
        "объявление в обе стороны (в Pro есть, в Community нет).",
        "**Поставка.** Файл модуля — закрытая часть коммерческой поставки: манифест\n"
        "Community его исключает, `manifest-enterprise.toml` объявляет в `pro_only`, и\n"
        "`check_pro_delivery.py` проверяет объявление в обе стороны (в поставке есть,\n"
        "в Community нет).",
    ),
]

EDITS["AGENTS.md"] = [
    (
        "`pro/` и `enterprise/` и в публикацию не входят никогда.",
        "`enterprise/` и в публикацию не входят никогда.",
    ),
]

EDITS["editions/README.md"] = [
    (
        "## Три издания\n"
        "\n"
        "| издание | состояние на 25.10.2026 | канал | лицензия |\n"
        "|---|---|---|---|\n"
        "| Community | выпускается | github.com/paulmann/RAGRAF, PyPI `ragraf`, `install.ps1` | BUSL-1.1 |\n"
        "| Pro | **поставляется**: манифест `tools/release/manifest-pro.toml`, проверка `tools/release/check_pro_delivery.py` | приватный индекс `ragraf-pro` | проприетарная |\n"
        "| Enterprise | объявлено; материалы удержаны, пакет не собирается | образы и air-gap-набор | проприетарная + SLA |",
        "## Два издания и два уровня лицензии\n"
        "\n"
        "| издание | состояние на 26.10.2026 | канал | лицензия |\n"
        "|---|---|---|---|\n"
        "| Community | выпускается | github.com/paulmann/RAGRAF, PyPI `ragraf`, `install.ps1` | BUSL-1.1 |\n"
        "| Enterprise | **поставляется**: манифест `tools/release/manifest-enterprise.toml`, проверка `tools/release/check_pro_delivery.py` | образы и air-gap-набор | проприетарная; SLA на уровне Enterprise |\n"
        "\n"
        "Уровней лицензии два, поставка одна: лицензия `pro` открывает две написанные\n"
        "возможности уровня Pro, лицензия `enterprise` — их же плюс четыре. Переход между\n"
        "уровнями не требует установки: заменяется файл лицензии.",
    ),
    (
        "Замер 25.10.2026, после появления поставки Pro (46 346 файлов живого дерева):",
        "Замер 26.10.2026, одна закрытая поставка (46 865 файлов живого дерева):",
    ),
    (
        "| публикуется в Pro (закрытая папка `pro/`) | 3 |",
        "| публикуется в Enterprise (закрытая папка `enterprise/`) | 4 |",
    ),
    (
        "Класс «публикуется в Pro» появился потому, что у файла из `pro/` теперь есть\n"
        "место в поставке — другой, но объявленной. Раньше такие файлы числились\n"
        "удержанными, и это перестало быть правдой в тот день, когда у Pro появился\n"
        "манифест.",
        "Класс «публикуется в Enterprise» существует потому, что у файла из `enterprise/`\n"
        "есть место в закрытой поставке — другой, но объявленной. Раньше такие файлы\n"
        "числились удержанными, и это перестало быть правдой в тот день, когда у поставки\n"
        "появился манифест.",
    ),
    (
        "## Поставка Pro\n"
        "\n"
        "Издание Pro перестало быть обещанием 25.10.2026 (ПРОМТ-И15): у него есть свой\n"
        "манифест, свой проверяльщик и гейт.\n"
        "\n"
        "* манифест `tools/release/manifest-pro.toml` **наследует** манифест Community\n"
        "  (`[release] inherits`) и добавляет только папку `pro/`: копия правил разошлась\n"
        "  бы с первым на первой правке;\n"
        "* сборка — 681 файл против 678 у Community; добавка — три файла `pro/`;",
        "## Закрытая поставка (одна)\n"
        "\n"
        "Издание Enterprise перестало быть обещанием 25.10.2026; с 26.10.2026 это\n"
        "единственная закрытая поставка (ПРОМТ-И15/И16 плюс решение владельца о\n"
        "переходе без установки).\n"
        "\n"
        "* манифест `tools/release/manifest-enterprise.toml` **наследует** манифест\n"
        "  Community (`[release] inherits`, `inherit_chain = 1`), объявляет закрытые\n"
        "  модули и папку `enterprise/`: копия правил разошлась бы на первой правке;\n"
        "* сборка — 689 файлов; добавка — закрытые модули и папка `enterprise/`;",
    ),
    (
        "Что входит, что открывает лицензия и почему платный код едет в обоих пакетах —\n"
        "`pro/PRO-DELIVERY.md`.",
        "Что входит, что открывает лицензия уровня Pro — `enterprise/PRO-TIER.md`; состав\n"
        "поставки — `enterprise/ENTERPRISE-DELIVERY.md`.",
    ),
]


def main() -> int:
    for name, pairs in EDITS.items():
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        applied = 0
        for old, new in pairs:
            count = text.count(old)
            if count != 1:
                print(f"ОТКАЗ {name}: фрагмент встречается {count} раз: {old[:70]!r}")
                return 1
            text = text.replace(old, new)
            applied += 1
        path.write_bytes(text.encode("utf-8"))
        print(f"  {name}: {applied} правк(и)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
