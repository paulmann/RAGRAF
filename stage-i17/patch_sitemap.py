#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sitemap.xml сайта: добавить /editions/ и /license/ во все четыре локали.

Страницы существуют и отдаются, но в карте сайта их не было — для поиска их
как бы нет. Скрипт идемпотентен: уже добавленные адреса второй раз не пишутся.

Запуск: python patch_sitemap.py [--root <корень сайта>] [--check]
"""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PAGES = ("editions", "license")
LOCALES = (("ru", "ru"), ("en", "en"), ("de", "de"), ("zh", "zh-CN"))
HOST = "https://ragraf.ru"
LASTMOD = "2026-10-26"
NS_XHTML = "http://www.w3.org/1999/xhtml"


def root() -> Path:
    for i, arg in enumerate(sys.argv):
        if arg == "--root" and i + 1 < len(sys.argv):
            return Path(sys.argv[i + 1])
    return Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site")


def block(page: str, locale: str) -> str:
    alternates = []
    for code, hreflang in LOCALES:
        alternates.append(
            f'    <xhtml:link rel="alternate" hreflang="{hreflang}" href="{HOST}/{code}/{page}/"/>'
        )
    alternates.append(
        f'    <xhtml:link rel="alternate" hreflang="x-default" href="{HOST}/en/{page}/"/>'
    )
    return (
        "  <url>\n"
        f"    <loc>{HOST}/{locale}/{page}/</loc>\n"
        + "\n".join(alternates)
        + "\n"
        f"    <lastmod>{LASTMOD}</lastmod>\n"
        "    <changefreq>monthly</changefreq>\n"
        "    <priority>0.6</priority>\n"
        "  </url>"
    )


def main() -> int:
    check_only = "--check" in sys.argv
    path = root() / "public/sitemap.xml"
    if not path.is_file():
        print(f"FAIL: нет файла {path}")
        return 1

    text = path.read_text(encoding="utf-8")
    # Сколько адресов уже есть — считается до правки: проверка ниже требует
    # «стало ровно на число добавленных больше», а не литерала, который
    # разойдётся с первой же новой страницей.
    before = len(re.findall(r"<loc>", text))
    missing: list[tuple[str, str, str]] = []
    for page in PAGES:
        for locale, _hreflang in LOCALES:
            url = f"{HOST}/{locale}/{page}/"
            if f"<loc>{url}</loc>" not in text:
                missing.append((page, locale, url))

    if not missing:
        print("осмотрено: 8\nвсе адреса уже в карте сайта, записи нет")
        return 0

    blocks = [block(page, locale) for page, locale, _url in missing]
    if "</urlset>" not in text:
        print("FAIL: в sitemap.xml нет закрытия </urlset>")
        return 1
    text = text.replace("</urlset>", "\n".join(blocks) + "\n</urlset>")

    # Структурная проверка ДО записи: карта должна остаться разбираемой и
    # содержать все 28 адресов, иначе правка не записывается.
    try:
        tree = ET.fromstring(text)
    except ET.ParseError as error:
        print(f"FAIL: карта сайта перестала разбираться: {error}")
        return 1
    locs = [el.text for el in tree.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    if len(locs) != before + len(blocks):
        print(f"FAIL: в карте {len(locs)} адресов вместо {before + len(blocks)}")
        return 1
    for _page, _locale, url in missing:
        if not any((loc or "").startswith(url) for loc in locs):
            print(f"FAIL: адрес {url} не попал в карту")
            return 1

    if not check_only:
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"осмотрено: 8\nдобавлено адресов: {len(blocks)}, всего в карте: {len(locs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
