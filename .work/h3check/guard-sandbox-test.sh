#!/bin/bash
# Пробы сторожа WAF в песочнице: шесть сценариев, включая приманки.
# Ничего боевого не трогает: WAF_DIR указывает в /tmp.
set -u
GUARD=/tmp/wg-sbx/waf-exclusions-guard.sh
SBX=/tmp/wg-sbx/etc
PASS=0; FAIL=0
ok()   { PASS=$((PASS+1)); echo "  PASS $*"; }
bad()  { FAIL=$((FAIL+1)); echo "  FAIL $*"; }
reset_sbx() {
    rm -rf "$SBX"; mkdir -p "$SBX/admin"
    printf 'Include /etc/modsecurity/owasp/crs-setup.conf\nInclude %s/bait.conf\nInclude %s/other-site.conf\n' "$SBX" "$SBX" > "$SBX/admin/main.conf"
    echo '# приманка: чужое правило' > "$SBX/bait.conf"
    echo '# приманка: правило другого сайта' > "$SBX/other-site.conf"
}
run() { WAF_DIR="$SBX" WAF_MAIN="$SBX/admin/main.conf" sh "$GUARD" --skip-nginx "$@"; }

echo "== S1: пусто — создаёт файлы правил и ставит Include первыми =="
reset_sbx
out=$(run); rc=$?
[ $rc -eq 0 ] && ok "код 0" || bad "код $rc: $out"
[ -f "$SBX/h3-host-exclusion.conf" ] && ok "создан h3-host-exclusion.conf" || bad "нет h3"
[ -f "$SBX/site-exceptions.conf" ] && ok "создан site-exceptions.conf" || bad "нет site"
head -2 "$SBX/admin/main.conf" | grep -q "h3-host-exclusion.conf" && ok "первая строка — h3" || bad "порядок строк"
sed -n 2p "$SBX/admin/main.conf" | grep -q "site-exceptions.conf" && ok "вторая строка — site" || bad "вторая строка"
grep -c "site-exceptions.conf" "$SBX/admin/main.conf" | grep -qx 1 && ok "строка не задвоена" || bad "дубль строки"
grep -q "bait.conf" "$SBX/admin/main.conf" && grep -q "other-site.conf" "$SBX/admin/main.conf" && ok "приманки целы" || bad "приманка потеряна"
[ "$(stat -c %a "$SBX/h3-host-exclusion.conf")" = "600" ] && ok "права 600" || bad "права не 600"

echo "== S2: повторный прогон ничего не пишет =="
before=$(stat -c %Y "$SBX/h3-host-exclusion.conf" "$SBX/site-exceptions.conf" "$SBX/admin/main.conf" | tr '\n' ',')
sleep 1
out=$(run); rc=$?
after=$(stat -c %Y "$SBX/h3-host-exclusion.conf" "$SBX/site-exceptions.conf" "$SBX/admin/main.conf" | tr '\n' ',')
[ $rc -eq 0 ] && ok "код 0" || bad "код $rc"
[ "$before" = "$after" ] && ok "mtime не изменился (идемпотентно)" || bad "файлы перезаписаны"
echo "$out" | grep -q "писать нечего" && ok "сказал «писать нечего»" || bad "нет сообщения: $out"

echo "== S3: файл правила удалён — восстанавливает =="
rm -f "$SBX/h3-host-exclusion.conf"
out=$(run); rc=$?
[ $rc -eq 0 ] && [ -f "$SBX/h3-host-exclusion.conf" ] && ok "восстановлен" || bad "не восстановлен: $out"
grep -q "id:1000211" "$SBX/h3-host-exclusion.conf" && ok "правило на месте" || bad "нет правила"

echo "== S4: правило испорчено — восстанавливает и делает бэкап =="
echo 'SecRule REQUEST_PROTOCOL "@rx ^HTTP/3" "id:9999999,phase:1,pass,nolog"' > "$SBX/site-exceptions.conf"
out=$(run); rc=$?
[ $rc -eq 0 ] && ok "код 0" || bad "код $rc"
grep -q "id:1000212" "$SBX/site-exceptions.conf" && ok "правило вернулось" || bad "не вернулось"
ls "$SBX"/site-exceptions.conf.bak-* >/dev/null 2>&1 && ok "бэкап испорченного сделан" || bad "нет бэкапа"

echo "== S5: --check при расхождении — код 1 и НИЧЕГО не пишет =="
sed -i '/site-exceptions.conf/d' "$SBX/admin/main.conf"
sum_before=$(md5sum "$SBX/admin/main.conf" | cut -d' ' -f1)
out=$(run --check); rc=$?
sum_after=$(md5sum "$SBX/admin/main.conf" | cut -d' ' -f1)
[ $rc -eq 1 ] && ok "код 1" || bad "код $rc"
[ "$sum_before" = "$sum_after" ] && ok "файл не изменён" || bad "файл изменён в режиме проверки"
echo "$out" | grep -q "не хватает" && ok "сообщил, чего не хватает" || bad "нет сообщения"
echo "  (здоровый --check)"; run >/dev/null; out=$(run --check); [ $? -eq 0 ] && ok "на здоровом дереве код 0" || bad "здоровый --check не 0: $out"

echo "== S6: чужой main.conf без CRS — не трогает и сообщает =="
reset_sbx
printf 'Include %s/bait.conf\n' "$SBX" > "$SBX/admin/main.conf"
sum_before=$(md5sum "$SBX/admin/main.conf" | cut -d' ' -f1)
out=$(run); rc=$?
sum_after=$(md5sum "$SBX/admin/main.conf" | cut -d' ' -f1)
[ $rc -eq 1 ] && ok "код 1" || bad "код $rc"
[ "$sum_before" = "$sum_after" ] && ok "файл не изменён" || bad "файл изменён"
echo "$out" | grep -q "crs-setup" && ok "объяснил причину" || bad "нет объяснения: $out"

echo
echo "ИТОГ: PASS=$PASS FAIL=$FAIL"
[ $FAIL -eq 0 ] || exit 1
