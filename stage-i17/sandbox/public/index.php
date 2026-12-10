<?php

/**
 * RAGRAF site — front controller.
 *
 * Responsibilities:
 *  - strict error handling (every warning becomes an ErrorException);
 *  - security headers (CSP without unsafe-inline, nosniff, frame deny…);
 *  - PSR-4 autoloading via Composer when present, with a built-in
 *    fallback autoloader so the site runs with zero dependencies;
 *  - locale negotiation and routing (/ → detect → 302 /{locale}/;
 *    /{locale}/ → render; unknown → real 404);
 *  - content loading from content/{locale}/*.php (single source of texts);
 *  - rendering the single-page document through Site\Layout\Layout.
 *
 * Run locally:  php -S localhost:8080 -t public public/index.php
 * Production:   point the vhost docroot at public/ (see .htaccess / README).
 *
 * Author:  Mikhail Deynekin
 * Site:    https://Deynekin.com
 * Email:   Mikhail@Deynekin.com
 *
 * @version 1.4.0 — integration setup guides: /integrations/{autoclaw,
 *                  sagaai,harness}/ routes with localized titles.
 *                  1.3.0 — multi-page registry (wiki, panel, integrations,
 *                  design), trailing-slash normalization, en locale.
 *                  1.2.0 — HTML.PHP i18n: engine bootstrap (lib/html.php),
 *                  single content structures resolved through catalogues
 *                  (Site\Support\Content), negotiation delegated to the
 *                  engine's q-aware Accept-Language parser.
 */

declare(strict_types=1);

// ---------------------------------------------------------------------
// Built-in server helper: serve existing STATIC files directly.
// Never `return false` for .php paths: the built-in server would execute
// this router a second time and redeclare its functions (verified bug).
// (No-op under Apache/nginx — they never route real files here.)
// ---------------------------------------------------------------------
if (PHP_SAPI === 'cli-server') {
    $requestedPath = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?: '/';
    $requestedFile = __DIR__ . rawurldecode($requestedPath);
    if (
        $requestedPath !== '/'
        && !str_ends_with($requestedPath, '.php')
        && is_file($requestedFile)
    ) {
        return false;
    }
}

// ---------------------------------------------------------------------
// Error handling: fail loudly in debug, render a clean 500 otherwise.
// ---------------------------------------------------------------------
$debug = getenv('APP_DEBUG') === '1';
ini_set('display_errors', $debug ? '1' : '0');
ini_set('log_errors', '1');
error_reporting(E_ALL);

set_error_handler(static function (int $severity, string $message, string $file, int $line): bool {
    // Respect the error_reporting level (e.g. @-suppressed deprecations).
    if ((error_reporting() & $severity) === 0) {
        return false;
    }
    throw new ErrorException($message, 0, $severity, $file, $line);
});

// ---------------------------------------------------------------------
// Autoloading: Composer when installed, otherwise the built-in PSR-4 map.
// ---------------------------------------------------------------------
$root = dirname(__DIR__);
$composer = $root . '/vendor/autoload.php';
if (is_file($composer)) {
    require $composer;
} else {
    spl_autoload_register(static function (string $class) use ($root): void {
        $prefix = 'Site\\';
        if (!str_starts_with($class, $prefix)) {
            return;
        }
        $relative = substr($class, strlen($prefix));
        $file = $root . '/src/' . str_replace('\\', '/', $relative) . '.php';
        if (is_file($file)) {
            require $file;
        }
    });
}

use Site\Layout\Layout;
use Site\Layout\Page;
use Site\Support\Asset;
use Site\Support\Content;
use Site\Support\I18n;
use Site\Support\Locale;
use Site\Support\Ui;

/**
 * Load one content STRUCTURE and resolve its @i18n markers through the
 * booted HTML.PHP engine. A missing/broken content file is fatal — the
 * site must never render half-empty. Missing translations degrade through
 * the engine's fallback chain (locale → ru) and surface as visible keys,
 * which tools/i18n-audit.php catches in CI before that ever ships.
 *
 * @return array<string, mixed>
 *
 * @version 1.2.0 — single structure + catalogue resolution (was: per-locale
 *                  files).
 */
if (!function_exists('ragraf_content')) {
    function ragraf_content(string $name, string $root): array
    {
        $file = $root . '/content/' . $name . '.php';
        if (!is_file($file)) {
            throw new RuntimeException("Content file not found: {$file}");
        }
        $data = require $file;
        if (!is_array($data)) {
            throw new RuntimeException("Content file must return an array: {$file}");
        }

        return Content::resolve($data);
    }
}

/**
 * Emit the security header set. The CSP carries no unsafe-inline: the
 * theme initializer and the app bundle are external files, and the only
 * inline <script> is the JSON-LD data block, which browsers never execute.
 *
 * @version 1.0.1 Declaration guarded (see ragraf_content note).
 */
if (!function_exists('ragraf_security_headers')) {
    function ragraf_security_headers(bool $https): void
    {
        $csp = implode('; ', [
            "default-src 'self'",
            "script-src 'self'",
            // The interactive panel demo sizes bars from data via element.style
            // (CSSOM edits are not covered by nonces or hashes). Only styles are
            // relaxed; script-src stays 'self' and every output is escaped.
            "style-src 'self' 'unsafe-inline'",
            "img-src 'self' data:",
            "font-src 'self'",
            "connect-src 'self'",
            "object-src 'none'",
            "frame-ancestors 'none'",
            "base-uri 'self'",
            "form-action 'none'",
        ]);

        header('Content-Type: text/html; charset=utf-8');
        header('X-Content-Type-Options: nosniff');
        header('X-Frame-Options: DENY');
        header('Referrer-Policy: strict-origin-when-cross-origin');
        header('Permissions-Policy: camera=(), microphone=(), geolocation=(), interest-cohort=()');
        header('Cross-Origin-Opener-Policy: same-origin');
        header('Cross-Origin-Resource-Policy: same-origin');
        header("Content-Security-Policy: {$csp}");
        header('Vary: Accept-Language');
        if ($https) {
            header('Strict-Transport-Security: max-age=31536000; includeSubDomains');
        }
        header_remove('X-Powered-By');
    }
}

/**
 * Persist the visitor's language choice for the next root visit.
 * One year, SameSite=Lax, Secure under HTTPS. No sensitive data —
 * the cookie only stores a two-letter locale code.
 *
 * @version 1.0.0
 */
if (!function_exists('ragraf_remember_locale')) {
    function ragraf_remember_locale(Locale $locale, bool $https): void
    {
        if (headers_sent()) {
            return;
        }
        setcookie(Locale::COOKIE, $locale->value, [
            'expires' => time() + 31_536_000,
            'path' => '/',
            'secure' => $https,
            'httponly' => false,   // readable by design: not a secret
            'samesite' => 'Lax',
        ]);
    }
}

/**
 * Standalone localized error page (no layout, no content files — it must
 * render even when those are broken).
 *
 * @param array{title: string, text?: string, home?: string} $strings
 *
 * @version 1.1.0 — localized via Locale::*Strings().
 */
if (!function_exists('ragraf_error_page')) {
    function ragraf_error_page(int $status, Locale $locale, array $strings, bool $debugTrace = false, ?Throwable $e = null): never
    {
        http_response_code($status);
        header('Content-Type: text/html; charset=utf-8');
        header('X-Content-Type-Options: nosniff');
        header('X-Frame-Options: DENY');
        header('X-Robots-Tag: noindex');

        $title = htmlspecialchars($strings['title'], ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
        $heading = $status === 404
            ? htmlspecialchars($strings['title'], ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8')
            : htmlspecialchars($strings['title'], ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
        $text = htmlspecialchars((string) ($strings['text'] ?? ''), ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
        $home = htmlspecialchars((string) ($strings['home'] ?? '→'), ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
        $homeHref = $locale->homePath();

        echo '<!doctype html><html lang="' . $locale->htmlLang() . '" class="dark">'
            . '<head><meta charset="utf-8">'
            . '<meta name="viewport" content="width=device-width, initial-scale=1">'
            . '<meta name="robots" content="noindex">'
            . '<title>' . $title . '</title></head>'
            . '<body style="margin:0;min-height:100vh;display:grid;place-items:center;background:#09090b;color:#fafafa;'
            . 'font:16px/1.6 system-ui,sans-serif;text-align:center;padding:24px">'
            . '<main>';
        if ($status === 404) {
            echo '<p style="font:700 64px/1 ui-monospace,monospace;color:#34d399;margin:0">404</p>'
                . '<h1 style="font-size:22px;margin:12px 0 8px">' . $heading . '</h1>'
                . '<p style="color:#a1a1aa;margin:0 0 20px">' . $text . '</p>'
                . '<a href="' . $homeHref . '" style="display:inline-block;background:#10b981;color:#052e22;'
                . 'font-weight:600;padding:12px 22px;border-radius:10px;text-decoration:none">' . $home . '</a>';
        } else {
            echo '<h1 style="font-size:24px;margin:0 0 8px">' . $heading . '</h1>'
                . '<p style="color:#a1a1aa;margin:0 0 16px">' . $text . '</p>'
                . '<p style="margin:0"><a style="color:#34d399" '
                . 'href="https://github.com/paulmann/RAGRAF/issues">GitHub Issues</a> · '
                . '<a style="color:#34d399" href="' . $homeHref . '">' . $home . '</a></p>';
        }
        if ($debugTrace && $e !== null) {
            echo '<pre style="margin-top:24px;padding:16px;font:12px/1.5 ui-monospace,monospace;white-space:pre-wrap;'
                . 'color:#f87171;text-align:left;max-width:90vw;overflow:auto">'
                . htmlspecialchars((string) $e, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8')
                . '</pre>';
        }
        echo '</main></body></html>';
        exit;
    }
}

// ---------------------------------------------------------------------
// Routing + render
// ---------------------------------------------------------------------
$locale = Locale::DEFAULT;   // earliest guess; refined below (used by the 500 handler)

try {
    Asset::init(__DIR__);

    // HTML.PHP engine library — loaded BEFORE negotiation so Locale::detect()
    // can delegate Accept-Language parsing to the engine (q-aware, zh-TW
    // folding). A missing library is fatal by design: catalogues are the
    // content source; without them the site has nothing to say.
    I18n::loadLibrary($root . '/lib/html.php');

    $https = (($_SERVER['HTTPS'] ?? '') === 'on')
        || (($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https');

    $path = parse_url($_SERVER['REQUEST_URI'] ?? '/', PHP_URL_PATH) ?: '/';
    $path = rawurldecode($path);

    // -----------------------------------------------------------------
    // 0. Платёжные маршруты. Отвечают ДО выбора локали и без шаблонов:
    //    вебхук, который рендерит HTML, — это вебхук, который ломается.
    // -----------------------------------------------------------------
    if (str_starts_with($path, '/api/')) {
        if (\Site\Payments\Http::dispatch($path, $root)) {
            exit;
        }
        http_response_code(404);
        header('Content-Type: application/json; charset=utf-8');
        header('Cache-Control: no-store');
        echo json_encode(['ok' => false, 'reason' => 'not_found']);
        exit;
    }

    // -----------------------------------------------------------------
    // 1. Localized route: /{locale}[/...] — locale + page path
    // -----------------------------------------------------------------
    $rest = '/';
    if (preg_match(Locale::routePattern(), $path, $m) === 1) {
        /** @var Locale $locale */
        $locale = Locale::from($m[1]);
        $rest = '/' . ltrim($m[2] ?? '', '/');
        // Normalize a missing trailing slash: /ru/wiki -> /ru/wiki/
        if ($rest !== '/' && !str_ends_with($rest, '/')) {
            header('Location: ' . $locale->pathPrefix() . $rest . '/', true, 301);
            exit;
        }

        // An explicit locale visit IS an explicit choice — remember it,
        // so the next '/' lands here without re-negotiating.
        if (($_COOKIE[Locale::COOKIE] ?? null) !== $locale->value) {
            ragraf_remember_locale($locale, $https);
        }
    }
    // -----------------------------------------------------------------
    // 2. Root: negotiate once, then redirect to the locale home.
    //    302 (not 301): the answer depends on the visitor, never cache
    //    it as "the" canonical root.
    // -----------------------------------------------------------------
    elseif ($path === '/' || $path === '' || $path === '/index.php') {
        $locale = Locale::detect(
            $_COOKIE[Locale::COOKIE] ?? null,
            $_SERVER['HTTP_ACCEPT_LANGUAGE'] ?? null,
        );
        ragraf_security_headers($https);
        ragraf_remember_locale($locale, $https);
        header('Location: ' . $locale->homePath(), true, 302);
        // Small body for clients that do not follow redirects.
        echo '<!doctype html><html lang="' . $locale->htmlLang() . '"><head><meta charset="utf-8">'
            . '<meta http-equiv="refresh" content="0;url=' . $locale->homePath() . '">'
            . '<title>RAGRAF</title></head><body></body></html>';
        exit;
    }
    // -----------------------------------------------------------------
    // 3. Anything else: an honest, localized 404.
    // -----------------------------------------------------------------
    else {
        ragraf_error_page(404, $locale, $locale->notFoundStrings(), $debug);
    }

    // Boot the translation engine for the resolved locale, then load the
    // single content structures with all @i18n markers resolved.
    I18n::boot($root . '/lib/html.php', $root . '/languages', $locale);
    Site\Support\Wiki::init($root . '/content');

    $site = ragraf_content('site', $root);
    $nav = ragraf_content('navigation', $root);
    $faq = ragraf_content('faq', $root);

    // -----------------------------------------------------------------
    // Page registry: locale-relative path → Page definition.
    // Adding a page = one entry here + one section file. Shared blocks
    // (header/footer/meta/scripts) are never duplicated.
    // -----------------------------------------------------------------
    $page = match (true) {
        $rest === '/' => new Page(
            slug: 'home',
            locale: $locale,
            sections: [
                ['name' => 'Hero'],
                ['name' => 'Problem'],
                ['name' => 'Features'],
                ['name' => 'HowItWorks'],
                ['name' => 'Architecture'],
                ['name' => 'Explore'],
                ['name' => 'Demo'],
                ['name' => 'Proof'],
                ['name' => 'QuickStart'],
                ['name' => 'Faq'],
                ['name' => 'Cta'],
            ],
        ),
        $rest === '/wiki/' => new Page(
            slug: 'wiki-index',
            locale: $locale,
            path: '/wiki/',
            sections: [['name' => 'WikiIndex']],
        ),
        preg_match('#^/wiki/([a-z0-9][a-z0-9\-]{0,63})/$#', $rest, $wm) === 1 => (function () use ($wm, $locale, $root): Page {
            $article = Site\Support\Wiki::article($wm[1], $locale);
            if ($article === null) {
                ragraf_error_page(404, $locale, $locale->notFoundStrings());
            }
            return new Page(
                slug: 'wiki-article',
                locale: $locale,
                path: '/wiki/' . $article->slug . '/',
                title: $article->title() . ' — RAGRAF Wiki',
                description: $article->description() !== '' ? $article->description() : null,
                sections: [['name' => 'WikiArticle', 'data' => ['article' => $article]]],
            );
        })(),
        $rest === '/buy/' => new Page(
            slug: 'buy',
            locale: $locale,
            path: '/buy/',
            // Страница честно говорит «по договору», пока шлюз не настроен;
            // заголовок и описание — свои, чтобы не делить их с главной.
            title: \Site\Support\Ui::t('page.buy.meta.title', 'Купить RAGRAF Pro или Enterprise'),
            description: \Site\Support\Ui::t('page.buy.meta.description', ''),
            sections: [['name' => 'Buy']],
        ),
        $rest === '/editions/' => new Page(
            slug: 'editions',
            locale: $locale,
            path: '/editions/',
            // Персональный заголовок страницы: без него все страницы делят один
            // title сайта и сравнение изданий в выдаче не отличается от главной.
            title: \Site\Support\Ui::t('page.editions.meta.title', 'RAGRAF: одна поставка, два уровня лицензии — Pro и Enterprise'),
            description: \Site\Support\Ui::t('page.editions.meta.description', ''),
            sections: [['name' => 'Editions']],
        ),
        $rest === '/license/' => new Page(
            slug: 'license',
            locale: $locale,
            path: '/license/',
            title: \Site\Support\Ui::t('page.license.meta.title', 'Лицензия RAGRAF: Business Source License 1.1'),
            description: \Site\Support\Ui::t('page.license.meta.description', ''),
            sections: [['name' => 'LicensePage']],
        ),
        $rest === '/panel/' => new Page(
            slug: 'panel-demo',
            locale: $locale,
            path: '/panel/',
            assets: ['resources/js/panel.js'],
            sections: [['name' => 'PanelDemo']],
        ),
        $rest === '/integrations/' => new Page(
            slug: 'integrations',
            locale: $locale,
            path: '/integrations/',
            sections: [['name' => 'Integrations']],
        ),
        preg_match('#^/integrations/(autoclaw|sagaai|harness)/$#', $rest, $gm) === 1 => (function () use ($gm, $locale, $site): Page {
            // Localized document title/description per guide (literal
            // Ui::t call sites so the i18n audit sees the keys).
            [$docTitle, $docDescription] = match ($gm[1]) {
                'autoclaw' => [
                    Ui::t('igd_auto_doctitle', 'Настройка AutoClaw — подключение RAGRAF'),
                    Ui::t('igd_auto_descr', 'Подключение RAGRAF к AutoClaw (zwork 2.0.2): два канала CLI и MCP, регистрация сервера в интерфейсе продукта, навык ragraf-core в обоих аккаунтах, четыре закрытых дефекта совместимости, проверка замерами и откат.'),
                ],
                'sagaai' => [
                    Ui::t('igd_saga_doctitle', 'Настройка SagaAI — подключение RAGRAF'),
                    Ui::t('igd_saga_descr', 'Подключение RAGRAF к платформе SagaAI (v1.13.1, Streamlit, MIT): библиотека навыков и CLI-вызовы через run_code, проверенная по коду безопасность платформы, телеметрия. Факты верифицированы по репозиторию TVD2100/sagaai-platform.'),
                ],
                'harness' => [
                    Ui::t('igd_harness_doctitle', 'Настройка DeepSeek Harness — подключение RAGRAF'),
                    Ui::t('igd_harness_descr', 'Подключение RAGRAF к DeepSeek Harness 0.2.0-rc.2: патч-слой профиля, навык ragraf-core, глобальные правила AGENTS.md; четыре уровня проверки с измеренными выводами, три ограничения и аддитивный откат.'),
                ],
            };

            return new Page(
                slug: 'integration-guide-' . $gm[1],
                locale: $locale,
                path: '/integrations/' . $gm[1] . '/',
                title: $docTitle . ' — RAGRAF',
                description: $docDescription,
                sections: [['name' => 'IntegrationGuide', 'data' => ['guide' => $gm[1]]]],
                // The AutoClaw guide ends with the invite card — an offer for
                // AutoClaw, not for RAGRAF. Label it as a page ad block about
                // that product so machine readers never read it as a RAGRAF
                // fact (schema.org is the project's own structured-data
                // channel; text-only «about» markers do not exist).
                structuredData: $gm[1] === 'autoclaw' ? [[
                    '@context' => 'https://schema.org',
                    '@type' => 'WPAdBlock',
                    '@id' => $site['meta']['url'] . $locale->pathPrefix() . '/integrations/autoclaw/#invite-block',
                    'cssSelector' => '#ac-invite',
                    'name' => Ui::t('iga_invite_head', 'Приглашение в AutoClaw'),
                    'about' => [
                        '@type' => 'SoftwareApplication',
                        'name' => 'AutoClaw',
                        'url' => 'https://autoglm.ai/',
                    ],
                    'isPartOf' => ['@id' => $site['meta']['url'] . $locale->pathPrefix() . '/integrations/autoclaw/#webpage'],
                ]] : [],
            );
        })(),
        $rest === '/design/' => new Page(
            slug: 'design-concept',
            locale: $locale,
            path: '/design/',
            assets: ['resources/js/design.js'],
            sections: [['name' => 'DesignConcept']],
        ),
        default => null,
    };

    if ($page === null) {
        ragraf_error_page(404, $locale, $locale->notFoundStrings(), $debug);
    }

    ragraf_security_headers($https);
    echo Layout::render($page, $site, $nav, $faq);
} catch (Throwable $e) {
    ragraf_error_page(
        500,
        $locale,
        $locale->serverErrorStrings() + ['home' => $locale->notFoundStrings()['home']],
        $debug,
        $e,
    );
}
