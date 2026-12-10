# -*- coding: utf-8 -*-
"""Пересобирает шапку немецкого README по своду скилла, тело разделов не трогает.

Причина: свод `paulmann/github-agent` (скилл `github-repo`) требует значков
(CI, выпуск, лицензия, версия среды), обложки, строки ссылок, примечания о
состоянии документации и оглавления из разделов `##`, если документ длиннее
200 строк. Тело перевода при этом меняться не должно: оно уже проверено
профилем разделов.

Запуск: python build_readme_de.py <входной README.de.md> <выходной README.de.md>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SWITCHER = [
    "<!-- md-i18n:switcher -->",
    "**In anderen Sprachen:** [Русский](README.ru.md) · Deutsch · "
    "[English](README.md) · [中文](README.zh.md) · [हिन्दी](README.hi.md) · "
    "[Español](README.es.md)",
]

NOTE = (
    "> **Vollständige Übersetzung auf 0.4.0.** Dies ist die deutsche Fassung des "
    "Hauptdokuments [`README.md`](README.md): es bleibt der einzige Ort für Änderungen, "
    "und bei Abweichungen gilt der englische Text. Stand dieser Fassung: 27.10.2026."
)

BADGES = [
    "[![CI](https://github.com/paulmann/RAGRAF/actions/workflows/ci.yml/badge.svg)]"
    "(https://github.com/paulmann/RAGRAF/actions/workflows/ci.yml)",
    "[![Release](https://img.shields.io/github/v/release/paulmann/RAGRAF?label=release&sort=semver)]"
    "(https://github.com/paulmann/RAGRAF/releases)",
    "[![License](https://img.shields.io/badge/license-BUSL--1.1-blue.svg)](LICENSE)",
    "[![Python](https://img.shields.io/badge/python-3.13%2B-informational)](pyproject.toml)",
]

BANNER = (
    "![RAGRAF — graph- und vektorbasierte Wissensdatenbank über Quellcode für "
    "LLM-Agenten: 61 MCP-Werkzeuge, überprüfbare Fakten mit der Angabe Datei:Zeile, "
    "vollständig lokal](assets/social-preview.png)"
)

LINKS = (
    "[**Schnellstart**](#erste-schritte) · [**Dokumentation**](#dokumentation) · "
    "[**Wiki**](https://github.com/paulmann/RAGRAF/wiki) · "
    "[**Änderungen**](CHANGELOG.md) · [**English version**](README.md)"
)

STATUS = (
    "> **Stand der Dokumentation.** Alle Zahlen unten wurden am 26.–27.10.2026 gegen "
    "Version 0.4.0 gemessen; die Größen des RAGRAF-Index werden mit dem aktiven "
    "Revisionseintrag durch `Test-DocumentedNumbers` abgeglichen, und eine Zahl aus einer "
    "vergangenen Revision lässt die Veröffentlichung scheitern, statt als heutige Messung "
    "zu gelten."
)


def anchor(title: str) -> str:
    """Якорь GitHub: строчные буквы, пробелы в дефисы, пунктуация удаляется."""
    text = title.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text)
    return "#" + re.sub(r"\s+", "-", text.strip())


def lead_of(lines: list[str]) -> list[str]:
    """Абзац-лид перевода: первая строка после обложки, начинающаяся с «Ein Assistent»."""
    for index, line in enumerate(lines):
        if line.startswith("Ein Assistent"):
            return [line]
    raise SystemExit("ОТКАЗ: абзац-лид (Ein Assistent …) не найден")


def main() -> int:
    if len(sys.argv) != 3:
        print("ОТКАЗ: нужны два аргумента — входной и выходной файл")
        return 2
    source = Path(sys.argv[1])
    target = Path(sys.argv[2])
    lines = source.read_text(encoding="utf-8").splitlines()
    first_section = next(
        (index for index, line in enumerate(lines) if line.startswith("## ")), None
    )
    if first_section is None:
        print("ОТКАЗ: в источнике нет ни одного раздела `## `")
        return 2
    body = lines[first_section:]
    titles = [line[3:].strip() for line in body if line.startswith("## ")]
    lead = lead_of(lines)

    head = ["# RAGRAF", ""]
    head += SWITCHER
    head += ["", NOTE, "", "**Graph- und vektorbasierte Wissensdatenbank über Quellcode "
                           "für LLM-Agenten.**", ""]
    head += BADGES
    head += ["", BANNER, "", LINKS, "", STATUS, ""]
    head += lead
    head += ["", "---", "", "## Inhalt", ""]
    head += [f"- [{title}]({anchor(title)})" for title in titles]
    head += ["", "---", ""]

    result = "\n".join(head + body).rstrip("\n") + "\n"
    target.write_bytes(result.encode("utf-8"))
    print(f"записано: {target} ({len(result.encode('utf-8'))} б, разделов {len(titles)})")
    for title in titles:
        print(f"  {anchor(title):60s} {title}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
