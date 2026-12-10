#!/bin/sh
# waf-exclusions-guard.sh — сторож узких исключений WAF (ModSecurity) на 176.99.5.35.
#
# Зачем: панель ISPmanager при сохранении настроек WAF сайта перезаписывает
# /etc/modsecurity/<домен>.conf по шаблону nginx_modsecurity.template. Своих правил
# она не знает, поэтому узкие исключения живут отдельными файлами, подключёнными
# первой строкой /etc/modsecurity/admin/main.conf (до набора CRS — иначе ctl не успевает).
# Если строку Include уберут (обновление набора правил в панели), сайт продолжит
# открываться, но молча откажут HTTP/3 и вебхук платежей. Этот скрипт такое ловит
# и возвращает на место.
#
# Проверяет и восстанавливает:
#   1) h3-host-exclusion.conf   — id:1000211, снимает 920280 только для HTTP/3
#   2) site-exceptions.conf     — id:1000212, снимает 920420 только для /api/tochka/webhook на ragraf.ru
#   3) строки Include обоих файлов в начале main.conf
#
# Ничего не знает про LLM: только файлы, grep и nginx -t.
#
# Использование:
#   waf-exclusions-guard.sh             проверить и починить; перезагрузить nginx, если что-то менялось
#   waf-exclusions-guard.sh --check     только проверить, НИЧЕГО не писать (код 1, если есть расхождения)
#   waf-exclusions-guard.sh --no-reload починить, но nginx не перезагружать
#   waf-exclusions-guard.sh --skip-nginx  песочница: без nginx -t и без reload
#   WAF_DIR=/tmp/x WAF_MAIN=/tmp/x/admin/main.conf  подмена корня (песочница)
#
# Коды: 0 — всё на месте или восстановлено; 1 — не удалось (смотреть вывод и journal);
#       2 — неверный аргумент.

set -u

DIR=${WAF_DIR:-/etc/modsecurity}
MAIN=${WAF_MAIN:-$DIR/admin/main.conf}
H3="$DIR/h3-host-exclusion.conf"
SITE="$DIR/site-exceptions.conf"
TS=$(date +%Y%m%d-%H%M%S)

CHECK=0
RELOAD=1
NGINX_TEST=1

while [ $# -gt 0 ]; do
    case "$1" in
        --check)      CHECK=1 ;;
        --no-reload)  RELOAD=0 ;;
        --skip-nginx) NGINX_TEST=0; RELOAD=0 ;;
        -h|--help)    sed -n '2,32p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *)            echo "waf-guard: неизвестный аргумент: $1" >&2; exit 2 ;;
    esac
    shift
done

say() {
    printf 'waf-guard: %s\n' "$*"
    logger -t waf-guard -- "$*" 2>/dev/null || true
}

CHANGED=""
BACKUPS=""
FAILED=""

# --- канонические тексты правил (единственный источник истины) ---
write_h3() {
    cat > "$H3.tmp.$$" <<'RULE'
# Исключение для HTTP/3: nginx не передаёт заголовок Host в ModSecurity для запросов по QUIC,
# поэтому CRS 920280 («Request Missing a Host Header») срабатывает на каждом запросе,
# начисляет 5 баллов, и 949110 закрывает запрос кодом 403.
# Правило обязано исполняться раньше ЛЮБОЙ копии набора CRS — поэтому подключается
# первой строкой main.conf. Для HTTP/1.1 и HTTP/2 правило 920280 остаётся в силе.
# Восстановлено сторожем waf-exclusions-guard.sh; правку вносить и сюда, и в шаблон скрипта.
SecRule REQUEST_PROTOCOL "@rx ^HTTP/3" "id:1000211,phase:1,pass,nolog,msg:'skip CRS 920280 for HTTP/3 (no Host header over QUIC)',ctl:ruleRemoveById=920280"
RULE
    chmod 600 "$H3.tmp.$$" && mv "$H3.tmp.$$" "$H3"
}

write_site() {
    cat > "$SITE.tmp.$$" <<'RULE'
# Исключения WAF по отдельным сайтам. Подключается до набора CRS (см. h3-host-exclusion.conf):
# ctl:ruleRemoveById действует только на правила, объявленные ПОСЛЕ него, а снимаемое
# правило 920420 живёт в фазе 1 — поставленное после Include CRS оно не успевает.
# Восстановлено сторожем waf-exclusions-guard.sh; правку вносить и сюда, и в шаблон скрипта.

# ragraf.ru: вебхук Точка Банка (POST /api/tochka/webhook). Тело — голая JWT-строка,
# Content-Type: text/plain; CRS считает такой тип недопустимым (920420) и отдаёт 403 до PHP.
# Подпись RS256 проверяет сам код. Ограничение узкое: один сайт + один URI + одно правило.
SecRule REQUEST_HEADERS:Host "@rx ^(www\.)?ragraf\.ru(:[0-9]+)?$" "id:1000212,phase:1,pass,nolog,chain,msg:'ragraf.ru: skip CRS 920420 for /api/tochka/webhook',ctl:ruleRemoveById=920420"
    SecRule REQUEST_URI "@streq /api/tochka/webhook" "t:none"
RULE
    chmod 600 "$SITE.tmp.$$" && mv "$SITE.tmp.$$" "$SITE"
}

# --- 1. файлы правил ---
check_rule_file() {
    # $1 путь, $2..$n обязательные маркеры
    path=$1
    shift
    if [ ! -f "$path" ]; then
        return 1
    fi
    for marker in "$@"; do
        grep -qF -- "$marker" "$path" 2>/dev/null || return 1
    done
    return 0
}

repair_rule_file() {
    path=$1
    writer=$2
    shift 2
    if [ "$CHECK" = 1 ]; then
        FAILED="$FAILED $path"
        say "нет или испорчен: $path"
        return
    fi
    if [ -f "$path" ]; then
        cp -a "$path" "$path.bak-$TS" && BACKUPS="$BACKUPS $path.bak-$TS"
    fi
    if $writer; then
        CHANGED="$CHANGED $path"
        say "восстановлен: $path"
    else
        FAILED="$FAILED $path"
        say "НЕ УДАЛОСЬ записать $path"
    fi
}

check_rule_file "$H3" 'id:1000211' 'ruleRemoveById=920280' 'HTTP/3' || \
    repair_rule_file "$H3" write_h3 'id:1000211' 'ruleRemoveById=920280' 'HTTP/3'

check_rule_file "$SITE" 'id:1000212' 'ruleRemoveById=920420' '/api/tochka/webhook' || \
    repair_rule_file "$SITE" write_site 'id:1000212' 'ruleRemoveById=920420' '/api/tochka/webhook'

# --- 2. точка входа набора правил ---
inc_h3="Include $H3"
inc_site="Include $SITE"

if [ ! -f "$MAIN" ]; then
    say "НЕТ файла $MAIN — не трогаю (это файл панели)"
    exit 1
fi

# страховка: без набора CRS файл не тот, который мы ждём
if ! grep -qF 'crs-setup.conf' "$MAIN"; then
    say "в $MAIN нет подключения crs-setup.conf — это не набор правил CRS, не трогаю"
    exit 1
fi

missing=""
grep -qxF -- "$inc_h3" "$MAIN" || missing="$missing $inc_h3"
grep -qxF -- "$inc_site" "$MAIN" || missing="$missing $inc_site"

if [ -n "$missing" ]; then
    if [ "$CHECK" = 1 ]; then
        say "в $MAIN не хватает:$missing"
        FAILED="$FAILED $MAIN"
    else
        cp -a "$MAIN" "$MAIN.bak-$TS" && BACKUPS="$BACKUPS $MAIN.bak-$TS"
        # наши строки убираем и ставим заново двумя первыми строками, порядок важен
        {
            printf '%s\n' "$inc_h3"
            printf '%s\n' "$inc_site"
            grep -vxF -e "$inc_h3" -e "$inc_site" -- "$MAIN"
        } > "$MAIN.tmp.$$"
        if mv "$MAIN.tmp.$$" "$MAIN"; then
            CHANGED="$CHANGED $MAIN"
            say "восстановлены строки Include в $MAIN"
        else
            rm -f "$MAIN.tmp.$$"
            FAILED="$FAILED $MAIN"
            say "НЕ УДАЛОСЬ записать $MAIN"
        fi
    fi
fi

# --- 3. проверка конфигурации и перезагрузка ---
if [ "$CHECK" = 1 ]; then
    if [ -n "$FAILED" ]; then
        say "ИТОГ: расхождения:$(printf '%s' "$FAILED")"
        exit 1
    fi
    say "ИТОГ: всё на месте"
    exit 0
fi

if [ -z "$CHANGED" ]; then
    say "ИТОГ: всё на месте, писать нечего"
    exit 0
fi

if [ "$NGINX_TEST" = 1 ]; then
    if ! nginx -t >/dev/null 2>&1; then
        say "ОШИБКА: nginx -t не прошёл после правки — откат"
        for b in $(printf '%s\n' "$BACKUPS" | tr ' ' '\n'); do
            [ -n "$b" ] || continue
            orig=${b%.bak-$TS}
            cp -a "$b" "$orig" && say "возвращён $orig"
        done
        nginx -t >/dev/null 2>&1 && say "после отката конфигурация снова валидна"
        exit 1
    fi
    say "nginx -t: ок"
fi

if [ "$RELOAD" = 1 ]; then
    if nginx -s reload >/dev/null 2>&1; then
        say "nginx перезагружен"
    else
        say "ОШИБКА: nginx -s reload не сработал"
        exit 1
    fi
fi

say "ИТОГ: восстановлено:$(printf '%s' "$CHANGED")"
exit 0
