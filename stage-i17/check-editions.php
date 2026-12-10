<?php

/**
 * check-editions.php — гейт страниц изданий и лицензии.
 *
 * Зачем. Страницы `/editions/` и `/license/` утверждают, что продаётся и на
 * каких условиях. Проверить их нечем: i18n-гейт смотрит только полноту
 * каталогов, php -l — только синтаксис, а расхождение с поставкой не видит
 * ни один из них. Измеренный дефект (26.10.2026): страницы называли Pro и
 * Enterprise двумя сборками («приватная сборка по профилю Pro») при том, что
 * поставка одна, а Pro — уровень лицензии внутри неё. Заметить это можно было
 * только чтением, то есть никак.
 *
 * Что проверяется (каждый пункт — отдельное наблюдение):
 *   1. страницы и каталоги локалей существуют и разбираются;
 *   2. во всех четырёх локалях есть непустые значения ключей, которые несут
 *      смысл «одна поставка / два уровня / переход без установки»;
 *   3. значения этих ключей действительно содержат это утверждение — гейт
 *      требует СМЫСЛ, а не наличие ключа: ключ с пустым или отвлечённым
 *      текстом проваливает проверку;
 *   4. ни одна строка страниц, каталогов и страницы оплаты не называет Pro
 *      отдельной сборкой или профилем — список запрещённых оборотов задан
 *      здесь явно, по локалям;
 *   5. `/editions/` и `/license/` есть в реестре страниц и в sitemap.xml для
 *      всех четырёх локалей: страница, которой нет в карте сайта, для поиска
 *      не существует;
 *   6. если рядом лежит дерево продукта (переменная окружения
 *      RAGRAF_PRODUCT_ROOT), числа возможностей на странице сверяются с
 *      `src/ragraf/edition_baseline.json` — иначе печатается честное
 *      «не проверено», а не зелёный результат.
 *
 * Границы, названные честно: число операций фасада и инструментов MCP гейт не
 * считает — он не разбирает код продукта; это делает чекер продукта
 * (`tools/Invoke-ProjectDoctrine.ps1`), а страница называет источник числа.
 *
 * Запуск: php tools/check-editions.php [--verbose]
 * Коды возврата: 0 — все наблюдения выполнились, 1 — есть провалы, 2 — ошибка стенда.
 *
 * Author:  Mikhail Deynekin
 * Site:    https://Deynekin.com
 * Email:   Mikhail@Deynekin.com
 *
 * @version 1.0.0 — первый гейт страниц издания (26.10.2026).
 */

declare(strict_types=1);

$root = dirname(__DIR__);
$verbose = in_array('--verbose', $argv, true);

$failures = [];
$examines = 0;
$passed = 0;

/**
 * Одно наблюдение: $ok — выполнено ли, $what — что именно проверялось.
 */
function observe(bool $ok, string $what, string $why = ''): void
{
    global $failures, $examines, $passed;
    $examines++;
    if ($ok) {
        $passed++;
        return;
    }
    $failures[] = $why === '' ? $what : $what . ' — ' . $why;
}

// ------------------------------------------------------------------
// 1. Файлы на месте и разбираются
// ------------------------------------------------------------------
$locales = ['ru_RU', 'en_US', 'de_DE', 'zh_CN'];
$catalogues = [];
foreach ($locales as $locale) {
    $file = $root . '/languages/site-' . $locale . '.php';
    if (!is_file($file)) {
        observe(false, 'каталог локали ' . $locale, 'нет файла ' . $file);
        continue;
    }
    $data = include $file;
    if (!is_array($data)) {
        observe(false, 'каталог локали ' . $locale, 'файл не вернул массив');
        continue;
    }
    $catalogues[$locale] = $data;
    observe(true, 'каталог локали ' . $locale);
}

$pages = [];
foreach (['src/Sections/Editions.php', 'src/Sections/LicensePage.php', 'public/index.php', 'public/sitemap.xml'] as $relative) {
    $file = $root . '/' . $relative;
    $exists = is_file($file);
    observe($exists, 'файл ' . $relative, $exists ? '' : 'файла нет');
    if ($exists) {
        $pages[$relative] = (string) file_get_contents($file);
    }
}

// ------------------------------------------------------------------
// 2–3. Смысловые ключи: наличие и содержание
// ------------------------------------------------------------------
// Каждая запись: ключ каталога => утверждение, которое обязано быть в тексте
// каждой локали. Образцы даны для языка этой локали, потому что перевод — это
// и есть то, что читает посетитель.
$claims = [
    'editions.lead' => [
        'ru_RU' => '/одн\p{Lu}?\S*\s+поставка|поставка одн|нет отдельн\p{Lu}?\S*\s+сборк|сборки под каждый уровень нет/iu',
        'en_US' => '/one closed delivery|there is no separate build/iu',
        'de_DE' => '/eine geschlossene lieferung|eigene build je stufe gibt es nicht/iu',
        'zh_CN' => '/闭源交付只有一个|没有按层级单独构建/iu',
    ],
    'editions.upgrade.p1' => [
        'ru_RU' => '/установка, обновление поставки и перенос данных не выполняются/iu',
        'en_US' => '/no installation, no delivery update and no data migration/iu',
        'de_DE' => '/keine installation, kein update der lieferung, keine datenmigration/iu',
        'zh_CN' => '/不执行安装、不更新交付、不迁移数据/iu',
    ],
    'editions.upgrade.p3' => [
        'ru_RU' => '/действует community/iu',
        'en_US' => '/community applies/iu',
        'de_DE' => '/es gilt community/iu',
        'zh_CN' => '/按 community 运行/iu',
    ],
    'editions.note.boundary' => [
        'ru_RU' => '/между уровнями pro и enterprise файлы не различаются/iu',
        'en_US' => '/between the pro and enterprise levels the files do not differ/iu',
        'de_DE' => '/zwischen den stufen pro und enterprise unterscheiden sich die dateien/iu',
        'zh_CN' => '/pro 与 enterprise 之间文件完全没有差别/iu',
    ],
    'license.tiers.text' => [
        'ru_RU' => '/платных уровней два: pro и enterprise/iu',
        'en_US' => '/there are two paid levels: pro and enterprise/iu',
        'de_DE' => '/zwei kostenpflichtige stufen: pro und enterprise/iu',
        'zh_CN' => '/付费层级有两个：pro 与 enterprise/iu',
    ],
    'license.a4' => [
        'ru_RU' => '/установка для этого не нужна/iu',
        'en_US' => '/no installation is needed/iu',
        'de_DE' => '/keine installation nötig/iu',
        'zh_CN' => '/不需要安装/iu',
    ],
];

foreach ($catalogues as $locale => $data) {
    foreach ($claims as $key => $patterns) {
        $full = 'ui.page.' . $key;
        $value = $data[$full] ?? null;
        if (!is_string($value) || trim($value) === '') {
            observe(false, $locale . ': ' . $key . ' заполнен', 'значения нет или оно пустое');
            continue;
        }
        observe(true, $locale . ': ' . $key . ' заполнен');
        $matches = preg_match($patterns[$locale] ?? '//u', $value) === 1;
        observe($matches, $locale . ': ' . $key . ' несёт утверждение', 'текст не содержит ожидаемого утверждения: ' . mb_substr($value, 0, 90));
    }
}

// ------------------------------------------------------------------
// 4. Запрещённые обороты: Pro как отдельная сборка
// ------------------------------------------------------------------
$forbidden = [
    'Приватная сборка', 'приватная сборка', 'по профилю Pro', 'по профилю Enterprise',
    'два пакета', 'пакет Pro', 'две сборки', 'отдельное издание Pro',
    'Private build', 'private build', 'Pro profile', 'Enterprise profile', 'two packages',
    'Private Build', 'Pro-Profil', 'Enterprise-Profil', 'zwei Pakete',
    '私有构建', '两个包', 'Pro 单独构建',
];

$haystacks = [];
foreach (['src/Sections/Editions.php', 'src/Sections/LicensePage.php'] as $relative) {
    if (isset($pages[$relative])) {
        $haystacks[$relative] = $pages[$relative];
    }
}
foreach ($catalogues as $locale => $data) {
    $relevant = [];
    foreach ($data as $key => $value) {
        if (!is_string($value)) {
            continue;
        }
        if (str_starts_with($key, 'ui.page.editions.') || str_starts_with($key, 'ui.page.license.') || str_starts_with($key, 'ui.page.buy.')) {
            $relevant[$key] = $value;
        }
    }
    $haystacks['каталог ' . $locale] = implode("\n", $relevant);
}

foreach ($haystacks as $where => $text) {
    $found = [];
    foreach ($forbidden as $phrase) {
        if (mb_stripos($text, $phrase) !== false) {
            $found[] = $phrase;
        }
    }
    observe($found === [], $where . ': Pro не назван отдельной сборкой', 'найдены обороты: ' . implode(', ', $found));
}

// Обратное требование: страница изданий обязана называть переход без
// установки в разметке, а не только в каталоге — иначе блок можно случайно
// убрать, и каталог продолжит утверждать то, чего на странице нет.
if (isset($pages['src/Sections/Editions.php'])) {
    $code = $pages['src/Sections/Editions.php'];
    observe(str_contains($code, "page.editions.upgrade.title"), 'страница изданий: блок перехода между уровнями');
    observe(str_contains($code, "upgrade.p2"), 'страница изданий: обратный переход назван');
}
if (isset($pages['src/Sections/LicensePage.php'])) {
    $code = $pages['src/Sections/LicensePage.php'];
    observe(str_contains($code, 'page.license.tiers.title'), 'страница лицензии: блок платных уровней');
    observe(str_contains($code, "'EULA.md'"), 'страница лицензии: EULA в списке источников');
}

// ------------------------------------------------------------------
// 5. Реестр страниц и карта сайта
// ------------------------------------------------------------------
if (isset($pages['public/index.php'])) {
    $index = $pages['public/index.php'];
    observe(str_contains($index, "slug: 'editions'") && str_contains($index, "path: '/editions/'"), 'реестр страниц: /editions/');
    observe(str_contains($index, "slug: 'license'") && str_contains($index, "path: '/license/'"), 'реестр страниц: /license/');
}

if (isset($pages['public/sitemap.xml'])) {
    $sitemap = $pages['public/sitemap.xml'];
    foreach (['editions', 'license'] as $path) {
        foreach ($locales as $locale) {
            $short = substr($locale, 0, 2);
            $url = 'https://ragraf.ru/' . $short . '/' . $path . '/';
            observe(str_contains($sitemap, '<loc>' . $url . '</loc>'), 'sitemap: ' . $url, 'адреса нет в карте сайта');
        }
    }
}

// ------------------------------------------------------------------
// 6. Сверка чисел с базовой линией продукта, если она рядом
// ------------------------------------------------------------------
$productRoot = getenv('RAGRAF_PRODUCT_ROOT') ?: '';
$baselinePath = $productRoot !== '' ? rtrim($productRoot, '/\\') . '/src/ragraf/edition_baseline.json' : '';
$productNote = 'не проверено: дерево продукта не задано (RAGRAF_PRODUCT_ROOT)';

if ($baselinePath !== '' && is_file($baselinePath)) {
    $baseline = json_decode((string) file_get_contents($baselinePath), true);
    if (!is_array($baseline) || !isset($baseline['features']) || !is_array($baseline['features'])) {
        observe(false, 'базовая линия продукта разобрана', 'edition_baseline.json не разобран');
    } else {
        $total = count($baseline['features']);
        $shipped = 0;
        $levels = ['community' => 0, 'pro' => 0, 'enterprise' => 0];
        foreach ($baseline['features'] as $feature) {
            $level = (string) ($feature['edition'] ?? '');
            $status = (string) ($feature['status'] ?? '');
            if ($status === 'shipped') {
                $shipped++;
                $levels[$level] = ($levels[$level] ?? 0) + 1;
            }
        }
        $editionsCode = $pages['src/Sections/Editions.php'] ?? '';
        observe(
            str_contains($editionsCode, (string) $shipped),
            'число написанных возможностей на странице совпадает с базовой линией',
            'в базовой линии ' . $shipped . ' написанных из ' . $total
        );
        $productNote = sprintf(
            'сверено с %s: возможностей %d, написано %d (pro %d, enterprise %d)',
            $baselinePath,
            $total,
            $shipped,
            $levels['pro'],
            $levels['enterprise']
        );
    }
}

// ------------------------------------------------------------------
// Итог
// ------------------------------------------------------------------
echo "editions gate\n";
echo 'осмотрено: ' . $examines . ", выполнено: " . $passed . ", провалов: " . count($failures) . "\n";
echo 'продукт: ' . $productNote . "\n";
if ($verbose) {
    foreach ($failures as $failure) {
        echo '  FAIL: ' . $failure . "\n";
    }
}
foreach ($failures as $failure) {
    echo 'FAIL: ' . $failure . "\n";
}
if ($examines === 0) {
    echo "FAIL: ни одного наблюдения — это ошибка стенда, а не успех\n";
    exit(2);
}
echo count($failures) === 0 ? "PASS: страницы называют одну поставку и два уровня лицензии\n" : "ПРОВАЛ: страницы расходятся с поставкой\n";
exit(count($failures) === 0 ? 0 : 1);
