"""pro/PRO-DELIVERY.md → enterprise/PRO-TIER.md: документ уровня лицензии.

Правки точечные и по смыслу: заголовок, раздел «короткий ответ», таблица отличий,
команды сборки, таблица удержанного, откат. Всё, что говорило «отдельный пакет
Pro», заменено на «уровень лицензии Pro внутри единственной поставки».
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
SRC = ROOT / "pro/PRO-DELIVERY.md"
DST = ROOT / "enterprise/PRO-TIER.md"

EDITS = [
    ("# Поставка Pro: что входит, что открывает, что удержано",
     "# Уровень лицензии Pro: что открывает, чем отличается от Community и Enterprise"),
    (
        "Документ едет внутри пакета Pro (`pro/PRO-DELIVERY.md`), поэтому читатель видит\n"
        "описание того артефакта, который держит в руках.\n\n"
        "Обновлён: 25.10.2026.",
        "Документ описывает УРОВЕНЬ ЛИЦЕНЗИИ Pro внутри единственной закрытой поставки\n"
        "(`enterprise/PRO-TIER.md`): пакет один, лицензия решает, что в нём открыто.\n"
        "Читатель видит описание того артефакта, который держит в руках.\n\n"
        "Обновлён: 26.10.2026.",
    ),
    (
        "Поставка Pro — это **сборка RAGRAF плюс закрытая часть**. Отличие Pro от\n"
        "Community измеряется тремя вещами:\n"
        "\n"
        "1. **Закрытые материалы** — каталог `pro/`: этот документ, инвентарь прав\n"
        "   (`pro/inventory.toml`) и описание закрытой части. Community их не получает\n"
        "   никогда (`editions/editions.toml`, раздел `[retained]`).\n"
        "2. **Закрытый модуль** — `src/ragraf/shared_index.py` (общий индекс команды,\n"
        "   ПРОМТ-И15). Он лежит в общем дереве, но публикуется только Pro: объявление\n"
        "   `pro_only` в `tools/release/manifest-pro.toml` и исключение того же пути в\n"
        "   манифесте Community — две стороны одного решения. Проверяется в обе стороны:\n"
        "   файл обязан быть в поставке Pro и обязан отсутствовать в Community-сборке\n"
        "   (`check_pro_delivery.py`), иначе «закрытый модуль» — слово, а не граница.\n"
        "3. **Права** — подписанный файл лицензии открывает возможности платных изданий,\n"
        "   код которых уже написан и проверен. Без лицензии те же операции отказывают\n"
        "   С ПРИЧИНОЙ, а не выполняются молча.\n"
        "\n"
        "Третьего класса отличий нет, и это проверяется: каждый файл поставки Pro —\n"
        "либо из набора Community, либо из объявленной папки издания, либо объявленный\n"
        "закрытый модуль. Файл, о котором нельзя сказать, откуда он, — находка.",
        "Поставка **одна** — `RAGRAF Enterprise` (решение владельца 26.10.2026): переход\n"
        "с Pro на Enterprise не требует установки, активируется лицензия, и открытые\n"
        "функции расширяются. Уровень открытого задаёт ПОДПИСАННЫЙ файл лицензии, а не\n"
        "другой пакет:\n"
        "\n"
        "1. **Один пакет.** Закрытые модули и закрытая папка `enterprise/` едут в одной\n"
        "   сборке; различаются только права. Проверяется в обе стороны: каждый\n"
        "   объявленный модуль обязан быть в поставке и обязан отсутствовать в\n"
        "   Community-сборке (`check_pro_delivery.py`), иначе «закрытый модуль» — слово, а\n"
        "   не граница.\n"
        "2. **Уровень Pro** открывает `quality-loop` и `shared-index`; уровень Enterprise —\n"
        "   их же плюс `sso`, `siem-export`, `offline-license`, `attestation`. Объявленные и\n"
        "   ненаписанные (`secret-broker`, `connectors`, `fleet`) названы в `missing` с\n"
        "   причиной, а не выданы за доступные.\n"
        "3. **Без лицензии** те же операции отказывают С ПРИЧИНОЙ, а не выполняются молча.\n"
        "\n"
        "Третьего класса отличий нет, и это проверяется: каждый файл поставки — либо из\n"
        "набора Community, либо из объявленной папки издания, либо объявленный закрытый\n"
        "модуль. Файл, о котором нельзя сказать, откуда он, — находка.",
    ),
    (
        "## 2. Чем Pro отличается от Community (замер 25.10.2026)\n"
        "\n"
        "| что | Community | Pro |\n"
        "|---|---|---|\n"
        "| файлов в собранном дереве (включая `checksums.sha256`) | 682 | 687 |\n"
        "| объём | печатает сборщик | печатает сборщик |\n"
        "| строк в манифесте | 38 включений, 30 исключений | 39 включений, 30 исключений |\n"
        "| закрытых модулей (`pro_only`) | 0 | 2 (`src/ragraf/shared_index.py`, `tests/test_shared_index.py`) |\n"
        "| продолжение цепочки | — | Enterprise наследует этот манифест (`inherit_chain = 2`) |\n"
        "| манифест | `tools/release/manifest.toml` | `tools/release/manifest-pro.toml` (наследует первый) |\n"
        "| лицензия | BUSL-1.1 | проприетарная, по договору |\n"
        "| действующие возможности | 5 базовых | 5 базовых + написанные платные по лицензии |",
        "## 2. Чем закрытая поставка отличается от Community (структура)\n"
        "\n"
        "| что | Community | Enterprise (единственная закрытая поставка) |\n"
        "|---|---|---|\n"
        "| манифест | `tools/release/manifest.toml` | `tools/release/manifest-enterprise.toml` (наследует Community) |\n"
        "| закрытых модулей (`pro_only`) | 0 | 10 |\n"
        "| закрытая папка | — | `enterprise/` |\n"
        "| уровни лицензии | — | `pro` (2 написанные возможности), `enterprise` (все 6) |\n"
        "| лицензия | BUSL-1.1 | проприетарная, по договору |\n"
        "| действующие возможности | 5 базовых | 5 базовых + написанные платные по лицензии |",
    ),
    (
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-community\n"
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-pro --manifest tools\\release\\manifest-pro.toml",
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-community\n"
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-enterprise --manifest tools\\release\\manifest-enterprise.toml",
    ),
    (
        "Манифест Pro **не копирует** правила Community, а наследует их\n"
        "(`[release] inherits`). Копия разошлась бы на первой правке, и расхождение не\n"
        "видно глазами: пакет Pro просто перестал бы совпадать с Community по составу.",
        "Манифест **не копирует** правила Community, а наследует их\n"
        "(`[release] inherits`, цепочка из одного звена). Копия разошлась бы на первой\n"
        "правке, и расхождение не видно глазами: пакет просто перестал бы совпадать с\n"
        "Community по составу.",
    ),
    (
        "# сборка Pro (приёмник обязан быть вне живого дерева: иначе сборка попадёт в\n"
        "# свой же индекс — сборщик отказывает с кодом 2)\n"
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-pro --manifest tools\\release\\manifest-pro.toml\n"
        "\n"
        "# девять правил на собранном дереве\n"
        "python tools\\release\\verify_release.py --tree %TEMP%\\ragraf-pro --manifest tools\\release\\manifest-pro.toml\n"
        "\n"
        "# гейт порч: проверяльщик обязан ловить каждую порчу именно своим правилом\n"
        "python tools\\release\\gate_release.py --manifest tools\\release\\manifest-pro.toml",
        "# сборка коммерческой поставки (приёмник обязан быть вне живого дерева: иначе\n"
        "# сборка попадёт в свой же индекс — сборщик отказывает с кодом 2)\n"
        "python tools\\release\\build_release.py --out %TEMP%\\ragraf-enterprise --manifest tools\\release\\manifest-enterprise.toml\n"
        "\n"
        "# девять правил на собранном дереве\n"
        "python tools\\release\\verify_release.py --tree %TEMP%\\ragraf-enterprise --manifest tools\\release\\manifest-enterprise.toml\n"
        "\n"
        "# гейт порч: проверяльщик обязан ловить каждую порчу именно своим правилом\n"
        "python tools\\release\\gate_release.py --manifest tools\\release\\manifest-enterprise.toml",
    ),
    (
        "| `enterprise/**` | материалы другого издания | удержано объявлением, для пакета Enterprise |",
        "| `enterprise/**` | закрытая папка поставки | едет в пакете Enterprise, в Community не входит никогда |",
    ),
    (
        "Поставка Pro аддитивна: она не меняет ни поведение операций, ни схему хранилищ,\n"
        "ни нумерацию ревизий. Откат — это удаление четырёх вещей:\n"
        "\n"
        "1. `tools/release/manifest-pro.toml`, `tools/release/check_pro_delivery.py`,\n"
        "   `pro/inventory.toml`, `pro/PRO-DELIVERY.md`;\n"
        "2. свойств 12–14 в `tools/check_release_manifest.py` и класса «публикуется в Pro»\n"
        "   в `tools/release/editions_report.py`;\n"
        "3. наследования манифеста в `tools/release/relcommon.py` (`[release] inherits`);\n"
        "4. `status = \"shipped\"` у издания Pro в `editions/editions.toml`.",
        "Поставка аддитивна: она не меняет ни поведение операций, ни схему хранилищ, ни\n"
        "нумерацию ревизий. Откат возвращает РАЗДЕЛЬНЫЕ поставки Pro и Enterprise (до\n"
        "26.10.2026) и состоит из четырёх шагов:\n"
        "\n"
        "1. вернуть `tools/release/manifest-pro.toml` и `pro/` из\n"
        "   `archive/` (`python tools\\keep_cut.py --list`, затем `--restore`);\n"
        "2. вернуть издание Pro в `editions/editions.toml` и `inherit_chain = 2` в\n"
        "   `manifest-enterprise.toml`;\n"
        "3. вернуть `MANIFEST = …manifest-pro.toml` в `check_pro_delivery.py`;\n"
        "4. развести инвентарь на два файла (`pro/inventory.toml` и\n"
        "   `enterprise/inventory.toml`) — склеенный лежит в\n"
        "   `.ragraf/backup-i15/enterprise_inventory.toml`.",
    ),
]


def main() -> int:
    text = SRC.read_text(encoding="utf-8")
    for old, new in EDITS:
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ: фрагмент встречается {count} раз: {old[:70]!r}")
            return 1
        text = text.replace(old, new)
    DST.write_bytes(text.encode("utf-8"))
    print(f"  enterprise/PRO-TIER.md: {DST.stat().st_size} Б ({len(EDITS)} правок)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
