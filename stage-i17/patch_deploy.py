#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Патч деплой-скрипта сайта: гейт изданий перед публикацией.

Зачем. Гейт, который никто не запускает, — это документ, а не проверка. Гейт
локалей в этом скрипте стоит на своём месте; рядом становится гейт изданий,
чтобы расхождение страниц с поставкой отменяло публикацию ДО записи в docroot.

Запуск: python patch_deploy.py [--root <корень сайта>] [--check]
"""

from __future__ import annotations

import sys
from pathlib import Path

ANCHOR = (
    '    log "ОТКАЗ: каталоги локалей неполны — публикация отменена, docroot не тронут"\n'
    "    exit 1\n"
    "fi\n"
)

ADDITION = (
    "\n"
    'log "гейт изданий и лицензии (php tools/check-editions.php)"\n'
    "if ! \"$PHP_BIN\" tools/check-editions.php >/dev/null; then\n"
    '    "$PHP_BIN" tools/check-editions.php || true\n'
    '    log "ОТКАЗ: страницы изданий и лицензии расходятся с поставкой — публикация отменена, docroot не тронут"\n'
    "    exit 1\n"
    "fi\n"
)

HEADER_OLD = "#   3) гейт каталогов локалей: php tools/i18n-audit.php (неполный каталог\n#      отменяет публикацию до записи в docroot);\n"
HEADER_NEW = (
    "#   3) гейты до записи в docroot: php tools/i18n-audit.php (полнота каталогов\n"
    "#      локалей) и php tools/check-editions.php (страницы изданий и лицензии\n"
    "#      называют одну поставку и два уровня; расхождение отменяет публикацию);\n"
)


def root() -> Path:
    for i, arg in enumerate(sys.argv):
        if arg == "--root" and i + 1 < len(sys.argv):
            return Path(sys.argv[i + 1])
    return Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site")


def main() -> int:
    check_only = "--check" in sys.argv
    path = root() / "tools/deploy-server.sh"
    if not path.is_file():
        print(f"FAIL: нет файла {path}")
        return 1
    text = path.read_text(encoding="utf-8")

    problems = []
    if text.count(ANCHOR) != 1:
        problems.append(f"якорь гейта локалей встречается {text.count(ANCHOR)} раз вместо 1")
    if "check-editions.php" in text:
        print("уже пропатчено, записи нет")
        return 0
    if text.count(HEADER_OLD) != 1:
        problems.append("шапка скрипта не совпала с ожидаемой")
    if problems:
        for problem in problems:
            print("FAIL:", problem)
        return 1
    if check_only:
        print("проверка якорей пройдена, записи нет")
        return 0

    text = text.replace(HEADER_OLD, HEADER_NEW).replace(ANCHOR, ANCHOR + ADDITION)
    path.write_text(text, encoding="utf-8", newline="\n")
    print("осмотрено: 2\nпатч применён")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
