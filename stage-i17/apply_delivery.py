#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Этап И17 в живом дереве продукта: EULA, документы, 32-я проверка.

Правка идёт скриптом, потому что живое дерево лежит вне рабочего каталога
агента. Каждый якорь обязан встретиться ровно столько раз, сколько объявлено;
несовпадение — остановка без записи. Перед записью каждый изменяемый файл
копируется в `.ragraf/backup-i17/<относительный путь>` (откат — копированием
обратно).

Запуск:
    python apply_delivery.py --stage <каталог со stage-файлами> [--check]
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = ROOT / ".ragraf/backup-i17"

CHECK_FUNCTION = r'''
function Test-SingleDeliveryCopy {
    <#
    .SYNOPSIS
        Документы поставки описывают одну закрытую поставку и два уровня лицензии.

    .DESCRIPTION
        Измеренный дефект (26.10.2026, этап И17): решение «закрытая поставка одна,
        Pro — уровень лицензии внутри неё» проведено в коде этапом И15, а
        `community/EULA.md` продолжал говорить «относится к изданиям Pro и
        Enterprise» и «сборку соответствующего издания». Расхождение видит
        покупатель, и не видит ни одна проверка: EULA никто не сверял с базовой
        линией, а слова «издание» и «Pro» встречаются в документах десятки раз
        законно — поэтому grep тут не помогает.

        Проверка формулируется через свойства, а не через написание: EULA называет
        оба уровня и говорит, что поставка одна; переход между уровнями описан как
        активация лицензии, а не установка; названы ВСЕ написанные платные
        возможности из `src/ragraf/edition_baseline.json`; объявленные не выданы за
        написанные; Pro не назван отдельным пакетом или сборкой; манифест
        действительно кладёт EULA в поставку; переводы README не заявляют двух
        пакетов; `editions.toml` называет закрытую поставку единственной;
        `docs/AGENTS-context.md` объявляет границу про сайт.

        Молчаливый пропуск запрещён: нет скрипта, нет python или ноль осмотренных
        объектов — это провал, а не «нечего проверять».
    #>
    $problems = [System.Collections.Generic.List[string]]::new()
    $checkName = 'delivery documents describe one closed delivery and two licence levels'

    $toolPath = Join-Path $script:ProjectRoot 'tools/check_single_delivery.py'
    if (-not (Test-Path -LiteralPath $toolPath)) {
        return New-CheckResult -Name $checkName -Ok $false -Examined 0 `
            -Details @('NOT-IMPLEMENTED: нет tools/check_single_delivery.py')
    }

    $python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $python) {
        return New-CheckResult -Name $checkName -Ok $false -Examined 0 `
            -Details @('NOT-IMPLEMENTED: python не найден в PATH')
    }

    $output = & $python.Source $toolPath --root $script:ProjectRoot 2>&1
    $code = $LASTEXITCODE
    $text = ($output | Out-String).Trim()
    Write-Host "    документы поставки: $text"

    $examinedText = ([regex]::Match($text, 'осмотрено:\s*(\d+)')).Groups[1].Value
    $examined = if ($examinedText) { [int]$examinedText } else { 0 }

    if ($code -ne 0) {
        foreach ($line in ($output | Where-Object { $_ -is [string] })) {
            if ($line -match '^\s*FAIL:') { $problems.Add(($line -replace '^\s*FAIL:\s*', '')) }
        }
        if ($problems.Count -eq 0) {
            $problems.Add("проверка документов поставки завершилась кодом $code без расшифровки")
        }
    }
    if ($examined -eq 0) {
        $problems.Add('ни одного наблюдения не сделано: «ноль проверенного» — это не PASS')
    }

    return New-CheckResult -Name $checkName -Ok ($problems.Count -eq 0) -Examined $examined -Details $problems
}

'''

BOUNDARY_SECTION = """
## 15. Границы: что проверяется вне этого дерева

Раздел появился этапом И17 (26.10.2026), потому что дефект нашёлся ровно здесь:
решение «закрытая поставка одна, Pro — уровень лицензии внутри неё» провели в
коде, а страницы сайта ragraf.ru продолжали продавать два пакета. Страниц в
этом дереве нет, и ни одна проверка их не читала.

**Страницы сайта `ragraf.ru` живут в отдельном репозитории** — приватный
`paulmann/ragraf-site`, локальный клон `C:\\AutoClaw\\RAGRAF.git\\ragraf-site`.
Публикуемый docroot на хосте — только результат публикации (`tools/deploy-server.sh`
делает `git reset --hard origin/main`, `npm run build`, затем `rsync --delete`).
Правка файлов в docroot теряется при следующем деплое — править нужно клон.

**Их проверяет гейт самого репозитория сайта**: `php tools/check-editions.php`
(77 наблюдений на 26.10.2026). Он требует, чтобы в четырёх локалях страницы
`/editions/` и `/license/` называли одну поставку и два уровня лицензии, чтобы
переход между уровнями был описан как активация лицензии, чтобы Pro нигде не был
назван отдельной сборкой, чтобы оба адреса были в реестре страниц и в
`sitemap.xml`, и — если задан `RAGRAF_PRODUCT_ROOT` — сверяет число возможностей
с `src/ragraf/edition_baseline.json`. Гейт стоит в деплое перед публикацией:
расхождение отменяет публикацию до записи в docroot.

**Что здесь НЕ проверяется и почему.** Совпадение опубликованного текста с
репозиторием: у чекера этого дерева нет сети, а у гейта сайта нет доступа к
боевому хосту. Проверка выполняется запросом после деплоя (`curl` по адресу и
сверка текста), и это ручной шаг публикации, а не свойство чекера. Поэтому
утверждение «страницы сайта соответствуют поставке» опирается на прогон гейта
сайта и на запрос к живому адресу — и без них считаться проверенным не может.
"""

EDITS: dict[str, list[tuple[str, str, int]]] = {
    "enterprise/PRO-TIER.md": [
        (
            "Точный объём в байтах здесь не назван намеренно: этот документ сам входит в\n"
            "пакет Pro, поэтому любая его правка меняет объём — число было бы неверным сразу\n"
            "после записи.",
            "Точный объём в байтах здесь не назван намеренно: этот документ сам входит в\n"
            "закрытую поставку, поэтому любая его правка меняет объём — число было бы\n"
            "неверным сразу после записи.",
            1,
        ),
        (
            "* **Не заменяет собой сеть и публикацию**: сборка Pro в публичный репозиторий не\n"
            "  выкладывается (канал — приватный индекс), и проверка этого не подтверждает.",
            "* **Не заменяет собой сеть и публикацию**: закрытая поставка в публичный\n"
            "  репозиторий не выкладывается (канал — приватный индекс), и проверка этого не\n"
            "  подтверждает.",
            1,
        ),
    ],
    "docs/AGENTS-context.md": [
        ("(**31 проверка**,", "(**32 проверки**,", 1),
        (
            "`checks: 31, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
            "`checks: 32, errors: 0, warnings: 0, Result: PASS`). Новые проверки —",
            1,
        ),
    ],
    "AGENTS.md": [
        (
            "`checks: 31` (замер 26 октября 2026, добавлена проверка видимости поставки для git; строка\n"
            "`checks: 31, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число",
            "`checks: 32` (замер 26 октября 2026, добавлена проверка документов единственной\n"
            "поставки — этап И17; строка\n"
            "`checks: 32, errors: 0, warnings: 0, not-applicable: 0`, `Result: PASS`). Число",
            1,
        ),
    ],
    "docs/skills/ragraf-core/reference/repair.md": [
        ("**0 ошибок, 0 предупреждений, 31 проверка**", "**0 ошибок, 0 предупреждений, 32 проверки**", 1),
    ],
    "harness/skills/ragraf-core/reference/repair.md": [
        ("**0 ошибок, 0 предупреждений, 31 проверка**", "**0 ошибок, 0 предупреждений, 32 проверки**", 1),
    ],
    "docs/03_implementation/HARNESS_INTEGRATION.md": [
        ("фасад — 52 операции, CLI — 21 подкоманда; чекер — 31 проверка.", "фасад — 52 операции, CLI — 21 подкоманда; чекер — 32 проверки.", 1),
    ],
    "docs/03_implementation/EDITIONS-PRO.md": [
        ("Чекер — **31 проверка**", "Чекер — **32 проверки**", 1),
    ],
    "tools/Invoke-ProjectDoctrine.ps1": [
        (
            "    31 проверка — ровно столько, сколько записей в реестре `$script:CheckFunctions`;",
            "    32 проверки — ровно столько, сколько записей в реестре `$script:CheckFunctions`;",
            1,
        ),
        (
            "    состояние проекта: гонять все 30 ради одной — минуты впустую.",
            "    состояние проекта: гонять все 32 ради одной — минуты впустую.",
            1,
        ),
        (
            "$script:CheckFunctions = @(",
            CHECK_FUNCTION.lstrip("\n") + "$script:CheckFunctions = @(",
            1,
        ),
        (
            "    'Test-DeliveryVisibleToGit'\n)",
            "    'Test-DeliveryVisibleToGit'\n    'Test-SingleDeliveryCopy'\n)",
            1,
        ),
    ],
}


def backup(relative: str) -> None:
    source = ROOT / relative
    target = BACKUP / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        shutil.copy2(source, target)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    stage = Path(args.stage)

    problems: list[str] = []

    # --- новые файлы -----------------------------------------------------
    copies = {
        "community/EULA.md": stage / "EULA.new.md",
        "tools/check_single_delivery.py": stage / "check_single_delivery.py",
    }

    # --- якорные правки --------------------------------------------------
    for relative, edits in EDITS.items():
        path = ROOT / relative
        if not path.is_file():
            problems.append(f"нет файла {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        for old, new, expected in edits:
            found = text.count(old)
            if found != expected:
                problems.append(f"{relative}: якорь встречается {found} раз вместо {expected}: {old[:60]!r}")
                continue
            text = text.replace(old, new)
        if problems:
            continue
        if not args.check:
            backup(relative)
            path.write_text(text, encoding="utf-8", newline="\n")

    # --- раздел про границу сайта ---------------------------------------
    context = ROOT / "docs/AGENTS-context.md"
    if "## 15. Границы: что проверяется вне этого дерева" in context.read_text(encoding="utf-8"):
        problems.append("docs/AGENTS-context.md: раздел 15 уже есть — правка была бы второй копией")
    elif not problems:
        if not args.check:
            with context.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(BOUNDARY_SECTION)

    # --- копирование новых версий ---------------------------------------
    if not problems and not args.check:
        for relative, source in copies.items():
            if not source.is_file():
                problems.append(f"нет stage-файла {source}")
                continue
            target = ROOT / relative
            backup(relative)
            text = source.read_text(encoding="utf-8").replace("\r\n", "\n")
            target.write_text(text, encoding="utf-8", newline="\n")

    if problems:
        for problem in problems:
            print("FAIL:", problem)
        print(f"провалов: {len(problems)}")
        return 1
    total = sum(len(v) for v in EDITS.values()) + len(copies) + 1
    print(f"осмотрено: {total}")
    print("проверка якорей пройдена, записи нет" if args.check else "записано; бэкап в .ragraf/backup-i17")
    return 0


if __name__ == "__main__":
    sys.exit(main())
