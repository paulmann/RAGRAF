<?php

/**
 * License section — Business Source License 1.1 in plain words.
 *
 * Four short blocks (what you may do, what you may not, when it becomes
 * Apache-2.0, why this is not called open source), one block about the paid
 * licence levels (Pro and Enterprise live in a single closed delivery, opened
 * by a signed licence file) plus the questions people actually ask. Wording
 * deliberately avoids "open source": BSL is not OSI approved, and the product
 * says so instead of hiding it.
 *
 * Icons come from Site\Components\Icon::MAP, which throws on an unknown name;
 * the signature is render(string $name, int $size, string $class).
 *
 * Expected scope variables:
 *   $locale Locale — resolved request locale
 *
 * Author:  Mikhail Deynekin
 * Site:    https://Deynekin.com
 * Email:   Mikhail@Deynekin.com
 *
 * @version 1.1.0 — paid licence levels named (one closed delivery, two levels,
 *                  transition by licence file) and EULA.md added to sources.
 *                  1.0.1 — icons and render() signature fixed against Icon::MAP.
 */

declare(strict_types=1);

use Site\Components\Icon;
use Site\Components\SectionTitle;
use Site\Support\Html;
use Site\Support\Locale;
use Site\Support\Ui;

/** @var Locale $locale */

$prefix = $locale->pathPrefix();

/** @var list<array{0: string, 1: string, 2: string}> $blocks */
$blocks = [
    ['page.license.p1.title', 'page.license.p1.text', 'check'],
    ['page.license.p2.title', 'page.license.p2.text', 'x'],
    ['page.license.p3.title', 'page.license.p3.text', 'history'],
    ['page.license.p4.title', 'page.license.p4.text', 'info'],
];

$faq = [
    ['page.license.q1', 'page.license.a1'],
    ['page.license.q2', 'page.license.a2'],
    ['page.license.q3', 'page.license.a3'],
    ['page.license.q4', 'page.license.a4'],
];
?>
<section id="license" class="relative scroll-mt-24 border-t border-border/60 py-20 sm:py-24 lg:py-28" aria-labelledby="license-title">
    <div class="mx-auto w-full max-w-4xl px-4 sm:px-6 lg:px-8">
        <?= SectionTitle::render(
            Ui::t('page.license.eyebrow', 'Лицензия'),
            Ui::t('page.license.title', 'Business Source License 1.1'),
            Ui::t('page.license.lead', ''),
        ) ?>

        <div class="mt-12 grid gap-4 sm:grid-cols-2">
            <?php foreach ($blocks as [$titleKey, $textKey, $icon]) : ?>
                <div class="rounded-2xl border border-border bg-card/60 p-5">
                    <div class="flex items-center gap-2">
                        <?= Icon::render($icon, 16, 'text-primary') ?>
                        <h3 class="text-sm font-semibold text-foreground"><?= Html::e(Ui::t($titleKey, '')) ?></h3>
                    </div>
                    <p class="mt-3 text-sm leading-6 text-muted-foreground"><?= Html::e(Ui::t($textKey, '')) ?></p>
                </div>
            <?php endforeach; ?>
        </div>

        <div class="mt-6 rounded-2xl border border-border bg-card/60 p-5">
            <div class="flex items-center gap-2">
                <?= Icon::render('layers', 16, 'text-primary') ?>
                <h3 class="text-sm font-semibold text-foreground"><?= Html::e(Ui::t('page.license.tiers.title', 'Платные уровни лицензии')) ?></h3>
            </div>
            <p class="mt-3 text-sm leading-6 text-muted-foreground"><?= Html::e(Ui::t('page.license.tiers.text', '')) ?></p>
            <div class="mt-4 flex flex-wrap gap-3 text-sm">
                <a class="rounded-lg border border-border/70 px-3 py-1.5 text-foreground transition-colors hover:border-primary/40"
                   href="<?= Html::e($prefix . '/editions/') ?>"><?= Html::e(Ui::t('page.license.tiers.editions', 'Уровни и что открывает каждый')) ?></a>
                <a class="rounded-lg border border-border/70 px-3 py-1.5 text-foreground transition-colors hover:border-primary/40"
                   href="https://github.com/paulmann/RAGRAF/blob/main/EULA.md"><?= Html::e(Ui::t('page.license.tiers.eula', 'Условия платных уровней (EULA)')) ?></a>
            </div>
        </div>

        <h3 class="mt-14 text-lg font-semibold text-foreground"><?= Html::e(Ui::t('page.license.faq.title', 'Частые вопросы')) ?></h3>
        <dl class="mt-6 divide-y divide-border/60 rounded-2xl border border-border">
            <?php foreach ($faq as [$qKey, $aKey]) : ?>
                <div class="p-5">
                    <dt class="text-sm font-semibold text-foreground"><?= Html::e(Ui::t($qKey, '')) ?></dt>
                    <dd class="mt-2 text-sm leading-6 text-muted-foreground"><?= Html::e(Ui::t($aKey, '')) ?></dd>
                </div>
            <?php endforeach; ?>
        </dl>

        <div class="mt-10 rounded-2xl border border-border bg-card/60 p-5">
            <p class="text-sm leading-6 text-muted-foreground"><?= Html::e(Ui::t('page.license.files', '')) ?></p>
            <div class="mt-4 flex flex-wrap gap-3 font-mono text-xs">
                <?php foreach (['LICENSE', 'NOTICE', 'EULA.md', 'CLA.md', 'SUPPORT.md'] as $file) : ?>
                    <a class="rounded-lg border border-border/70 px-3 py-1.5 text-foreground transition-colors hover:border-primary/40"
                       href="https://github.com/paulmann/RAGRAF/blob/main/<?= Html::e($file) ?>"><?= Html::e($file) ?></a>
                <?php endforeach; ?>
            </div>
        </div>
    </div>
</section>
