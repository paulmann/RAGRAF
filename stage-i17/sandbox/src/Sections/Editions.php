<?php

/**
 * Editions section — the product line explained and compared in one place.
 *
 * What it answers, in this order: what the one closed delivery is, what each
 * licence level inside it opens, what you take on by choosing a level, and how
 * the move between levels works. The comparison is two tables, because two
 * different questions are being asked:
 *
 *   1. capabilities — what the product does, grouped by layer (index core,
 *      team and quality loop, organization);
 *   2. terms — what you accept: licence, delivery, how the right is proven,
 *      behaviour without a licence, support, seats.
 *
 * Honesty rules the markup and data enforce:
 *   - a cell says `yes` only where the capability belongs to that edition in
 *     the product baseline AND ships in the build;
 *   - `dev` means "declared in the baseline, no code in the build" — three rows
 *     are in that state today (secret broker, connectors, fleet) and the note
 *     under the table says so in words;
 *   - no price is printed anywhere: there is no public price list, so the page
 *     says "по договору" / "under an agreement" instead of inventing a number.
 *
 * Why every string is a literal Ui::t('…') call: the i18n gate
 * (tools/i18n-audit.php) collects keys from Ui::t call sites, and it is honest
 * about what it can see. Measured on 25.10.2026: its pattern is
 * `Ui::t\(\s*'([a-z0-9_]+)'`, so it collects only dot-free keys — every dotted
 * `page.*` key in the project counts as "unused". Literal calls make the data
 * readable and greppable, but they do not make the gate see dotted keys, and
 * this page does not pretend otherwise: the gate reports the same 191 unused
 * before and after adding these 86 messages.
 *
 * Numbers in the facts strip are the measured surface (tools/count_surface.py)
 * and the product baseline (src/ragraf/edition_baseline.json): 52 facade
 * operations, 59 MCP tools, 11 of 14 capabilities shipped, BSL change date of
 * four years. The live site is checked against the code, so a stale number here
 * is a defect, not a slogan.
 *
 * Icons come from Site\Components\Icon::MAP, which throws on an unknown name;
 * the signature is render(string $name, int $size, string $class).
 *
 * Expected scope variables:
 *   $locale Locale                — resolved request locale
 *   $site   array<string, mixed>  — content/site.php (commercial contact)
 *
 * Author:  Mikhail Deynekin
 * Site:    https://Deynekin.com
 * Email:   Mikhail@Deynekin.com
 *
 * @version 2.2.0 — one closed delivery, two licence levels (26.10.2026): Pro is
 *                  no longer described as a separate package, and the move
 *                  between levels (a new licence file, no installation) has its
 *                  own block. Capability numbers are unchanged and measured.
 *                  2.1.0 — page rebuilt as a product comparison (facts strip, edition
 *                  cards, capability matrix by layer, terms matrix, chooser,
 *                  release note). Every message is a literal Ui::t call, so
 *                  the file is greppable key by key.
 *                  2.0.0 — first comparison layout; keys were built by
 *                  concatenation, which hides them from grep as well.
 */

declare(strict_types=1);

use Site\Components\Icon;
use Site\Components\SectionTitle;
use Site\Support\Html;
use Site\Support\Locale;
use Site\Support\Ui;

/** @var Locale $locale */
/** @var array<string, mixed> $site */

$prefix = $locale->pathPrefix();

// Коммерческий канал: адрес берётся из данных сайта, а не выдумывается здесь.
$authorEmail = (string) ($site['project']['author']['email'] ?? '');
$requestHref = $authorEmail !== ''
    ? 'mailto:' . $authorEmail . '?subject=' . rawurlencode(
        Ui::t('page.editions.mail.subject', 'RAGRAF: обсудить уровень лицензии Pro или Enterprise')
    )
    : $prefix . '/license/';

/**
 * Полоса фактов: значение отдельно от подписи, потому что подпись переводится,
 * а число — измеренный факт и не переводится.
 *
 * @var list<array{value: string, label: string, note: string}>
 */
$facts = [
    [
        'value' => '52',
        'label' => Ui::t('page.editions.fact.ops', 'операции фасада'),
        'note' => Ui::t('page.editions.fact.ops.note', 'Измерено по коду: tools/count_surface.py'),
    ],
    [
        'value' => '59',
        'label' => Ui::t('page.editions.fact.tools', 'инструмента MCP'),
        'note' => Ui::t('page.editions.fact.tools.note', 'Один сервер, 21 подкоманда CLI'),
    ],
    [
        'value' => '11 / 14',
        'label' => Ui::t('page.editions.fact.caps', 'возможностей написано'),
        'note' => Ui::t('page.editions.fact.caps.note', 'Объявлено 14; три ждут кода и названы в таблице'),
    ],
    [
        'value' => '4',
        'label' => Ui::t('page.editions.fact.change', 'года до Apache-2.0'),
        'note' => Ui::t('page.editions.fact.change.note', 'BUSL 1.1: смена лицензии через 4 года после выпуска'),
    ],
];

/**
 * Издания: позиционирование, для кого, что даёт, чем подтверждается право.
 *
 * @var list<array{name: string, icon: string, accent: string, href: string, cta: string,
 *                 primary: bool, positioning: string, for_whom: string,
 *                 bullets: list<string>, licence: string}>
 */
$editions = [
    [
        'name' => 'Community',
        'icon' => 'globe',
        'accent' => 'text-primary',
        'href' => $prefix . '/#quickstart',
        'cta' => Ui::t('page.editions.card.cta.install', 'Установить Community'),
        'primary' => true,
        'positioning' => Ui::t(
            'page.editions.card.community.positioning',
            'Публичный продукт, бесплатный уровень: локальный индекс кода и документов — граф, векторы, схема из миграций и живых баз. Лицензионного файла нет.'
        ),
        'for_whom' => Ui::t(
            'page.editions.card.community.for_whom',
            'Один инженер или небольшая команда: нужен ответ «где это лежит и что затронет правка» без внешних сервисов.'
        ),
        'bullets' => [
            Ui::t('page.editions.card.community.b1', 'Поиск, символы, тела функций, документы; ссылки path:line в каждом ответе'),
            Ui::t('page.editions.card.community.b2', 'Граф кода: вызывающие, вызываемые, влияние правки, срез'),
            Ui::t('page.editions.card.community.b3', 'Схема из миграций и живых баз, журнал расхождений, реестр корпусов'),
        ],
        'licence' => Ui::t(
            'page.editions.card.community.licence',
            'BUSL 1.1: внутреннее использование разрешено, в том числе коммерческое; перепродажа как службы — нет'
        ),
    ],
    [
        'name' => 'Pro',
        'icon' => 'layers',
        'accent' => 'text-sky-500',
        'href' => $requestHref,
        'cta' => Ui::t('page.editions.card.cta.request', 'Запросить условия уровня'),
        'primary' => false,
        'positioning' => Ui::t(
            'page.editions.card.pro.positioning',
            'Уровень лицензии внутри той же закрытой поставки: то же ядро плюс общий индекс для нескольких машин и контур качества, который измеряет сам индекс. Отдельной сборки нет — уровень открывает подписанный файл лицензии.'
        ),
        'for_whom' => Ui::t(
            'page.editions.card.pro.for_whom',
            'Команда из нескольких человек и несколько корпусов; нужен один индекс на всех и проверяемое качество выдачи.'
        ),
        'bullets' => [
            Ui::t('page.editions.card.pro.b1', 'Общий индекс: публикация корпуса для чтения по сети и допуск клиентов'),
            Ui::t('page.editions.card.pro.b2', 'Контур качества: набор проверок и разбор расхождений между прогонами'),
            Ui::t('page.editions.card.pro.b3', 'Три возможности объявлены заранее и кода не имеют: брокер секретов, коннекторы, управление парком'),
        ],
        'licence' => Ui::t(
            'page.editions.card.pro.licence',
            'EULA и подписанный файл лицензии уровня Pro (Ed25519): проверка локальная, сеть не нужна'
        ),
    ],
    [
        'name' => 'Enterprise',
        'icon' => 'shield-check',
        'accent' => 'text-violet-500',
        'href' => $requestHref,
        'cta' => Ui::t('page.editions.card.cta.request', 'Запросить условия уровня'),
        'primary' => false,
        'positioning' => Ui::t(
            'page.editions.card.enterprise.positioning',
            'Уровень лицензии Enterprise в той же поставке: всё из Pro плюс контур организации — вход через ваш OIDC, выгрузка журналов в SIEM, офлайн-лицензия и аттестация поставки. Файлы те же, что у Pro.'
        ),
        'for_whom' => Ui::t(
            'page.editions.card.enterprise.for_whom',
            'Организация с требованиями к доступу и отчётности: согласование через свой провайдер, аудит, закрытый контур без сети.'
        ),
        'bullets' => [
            Ui::t('page.editions.card.enterprise.b1', 'Единый вход OIDC (authorization code + PKCE) и отображение групп'),
            Ui::t('page.editions.card.enterprise.b2', 'Выгрузка журналов доступа и аудита хранилища секретов во внешнюю SIEM'),
            Ui::t('page.editions.card.enterprise.b3', 'Офлайн-лицензия и подписанный набор доказательств для внешнего аудита'),
        ],
        'licence' => Ui::t(
            'page.editions.card.enterprise.licence',
            'Тот же файл лицензии, уровень Enterprise; офлайн-лицензия для контура без сети'
        ),
    ],
];

/**
 * Матрица возможностей по слоям. Статусы: yes — входит и написано; no — не
 * входит; dev — объявлено, кода нет.
 *
 * @var list<array{title: string, rows: list<array{0: string, 1: string, 2: string, 3: string}>}>
 */
$layers = [
    [
        'title' => Ui::t('page.editions.layer.core', 'Ядро индекса — есть на всех уровнях'),
        'rows' => [
            [Ui::t('page.editions.row.search', 'Поиск и чтение — векторный и лексический поиск, символы, тела функций, документы'), 'yes', 'yes', 'yes'],
            [Ui::t('page.editions.row.graph', 'Граф кода — вызывающие, вызываемые, влияние правки, срез, карта репозитория'), 'yes', 'yes', 'yes'],
            [Ui::t('page.editions.row.schema', 'Схема и права — таблицы, чтение и запись, политика доступа, маршруты, классы'), 'yes', 'yes', 'yes'],
            [Ui::t('page.editions.row.db_live', 'Живые базы — структура, таблицы, связи, примеры строк, расхождение'), 'yes', 'yes', 'yes'],
            [Ui::t('page.editions.row.audit', 'Состояние и доверие — ревизия, реестр, журнал расхождений, свежесть, заметки'), 'yes', 'yes', 'yes'],
        ],
    ],
    [
        'title' => Ui::t('page.editions.layer.team', 'Команда и качество — уровни Pro и Enterprise'),
        'rows' => [
            [Ui::t('page.editions.row.shared_index', 'Общий индекс команды — публикация корпуса для чтения по сети'), 'no', 'yes', 'yes'],
            [Ui::t('page.editions.row.quality', 'Контур качества — проверки индекса и разбор расхождений прогонов'), 'no', 'yes', 'yes'],
            [Ui::t('page.editions.row.secret_broker', 'Брокер секретов — выдача доступа по запросу и плановая смена'), 'no', 'dev', 'dev'],
            [Ui::t('page.editions.row.connectors', 'Коннекторы — запуск обращений к внешним системам по контракту'), 'no', 'dev', 'dev'],
            [Ui::t('page.editions.row.fleet', 'Парк установок — состояние и применение настроек на многих машинах'), 'no', 'dev', 'dev'],
        ],
    ],
    [
        'title' => Ui::t('page.editions.layer.org', 'Организация — только уровень Enterprise'),
        'rows' => [
            [Ui::t('page.editions.row.sso', 'Единый вход — OIDC authorization code + PKCE, группы внешнего провайдера'), 'no', 'no', 'yes'],
            [Ui::t('page.editions.row.siem', 'Выгрузка в SIEM — журналы доступа и аудита хранилища секретов'), 'no', 'no', 'yes'],
            [Ui::t('page.editions.row.offline', 'Офлайн-лицензия — работа в контуре без выхода в сеть'), 'no', 'no', 'yes'],
            [Ui::t('page.editions.row.attest', 'Аттестация — подписанный набор доказательств для внешнего аудита'), 'no', 'no', 'yes'],
        ],
    ],
];

/**
 * Условия: то, что берёт на себя лицензиат. Три ячейки — три издания.
 *
 * @var list<array{0: string, 1: list<string>}>
 */
$terms = [
    [
        Ui::t('page.editions.terms.licence', 'Лицензия'),
        [
            Ui::t('page.editions.terms.licence.c', 'BUSL 1.1 с дополнительным разрешением: любое использование внутри организации и в коммерческой работе'),
            Ui::t('page.editions.terms.licence.p', 'EULA'),
            Ui::t('page.editions.terms.licence.e', 'EULA'),
        ],
    ],
    [
        Ui::t('page.editions.terms.delivery', 'Как получить'),
        [
            Ui::t('page.editions.terms.delivery.c', 'Публичный репозиторий и install.ps1; метки выпусков'),
            Ui::t('page.editions.terms.delivery.p', 'Та же закрытая поставка; уровень задаёт файл лицензии Pro'),
            Ui::t('page.editions.terms.delivery.e', 'Та же закрытая поставка; уровень задаёт файл лицензии Enterprise'),
        ],
    ],
    [
        Ui::t('page.editions.terms.check', 'Как подтверждается право'),
        [
            Ui::t('page.editions.terms.check.c', 'Не требуется: лицензионного файла нет'),
            Ui::t('page.editions.terms.check.p', 'Подписанный файл (Ed25519), проверка локальная, сеть не нужна'),
            Ui::t('page.editions.terms.check.e', 'Файл уровня Enterprise плюс офлайн-лицензия для закрытого контура'),
        ],
    ],
    [
        Ui::t('page.editions.terms.expiry', 'Без лицензии и по истечении срока'),
        [
            Ui::t('page.editions.terms.expiry.c', 'Не применимо'),
            Ui::t('page.editions.terms.expiry.p', 'Действует Community: данные и индекс остаются, доступ не блокируется'),
            Ui::t('page.editions.terms.expiry.e', 'Действует Community: данные и индекс остаются, доступ не блокируется'),
        ],
    ],
    [
        Ui::t('page.editions.terms.support', 'Поддержка'),
        [
            Ui::t('page.editions.terms.support.c', 'Сообществом: обращения в трекер проекта'),
            Ui::t('page.editions.terms.support.p', 'По договору с правообладателем'),
            Ui::t('page.editions.terms.support.e', 'По договору поддержки, включая сроки реакции'),
        ],
    ],
    [
        Ui::t('page.editions.terms.seats', 'Рабочие места'),
        [
            Ui::t('page.editions.terms.seats.c', 'Без ограничения мест'),
            Ui::t('page.editions.terms.seats.p', 'В объёме приобретённых мест'),
            Ui::t('page.editions.terms.seats.e', 'В объёме приобретённых мест'),
        ],
    ],
];

/**
 * «Как выбрать»: три ситуации, а не три рекламных обещания.
 *
 * @var list<array{0: string, 1: string, 2: string}>
 */
$choose = [
    [
        Ui::t('page.editions.choose.c1.title', 'Один проект, один инженер'),
        Ui::t('page.editions.choose.c1.text', 'Берите Community. Платные возможности не понадобятся, пока не появится второй корпус или второй человек.'),
        'terminal',
    ],
    [
        Ui::t('page.editions.choose.c2.title', 'Команда и несколько корпусов'),
        Ui::t('page.editions.choose.c2.text', 'Нужен уровень Pro: общий индекс вместо копии у каждого и контур качества, чтобы видеть деградацию выдачи до того, как её заметит человек.'),
        'network',
    ],
    [
        Ui::t('page.editions.choose.c3.title', 'Требования к доступу и отчётности'),
        Ui::t('page.editions.choose.c3.text', 'Нужен уровень Enterprise: вход через свой OIDC, выгрузка журналов в SIEM, аттестация поставки и работа в контуре без сети.'),
        'shield-check',
    ],
];

/** @var list<string> $release */
$release = [
    Ui::t('page.editions.release.b1', 'Закрытая поставка одна: Pro и Enterprise — уровни лицензии внутри неё, отдельной сборки под Pro нет'),
    Ui::t('page.editions.release.b2', 'Переход Pro → Enterprise — новый файл лицензии: установка не выполняется'),
    Ui::t('page.editions.release.b3', 'Единый инвентарь прав (enterprise/inventory.toml): поле edition называет уровень лицензии, а не пакет'),
];

/**
 * «Переход между уровнями»: три факта, которые решают покупку уровня и которые
 * нельзя понять из таблицы возможностей.
 *
 * @var list<string> $upgrade
 */
$upgrade = [
    Ui::t(
        'page.editions.upgrade.p1',
        'Pro → Enterprise: лицензиар выдаёт файл уровня Enterprise, и открываются OIDC, SIEM, офлайн-лицензия и аттестация. Установка, обновление поставки и перенос данных не выполняются — файлы те же.'
    ),
    Ui::t(
        'page.editions.upgrade.p2',
        'Enterprise → Pro при продлении на меньший уровень: выдаётся файл уровня Pro, возможности уровня Enterprise закрываются, индекс, журналы и настройки остаются на месте.'
    ),
    Ui::t(
        'page.editions.upgrade.p3',
        'Срок истёк или файла лицензии нет: действует Community — данные и индекс остаются, платные операции отказывают с названной причиной.'
    ),
];

$badge = static function (string $status): string {
    [$text, $class] = match ($status) {
        'yes' => [
            Ui::t('page.editions.status.yes', 'входит'),
            'border-primary/40 bg-primary/10 text-primary',
        ],
        'dev' => [
            Ui::t('page.editions.status.dev', 'объявлено, кода нет'),
            'border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400',
        ],
        default => [
            Ui::t('page.editions.status.no', 'не входит'),
            'border-border/70 bg-background/40 text-muted-foreground',
        ],
    };

    return '<span class="inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium '
        . $class . '">' . Html::e($text) . '</span>';
};

// --- карточки изданий -------------------------------------------------------
$cards = '';
foreach ($editions as $edition) {
    $bullets = '';
    foreach ($edition['bullets'] as $bullet) {
        $bullets .= '<li class="flex items-start gap-2">'
            . '<span class="mt-0.5 shrink-0 ' . Html::e($edition['accent']) . '" aria-hidden="true">'
            . Icon::render('check', 14) . '</span>'
            . '<span>' . Html::e($bullet) . '</span>'
            . '</li>';
    }

    $ctaClass = $edition['primary']
        ? 'bg-primary text-primary-foreground hover:opacity-90'
        : 'border border-border text-foreground hover:border-primary/40';

    $cards .= '<article class="flex flex-col rounded-2xl border border-border bg-card/60 p-6">'
        . '<div class="flex items-center gap-2">'
        . '<span class="' . Html::e($edition['accent']) . '" aria-hidden="true">'
        . Icon::render($edition['icon'], 18) . '</span>'
        . '<h3 class="text-lg font-semibold tracking-tight text-foreground">'
        . Html::e($edition['name']) . '</h3>'
        . '</div>'
        . '<p class="mt-3 text-sm leading-6 text-foreground">' . Html::e($edition['positioning']) . '</p>'
        . '<p class="mt-3 text-xs font-medium uppercase tracking-wide text-muted-foreground">'
        . Html::e(Ui::t('page.editions.card.for_whom', 'Для кого')) . '</p>'
        . '<p class="mt-1 text-sm leading-6 text-muted-foreground">' . Html::e($edition['for_whom']) . '</p>'
        . '<ul class="mt-4 space-y-2 text-sm leading-6 text-muted-foreground">' . $bullets . '</ul>'
        . '<p class="mt-4 flex items-start gap-2 rounded-xl border border-border/70 bg-background/40 px-3 py-2 text-xs leading-5 text-muted-foreground">'
        . '<span class="mt-0.5 shrink-0 text-foreground" aria-hidden="true">' . Icon::render('file-code', 13) . '</span>'
        . '<span>' . Html::e($edition['licence']) . '</span>'
        . '</p>'
        . '<a href="' . Html::e($edition['href']) . '" class="mt-5 inline-flex items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-colors ' . $ctaClass . '">'
        . Icon::render($edition['primary'] ? 'zap' : 'arrow-up-right', 15)
        . Html::e($edition['cta'])
        . '</a>'
        . '</article>';
}

// --- матрица возможностей ---------------------------------------------------
$matrix = '';
foreach ($layers as $layer) {
    $matrix .= '<tbody><tr class="bg-card/40">'
        . '<th colspan="4" scope="colgroup" class="px-4 py-2.5 text-left text-xs font-semibold uppercase tracking-wide text-foreground">'
        . Html::e($layer['title']) . '</th></tr></tbody>';

    $body = '';
    foreach ($layer['rows'] as [$label, $c, $p, $e]) {
        $body .= '<tr class="border-t border-border/60">'
            . '<th scope="row" class="px-4 py-3 text-left align-top text-sm font-normal text-muted-foreground">'
            . Html::e($label) . '</th>'
            . '<td class="px-2 py-3 text-center align-top">' . $badge($c) . '</td>'
            . '<td class="px-2 py-3 text-center align-top">' . $badge($p) . '</td>'
            . '<td class="px-2 py-3 text-center align-top">' . $badge($e) . '</td>'
            . '</tr>';
    }
    $matrix .= '<tbody>' . $body . '</tbody>';
}

// --- таблица условий -------------------------------------------------------
$termsRows = '';
foreach ($terms as [$label, $cells]) {
    $row = '<th scope="row" class="px-4 py-3 text-left align-top text-sm font-medium text-foreground">'
        . Html::e($label) . '</th>';
    foreach ($cells as $cell) {
        $row .= '<td class="px-4 py-3 align-top text-sm leading-6 text-muted-foreground">'
            . Html::e($cell) . '</td>';
    }
    $termsRows .= '<tr class="border-t border-border/60">' . $row . '</tr>';
}

$chooseCards = '';
foreach ($choose as [$title, $text, $icon]) {
    $chooseCards .= '<div class="rounded-2xl border border-border bg-card/60 p-5">'
        . '<div class="flex items-center gap-2 text-foreground">'
        . '<span class="text-primary" aria-hidden="true">' . Icon::render($icon, 16) . '</span>'
        . '<h3 class="text-sm font-semibold">' . Html::e($title) . '</h3>'
        . '</div>'
        . '<p class="mt-2 text-sm leading-6 text-muted-foreground">' . Html::e($text) . '</p>'
        . '</div>';
}

$releaseItems = '';
foreach ($release as $item) {
    $releaseItems .= '<li class="flex items-start gap-2">'
        . '<span class="mt-1 shrink-0 text-primary" aria-hidden="true">' . Icon::render('arrow-right', 13) . '</span>'
        . '<span>' . Html::e($item) . '</span></li>';
}
?>
<section id="editions" class="relative scroll-mt-24 border-t border-border/60 py-20 sm:py-24 lg:py-28" aria-labelledby="editions-title">
    <div class="mx-auto w-full max-w-6xl px-4 sm:px-6 lg:px-8">
        <?= SectionTitle::render(
            Ui::t('page.editions.eyebrow', 'Издания и уровни лицензии'),
            Ui::t('page.editions.title', 'Одна поставка, два уровня лицензии'),
            Ui::t('page.editions.lead', ''),
        ) ?>

        <dl class="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <?php foreach ($facts as $fact) : ?>
                <div class="rounded-2xl border border-border bg-card/60 p-5">
                    <dt class="font-mono text-2xl font-semibold tracking-tight text-primary"><?= Html::e($fact['value']) ?></dt>
                    <dd class="mt-1 text-sm font-medium text-foreground"><?= Html::e($fact['label']) ?></dd>
                    <dd class="mt-1 text-xs leading-5 text-muted-foreground"><?= Html::e($fact['note']) ?></dd>
                </div>
            <?php endforeach; ?>
        </dl>

        <div class="mt-12 grid gap-4 lg:grid-cols-3">
            <?= $cards ?>
        </div>

        <div class="mt-8 rounded-2xl border border-border bg-card/60 p-6">
            <p class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                <?= Html::e(Ui::t('page.editions.upgrade.title', 'Переход между уровнями')) ?>
            </p>
            <p class="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                <?= Html::e(Ui::t('page.editions.upgrade.lead', '')) ?>
            </p>
            <ul class="mt-4 space-y-2 text-sm leading-6 text-muted-foreground">
                <?php foreach ($upgrade as $item) : ?>
                    <li class="flex items-start gap-2">
                        <span class="mt-1 shrink-0 text-primary" aria-hidden="true"><?= Icon::render('arrow-right', 13) ?></span>
                        <span><?= Html::e($item) ?></span>
                    </li>
                <?php endforeach; ?>
            </ul>
        </div>

        <h3 class="mt-16 text-lg font-semibold tracking-tight text-foreground">
            <?= Html::e(Ui::t('page.editions.matrix.title', 'Сравнение возможностей')) ?>
        </h3>
        <p class="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
            <?= Html::e(Ui::t('page.editions.matrix.lead', '')) ?>
        </p>

        <div class="mt-6 overflow-x-auto rounded-2xl border border-border">
            <table class="min-w-full border-collapse text-sm">
                <caption class="sr-only"><?= Html::e(Ui::t('page.editions.caption', 'Возможности по уровням лицензии')) ?></caption>
                <thead>
                    <tr class="bg-card/70 text-xs uppercase tracking-wide text-muted-foreground">
                        <th scope="col" class="px-4 py-3 text-left font-semibold"><?= Html::e(Ui::t('page.editions.col.capability', 'Возможность')) ?></th>
                        <th scope="col" class="px-2 py-3 text-center font-semibold">Community</th>
                        <th scope="col" class="px-2 py-3 text-center font-semibold">Pro</th>
                        <th scope="col" class="px-2 py-3 text-center font-semibold">Enterprise</th>
                    </tr>
                </thead>
                <?= $matrix ?>
            </table>
        </div>

        <ul class="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-xs text-muted-foreground">
            <li class="flex items-center gap-2"><?= $badge('yes') ?><?= Html::e(Ui::t('page.editions.legend.yes', 'написано и открывается этим изданием')) ?></li>
            <li class="flex items-center gap-2"><?= $badge('no') ?><?= Html::e(Ui::t('page.editions.legend.no', 'не входит в это издание')) ?></li>
            <li class="flex items-center gap-2"><?= $badge('dev') ?><?= Html::e(Ui::t('page.editions.legend.dev', 'объявлено заранее: в сборке этого издания такого кода нет')) ?></li>
        </ul>

        <h3 class="mt-16 text-lg font-semibold tracking-tight text-foreground">
            <?= Html::e(Ui::t('page.editions.terms.title', 'Сравнение условий')) ?>
        </h3>
        <p class="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
            <?= Html::e(Ui::t('page.editions.terms.lead', '')) ?>
        </p>

        <div class="mt-6 overflow-x-auto rounded-2xl border border-border">
            <table class="min-w-full border-collapse text-sm">
                <caption class="sr-only"><?= Html::e(Ui::t('page.editions.terms.caption', 'Условия по уровням лицензии')) ?></caption>
                <thead>
                    <tr class="bg-card/70 text-xs uppercase tracking-wide text-muted-foreground">
                        <th scope="col" class="px-4 py-3 text-left font-semibold"><?= Html::e(Ui::t('page.editions.terms.col', 'Условие')) ?></th>
                        <th scope="col" class="px-4 py-3 text-left font-semibold">Community</th>
                        <th scope="col" class="px-4 py-3 text-left font-semibold">Pro</th>
                        <th scope="col" class="px-4 py-3 text-left font-semibold">Enterprise</th>
                    </tr>
                </thead>
                <tbody><?= $termsRows ?></tbody>
            </table>
        </div>

        <h3 class="mt-16 text-lg font-semibold tracking-tight text-foreground">
            <?= Html::e(Ui::t('page.editions.choose.title', 'Какой уровень брать')) ?>
        </h3>
        <div class="mt-6 grid gap-4 sm:grid-cols-3"><?= $chooseCards ?></div>

        <div class="mt-12 grid gap-4 lg:grid-cols-[1.4fr_1fr]">
            <div class="rounded-2xl border border-border bg-card/60 p-6">
                <p class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    <?= Html::e(Ui::t('page.editions.note.title', 'Как читать эту таблицу')) ?>
                </p>
                <p class="mt-3 text-sm leading-6 text-muted-foreground">
                    <?= Html::e(Ui::t('page.editions.note.status', '')) ?>
                </p>
                <p class="mt-3 text-sm leading-6 text-muted-foreground">
                    <?= Html::e(Ui::t('page.editions.note.free', '')) ?>
                </p>
                <p class="mt-3 text-sm leading-6 text-muted-foreground">
                    <?= Html::e(Ui::t('page.editions.note.boundary', '')) ?>
                </p>
            </div>

            <div class="rounded-2xl border border-border bg-card/60 p-6">
                <p class="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    <?= Html::e(Ui::t('page.editions.release.title', 'Что нового в 0.3.1')) ?>
                </p>
                <ul class="mt-3 space-y-2 text-sm leading-6 text-muted-foreground"><?= $releaseItems ?></ul>
                <a href="https://github.com/paulmann/RAGRAF/releases/tag/v0.3.1"
                   class="mt-4 inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline">
                    <?= Html::e(Ui::t('page.editions.release.link', 'Заметки о выпуске')) ?>
                    <?= Icon::render('arrow-up-right', 14) ?>
                </a>
            </div>
        </div>

        <div class="mt-8 flex flex-wrap items-center gap-3">
            <a href="<?= Html::e($prefix . '/license/') ?>"
               class="inline-flex items-center gap-2 rounded-xl border border-border px-4 py-2.5 text-sm font-medium text-foreground transition-colors hover:border-primary/40">
                <?= Icon::render('book-open', 16, 'text-primary') ?>
                <?= Html::e(Ui::t('page.editions.cta.license', 'Что можно и чего нельзя')) ?>
            </a>
            <a href="<?= Html::e($prefix . '/') ?>#quickstart"
               class="inline-flex items-center gap-2 rounded-xl bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground transition-opacity hover:opacity-90">
                <?= Icon::render('zap', 16) ?>
                <?= Html::e(Ui::t('page.editions.cta.install', 'Установить Community')) ?>
            </a>
            <?php if ($authorEmail !== '') : ?>
                <a href="<?= Html::e($requestHref) ?>"
                   class="inline-flex items-center gap-2 rounded-xl border border-border px-4 py-2.5 text-sm font-medium text-foreground transition-colors hover:border-primary/40">
                    <?= Icon::render('arrow-up-right', 16, 'text-primary') ?>
                    <?= Html::e(Ui::t('page.editions.cta.request', 'Запросить Pro или Enterprise')) ?>
                </a>
            <?php endif; ?>
        </div>
    </div>
</section>
