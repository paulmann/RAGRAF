# -*- coding: utf-8 -*-
"""Собирает русскую версию README из текущего русского текста по своду скилла.

Что делает и почему именно так:

* ТЕЛО РАЗДЕЛОВ берётся из текущего README.md побайтово (нарезка от первого
  `## ` до конца файла): пересказывать текст, который уже проверен и опубликован,
  значило бы вносить в него правки, которых никто не просил;
* ШАПКА строится заново по своду `paulmann/github-agent` (скилл `github-repo`,
  `reference/readme-template.md` и `style-guide.md`): H1, одна фраза о том,
  что это и для кого, четыре значка (CI, выпуск, лицензия, Python), обложка,
  строка ссылок, примечание о состоянии документации;
* ОГЛАВЛЕНИЕ добавляется потому, что документ длиннее 200 строк: свод требует
  перечень разделов `##` в таком случае (якоря GitHub — строчные буквы, пробелы
  в дефисы, кириллица сохраняется);
* ведущий английский абзац переведён на русский: файл объявлен русской версией,
  и абзац на другом языке в нём был бы остатком прежнего устройства (README.md
  был русским, а английский текст стоял в нём как «лид»).

Запуск: python build_readme_ru.py <входной README.md> <выходной README.ru.md>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

SWITCHER = [
    "<!-- md-i18n:switcher -->",
    "**Языки:** Русский · [English](README.md) · [Deutsch](README.de.md) · "
    "[中文](README.zh.md) · [हिन्दी](README.hi.md) · [Español](README.es.md)",
]

RU_NOTE = (
    "> **Русская версия основного документа.** Основной документ — [`README.md`](README.md) "
    "на английском; этот файл повторяет его раздел в раздел по-русски (версия 0.4.0, "
    "27.10.2026). При расхождении верен английский текст."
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
    "![RAGRAF — графово-векторная база знаний о коде для LLM-агентов: "
    "61 инструмент MCP, проверяемые факты со ссылкой файл:строка, всё локально]"
    "(assets/social-preview.png)"
)

LINKS = (
    "[**Быстрый старт**](#первые-шаги) · [**Документация**](#документация) · "
    "[**Вики**](https://github.com/paulmann/RAGRAF/wiki) · "
    "[**Журнал изменений**](CHANGELOG.md) · [**English version**](README.md)"
)

STATUS = (
    "> **Статус документации.** Все числа ниже измерены 26–27.10.2026 на версии 0.4.0; "
    "размеры индекса RAGRAF сверяются с активной записью ревизии проверкой "
    "`Test-DocumentedNumbers`, и число прошлой ревизии валит гейт публикации, а не "
    "выдаётся за сегодняшний замер."
)

LEAD = (
    "Ассистент, отвечающий на вопросы агента о кодовой базе — *где это лежит, кто это "
    "вызывает, что сломается при правке, как похожее сделано рядом* — проверяемыми фактами "
    "(`файл:строка`) вместо слепого `rg` и чтения файлов целиком. Python 3.13+, SQLite "
    "(граф + FTS5 + векторы в одном месте), tree-sitter, локальные эмбеддинги без torch. "
    "Необязательный слой графа свойств кода (Java + Joern) открывает срезы; без него продукт "
    "работает и честно об этом говорит."
)


def anchor(title: str) -> str:
    """Якорь GitHub: строчные буквы, пробелы в дефисы, пунктуация удаляется."""
    text = title.strip().lower()
    text = re.sub(r"[^\w\s\u0400-\u04FF-]", "", text)
    return "#" + re.sub(r"\s+", "-", text.strip())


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
        print("ОТКАЗ: в источнике нет ни одного раздела `## ` — нарезать нечего")
        return 2
    body = lines[first_section:]
    titles = [line[3:].strip() for line in body if line.startswith("## ")]
    if not titles:
        print("ОТКАЗ: разделы не найдены")
        return 2

    head = ["# RAGRAF", "", "**Графово-векторная база знаний о коде для LLM-агентов.**", ""]
    head += SWITCHER
    head += ["", RU_NOTE, ""]
    head += BADGES
    head += ["", BANNER, "", LINKS, "", STATUS, "", LEAD, "", "---", "", "## Содержание", ""]
    head += [f"- [{title}]({anchor(title)})" for title in titles]
    head += ["", "---", ""]

    result = "\n".join(head + body).rstrip("\n") + "\n"
    target.write_bytes(result.encode("utf-8"))
    print(f"записано: {target} ({len(result.encode('utf-8'))} б, разделов {len(titles)})")
    for title in titles:
        print(f"  {anchor(title):55s} {title}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
