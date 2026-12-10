#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Патч страниц сайта ragraf.ru: одна закрытая поставка, два уровня лицензии.

Правка идёт скриптом, потому что репозиторий сайта лежит вне рабочего каталога
агента. Каждый якорь обязан встретиться ровно столько раз, сколько объявлено:
несовпадение — остановка без записи, а не «почти применилось».

Запуск: python patch_site_pages.py [--check]
"""

from __future__ import annotations

import sys
from pathlib import Path

def _root() -> Path:
    """Корень репозитория сайта; --root позволяет прогнать патч в песочнице."""
    for i, arg in enumerate(sys.argv):
        if arg == "--root" and i + 1 < len(sys.argv):
            return Path(sys.argv[i + 1])
    return Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site")


SITE = _root()

EDITIONS = SITE / "src/Sections/Editions.php"
LICENSE = SITE / "src/Sections/LicensePage.php"
INDEX = SITE / "public/index.php"

# --- Editions.php ------------------------------------------------------------

EDITS: list[tuple[str, str, int]] = [
    # 1. Шапка файла: о чём страница.
    (
        " * What it answers, in this order: what the three editions are, what each one\n"
        " * gives, what you take on by choosing it, and which one fits. The comparison is\n"
        " * two tables, because two different questions are being asked:",
        " * What it answers, in this order: what the one closed delivery is, what each\n"
        " * licence level inside it opens, what you take on by choosing a level, and how\n"
        " * the move between levels works. The comparison is two tables, because two\n"
        " * different questions are being asked:",
        1,
    ),
    # 2. Версия файла.
    (
        " * @version 2.1.0 — page rebuilt as a product comparison (facts strip, edition",
        " * @version 2.2.0 — one closed delivery, two licence levels (26.10.2026): Pro is\n"
        " *                  no longer described as a separate package, and the move\n"
        " *                  between levels (a new licence file, no installation) has its\n"
        " *                  own block. Capability numbers are unchanged and measured.\n"
        " *                  2.1.0 — page rebuilt as a product comparison (facts strip, edition",
        1,
    ),
    # 3. Карточка Community: публичный продукт, а не «одно из трёх изданий».
    (
        "'Локальный индекс кода и документов: граф, векторы, схема из миграций и живых баз. Бесплатно, без лицензионного файла.'",
        "'Публичный продукт, бесплатный уровень: локальный индекс кода и документов — граф, векторы, схема из миграций и живых баз. Лицензионного файла нет.'",
        1,
    ),
    # 4. Карточка Pro: уровень лицензии, а не пакет.
    (
        "'То же ядро плюс то, что нужно команде: общий индекс для нескольких машин и контур качества, который измеряет сам индекс.'",
        "'Уровень лицензии внутри той же закрытой поставки: то же ядро плюс общий индекс "
        "для нескольких машин и контур качества, который измеряет сам индекс. Отдельной "
        "сборки нет — уровень открывает подписанный файл лицензии.'",
        1,
    ),
    (
        "'Три возможности объявлены заранее: брокер секретов, коннекторы, управление парком'",
        "'Три возможности объявлены заранее и кода не имеют: брокер секретов, коннекторы, управление парком'",
        1,
    ),
    (
        "'page.editions.card.pro.licence',\n"
        "            'EULA и подписанный файл лицензии (Ed25519), проверка локально и без сети'",
        "'page.editions.card.pro.licence',\n"
        "            'EULA и подписанный файл лицензии уровня Pro (Ed25519): проверка локальная, сеть не нужна'",
        1,
    ),
    # 5. Карточка Enterprise: тот же файл поставки.
    (
        "'Всё из Pro плюс контур организации: вход через ваш OIDC, выгрузка журналов в SIEM, офлайн-лицензия и аттестация поставки.'",
        "'Уровень лицензии Enterprise в той же поставке: всё из Pro плюс контур "
        "организации — вход через ваш OIDC, выгрузка журналов в SIEM, офлайн-лицензия и "
        "аттестация поставки. Файлы те же, что у Pro.'",
        1,
    ),
    (
        "'page.editions.card.enterprise.licence',\n"
        "            'EULA и подписанный файл лицензии; офлайн-лицензия для контура без сети'",
        "'page.editions.card.enterprise.licence',\n"
        "            'Тот же файл лицензии, уровень Enterprise; офлайн-лицензия для контура без сети'",
        1,
    ),
    # 6. Заголовки слоёв матрицы: уровни, а не издания.
    (
        "Ui::t('page.editions.layer.core', 'Ядро индекса — есть во всех изданиях')",
        "Ui::t('page.editions.layer.core', 'Ядро индекса — есть на всех уровнях')",
        1,
    ),
    (
        "Ui::t('page.editions.layer.team', 'Команда и качество — Pro и Enterprise')",
        "Ui::t('page.editions.layer.team', 'Команда и качество — уровни Pro и Enterprise')",
        1,
    ),
    (
        "Ui::t('page.editions.layer.org', 'Организация — только Enterprise')",
        "Ui::t('page.editions.layer.org', 'Организация — только уровень Enterprise')",
        1,
    ),
    # 7. Таблица условий: как получают уровень.
    (
        "Ui::t('page.editions.terms.delivery.p', 'Приватная сборка из того же источника, собранная по профилю Pro')",
        "Ui::t('page.editions.terms.delivery.p', 'Та же закрытая поставка; уровень задаёт файл лицензии Pro')",
        1,
    ),
    (
        "Ui::t('page.editions.terms.delivery.e', 'Приватная сборка из того же источника по профилю Enterprise')",
        "Ui::t('page.editions.terms.delivery.e', 'Та же закрытая поставка; уровень задаёт файл лицензии Enterprise')",
        1,
    ),
    (
        "Ui::t('page.editions.terms.check.e', 'Тот же файл плюс офлайн-лицензия для закрытого контура')",
        "Ui::t('page.editions.terms.check.e', 'Файл уровня Enterprise плюс офлайн-лицензия для закрытого контура')",
        1,
    ),
    # 8. «Как выбрать»: выбирают уровень.
    (
        "Ui::t('page.editions.choose.title', 'Какое издание брать')",
        "Ui::t('page.editions.choose.title', 'Какой уровень брать')",
        1,
    ),
    (
        "'Нужен Pro: общий индекс вместо копии у каждого и контур качества, чтобы видеть деградацию выдачи до того, как её заметит человек.'",
        "'Нужен уровень Pro: общий индекс вместо копии у каждого и контур качества, чтобы видеть деградацию выдачи до того, как её заметит человек.'",
        1,
    ),
    (
        "'Нужен Enterprise: вход через свой OIDC, выгрузка журналов в SIEM, аттестация поставки и работа в контуре без сети.'",
        "'Нужен уровень Enterprise: вход через свой OIDC, выгрузка журналов в SIEM, аттестация поставки и работа в контуре без сети.'",
        1,
    ),
    # 9. Блок выпуска: 0.3.1 и то, что изменилось по существу.
    (
        "    Ui::t('page.editions.release.b1', 'Контур качества вынесен в отдельный модуль: в Community его нет, измерение индекса осталось базовым'),\n"
        "    Ui::t('page.editions.release.b2', 'Добавлены условия использования платных изданий (EULA)'),\n"
        "    Ui::t('page.editions.release.b3', 'Снимок размеров индекса в README сверяется с записью ревизии, а не с прошлым прогоном'),",
        "    Ui::t('page.editions.release.b1', 'Закрытая поставка одна: Pro и Enterprise — уровни лицензии внутри неё, отдельной сборки под Pro нет'),\n"
        "    Ui::t('page.editions.release.b2', 'Переход Pro → Enterprise — новый файл лицензии: установка не выполняется'),\n"
        "    Ui::t('page.editions.release.b3', 'Единый инвентарь прав (enterprise/inventory.toml): поле edition называет уровень лицензии, а не пакет'),",
        1,
    ),
    (
        "Ui::t('page.editions.release.title', 'Что нового в 0.3.0')",
        "Ui::t('page.editions.release.title', 'Что нового в 0.3.1')",
        1,
    ),
    (
        'href="https://github.com/paulmann/RAGRAF/releases/tag/v0.3.0"',
        'href="https://github.com/paulmann/RAGRAF/releases/tag/v0.3.1"',
        1,
    ),
    # 10. Письмо и кнопки.
    (
        "'RAGRAF: обсудить Pro и Enterprise'",
        "'RAGRAF: обсудить уровень лицензии Pro или Enterprise'",
        1,
    ),
    (
        "Ui::t('page.editions.card.cta.request', 'Запросить условия')",
        "Ui::t('page.editions.card.cta.request', 'Запросить условия уровня')",
        2,
    ),
    # 11. Заголовок страницы.
    (
        "            Ui::t('page.editions.eyebrow', 'Издания'),\n"
        "            Ui::t('page.editions.title', 'Community, Pro, Enterprise'),",
        "            Ui::t('page.editions.eyebrow', 'Издания и уровни лицензии'),\n"
        "            Ui::t('page.editions.title', 'Одна поставка, два уровня лицензии'),",
        1,
    ),
    (
        "Ui::t('page.editions.caption', 'Возможности по изданиям')",
        "Ui::t('page.editions.caption', 'Возможности по уровням лицензии')",
        1,
    ),
    (
        "Ui::t('page.editions.terms.caption', 'Условия по изданиям')",
        "Ui::t('page.editions.terms.caption', 'Условия по уровням лицензии')",
        1,
    ),
    # 12. (граница «где файлы, а где лицензия» живёт в каталоге локалей: у ключа
    # page.editions.note.boundary пустой запасной текст, поэтому правка — в языках.)
    # 13. Блок «Переход между уровнями»: данные.
    (
        "\n$badge = static function (string $status): string {",
        "\n/**\n"
        " * «Переход между уровнями»: три факта, которые решают покупку уровня и которые\n"
        " * нельзя понять из таблицы возможностей.\n"
        " *\n"
        " * @var list<string> $upgrade\n"
        " */\n"
        "$upgrade = [\n"
        "    Ui::t(\n"
        "        'page.editions.upgrade.p1',\n"
        "        'Pro → Enterprise: лицензиар выдаёт файл уровня Enterprise, и открываются OIDC, SIEM, офлайн-лицензия и аттестация. Установка, обновление поставки и перенос данных не выполняются — файлы те же.'\n"
        "    ),\n"
        "    Ui::t(\n"
        "        'page.editions.upgrade.p2',\n"
        "        'Enterprise → Pro при продлении на меньший уровень: выдаётся файл уровня Pro, возможности уровня Enterprise закрываются, индекс, журналы и настройки остаются на месте.'\n"
        "    ),\n"
        "    Ui::t(\n"
        "        'page.editions.upgrade.p3',\n"
        "        'Срок истёк или файла лицензии нет: действует Community — данные и индекс остаются, платные операции отказывают с названной причиной.'\n"
        "    ),\n"
        "];\n"
        "\n$badge = static function (string $status): string {",
        1,
    ),
    # 14. Блок «Переход между уровнями»: разметка.
    (
        "        <div class=\"mt-12 grid gap-4 lg:grid-cols-3\">\n"
        "            <?= $cards ?>\n"
        "        </div>",
        "        <div class=\"mt-12 grid gap-4 lg:grid-cols-3\">\n"
        "            <?= $cards ?>\n"
        "        </div>\n"
        "\n"
        "        <div class=\"mt-8 rounded-2xl border border-border bg-card/60 p-6\">\n"
        "            <p class=\"text-xs font-semibold uppercase tracking-wide text-muted-foreground\">\n"
        "                <?= Html::e(Ui::t('page.editions.upgrade.title', 'Переход между уровнями')) ?>\n"
        "            </p>\n"
        "            <p class=\"mt-3 max-w-3xl text-sm leading-6 text-muted-foreground\">\n"
        "                <?= Html::e(Ui::t('page.editions.upgrade.lead', '')) ?>\n"
        "            </p>\n"
        "            <ul class=\"mt-4 space-y-2 text-sm leading-6 text-muted-foreground\">\n"
        "                <?php foreach ($upgrade as $item) : ?>\n"
        "                    <li class=\"flex items-start gap-2\">\n"
        "                        <span class=\"mt-1 shrink-0 text-primary\" aria-hidden=\"true\"><?= Icon::render('arrow-right', 13) ?></span>\n"
        "                        <span><?= Html::e($item) ?></span>\n"
        "                    </li>\n"
        "                <?php endforeach; ?>\n"
        "            </ul>\n"
        "        </div>",
        1,
    ),
]

# --- LicensePage.php ---------------------------------------------------------

LICENSE_EDITS: list[tuple[str, str, int]] = [
    (
        " * Four short blocks (what you may do, what you may not, when it becomes\n"
        " * Apache-2.0, why this is not called open source) plus three questions people\n"
        " * actually ask. Wording deliberately avoids \"open source\": BSL is not OSI\n"
        " * approved, and the product says so instead of hiding it.",
        " * Four short blocks (what you may do, what you may not, when it becomes\n"
        " * Apache-2.0, why this is not called open source), one block about the paid\n"
        " * licence levels (Pro and Enterprise live in a single closed delivery, opened\n"
        " * by a signed licence file) plus the questions people actually ask. Wording\n"
        " * deliberately avoids \"open source\": BSL is not OSI approved, and the product\n"
        " * says so instead of hiding it.",
        1,
    ),
    (
        " * @version 1.0.1 — icons and render() signature fixed against Icon::MAP.",
        " * @version 1.1.0 — paid licence levels named (one closed delivery, two levels,\n"
        " *                  transition by licence file) and EULA.md added to sources.\n"
        " *                  1.0.1 — icons and render() signature fixed against Icon::MAP.",
        1,
    ),
    (
        "$faq = [\n"
        "    ['page.license.q1', 'page.license.a1'],\n"
        "    ['page.license.q2', 'page.license.a2'],\n"
        "    ['page.license.q3', 'page.license.a3'],\n"
        "];",
        "$faq = [\n"
        "    ['page.license.q1', 'page.license.a1'],\n"
        "    ['page.license.q2', 'page.license.a2'],\n"
        "    ['page.license.q3', 'page.license.a3'],\n"
        "    ['page.license.q4', 'page.license.a4'],\n"
        "];",
        1,
    ),
    (
        "        <h3 class=\"mt-14 text-lg font-semibold text-foreground\"><?= Html::e(Ui::t('page.license.faq.title', 'Частые вопросы')) ?></h3>",
        "        <div class=\"mt-6 rounded-2xl border border-border bg-card/60 p-5\">\n"
        "            <div class=\"flex items-center gap-2\">\n"
        "                <?= Icon::render('layers', 16, 'text-primary') ?>\n"
        "                <h3 class=\"text-sm font-semibold text-foreground\"><?= Html::e(Ui::t('page.license.tiers.title', 'Платные уровни лицензии')) ?></h3>\n"
        "            </div>\n"
        "            <p class=\"mt-3 text-sm leading-6 text-muted-foreground\"><?= Html::e(Ui::t('page.license.tiers.text', '')) ?></p>\n"
        "            <div class=\"mt-4 flex flex-wrap gap-3 text-sm\">\n"
        "                <a class=\"rounded-lg border border-border/70 px-3 py-1.5 text-foreground transition-colors hover:border-primary/40\"\n"
        "                   href=\"<?= Html::e($prefix . '/editions/') ?>\"><?= Html::e(Ui::t('page.license.tiers.editions', 'Уровни и что открывает каждый')) ?></a>\n"
        "                <a class=\"rounded-lg border border-border/70 px-3 py-1.5 text-foreground transition-colors hover:border-primary/40\"\n"
        "                   href=\"https://github.com/paulmann/RAGRAF/blob/main/EULA.md\"><?= Html::e(Ui::t('page.license.tiers.eula', 'Условия платных уровней (EULA)')) ?></a>\n"
        "            </div>\n"
        "        </div>\n"
        "\n"
        "        <h3 class=\"mt-14 text-lg font-semibold text-foreground\"><?= Html::e(Ui::t('page.license.faq.title', 'Частые вопросы')) ?></h3>",
        1,
    ),
    (
        "                <?php foreach (['LICENSE', 'NOTICE', 'CLA.md', 'SUPPORT.md'] as $file) : ?>",
        "                <?php foreach (['LICENSE', 'NOTICE', 'EULA.md', 'CLA.md', 'SUPPORT.md'] as $file) : ?>",
        1,
    ),
    (
        "use Site\\Support\\Locale;\nuse Site\\Support\\Ui;\n\n/** @var Locale $locale */",
        "use Site\\Support\\Locale;\nuse Site\\Support\\Ui;\n\n/** @var Locale $locale */\n\n$prefix = $locale->pathPrefix();",
        1,
    ),
]

# --- public/index.php -------------------------------------------------------

INDEX_EDITS: list[tuple[str, str, int]] = [
    (
        "title: \\Site\\Support\\Ui::t('page.editions.meta.title', 'Издания RAGRAF: Community, Pro, Enterprise'),",
        "title: \\Site\\Support\\Ui::t('page.editions.meta.title', 'RAGRAF: одна поставка, два уровня лицензии — Pro и Enterprise'),",
        1,
    ),
]


def apply(path: Path, edits: list[tuple[str, str, int]], check_only: bool) -> list[str]:
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    for old, new, expected in edits:
        found = text.count(old)
        if found != expected:
            problems.append(f"{path.name}: якорь встречается {found} раз вместо {expected}: {old[:70]!r}")
            continue
        text = text.replace(old, new)
    if problems or check_only:
        return problems
    path.write_text(text, encoding="utf-8", newline="\n")
    return problems


def main() -> int:
    check_only = "--check" in sys.argv
    problems: list[str] = []
    for path, edits in ((EDITIONS, EDITS), (LICENSE, LICENSE_EDITS), (INDEX, INDEX_EDITS)):
        if not path.is_file():
            problems.append(f"нет файла {path}")
            continue
        problems.extend(apply(path, edits, check_only))
    if problems:
        for problem in problems:
            print("FAIL:", problem)
        print(f"провалов: {len(problems)}")
        return 1
    total = len(EDITS) + len(LICENSE_EDITS) + len(INDEX_EDITS)
    print(f"осмотрено: {total}")
    print("готово" if not check_only else "проверка якорей пройдена, записи нет")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
