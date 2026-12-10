#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Черновой замер прозы README и переводов — для выбора допусков (этап И28).

Запуск:
    python measure_prose.py --root C:\\AutoClaw\\RAGRAF [--verbose]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6})\s")
TABLE = re.compile(r"^\s*\|")
LIST = re.compile(r"^\s*([-*+]|\d+[.)])\s")
QUOTE = re.compile(r"^\s*>")
HTML = re.compile(r"^\s*<[A-Za-z/!]")
RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")

#: Конец предложения: латинские знаки требуют пробела или закрывающей кавычки
#: после себя, национальные — нет.
LATIN_END = re.compile(r"[.!?…]+(?=\s|$|[*_`\"'»”’\)\]])")
CJK_END = re.compile(r"[。！？]+")
DANDA = re.compile(r"[।॥]+(?=\s|$|[*_`\"'»”’\)\]])")

ABBREVIATIONS = (
    "e.g.", "i.e.", "etc.", "vs.", "cf.", "approx.", "fig.", "no.",
    "т.е.", "т.д.", "т.п.", "др.", "напр.", "см.",
    "z.b.", "bzw.", "usw.", "ggf.", "ca.", "sog.", "evtl.", "d.h.",
    "p.ej.", "aprox.", "ud.", "ej.",
)

#: Сокращение — только целым словом: иначе «в.» съедало бы «проектов.», а «г.»
#: «многого.» (замерено на этом дереве: одна потерянная граница предложения
#: в русском переводе из-за этого).
ABBREVIATION_RE = re.compile(
    r"(?<![\w])(?:" + "|".join(sorted((re.escape(item) for item in ABBREVIATIONS), key=len, reverse=True)) + r")(?![\w])"
)

def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def prose_paragraphs(text: str) -> list[list[list[str]]]:
    """Абзацы прозы по разделам `##`.

    Абзац — подряд идущие строки, которые не являются разметкой: не блок
    команд, не заголовок, не таблица, не пункт списка, не цитата, не HTML,
    не горизонтальная линия. Строки-продолжения списка, цитаты и таблицы
    (без своего маркера) в прозу не попадают: это части тех же блоков.
    """
    sections: list[list[list[str]]] = [[]]
    mode = "text"  # text | list | quote | table | html | fence
    paragraph: list[str] = []
    for line in text.splitlines():
        if FENCE.match(line):
            mode = "fence" if mode != "fence" else "text"
            paragraph = []
            continue
        if mode == "fence":
            continue
        if not line.strip():
            paragraph = []
            mode = "text"
            continue
        heading = HEADING.match(line)
        if heading:
            paragraph = []
            mode = "text"
            if len(heading.group(1)) == 2:
                if sections[-1]:
                    sections.append([])
            continue
        if RULE.match(line):
            paragraph = []
            mode = "text"
            continue
        if HTML.match(line):
            paragraph = []
            mode = "html"
            continue
        if TABLE.match(line):
            paragraph = []
            mode = "table"
            continue
        if LIST.match(line):
            paragraph = []
            mode = "list"
            continue
        if QUOTE.match(line):
            paragraph = []
            mode = "quote"
            continue
        if mode in ("list", "quote", "table", "html"):
            continue  # продолжение блока: прозой не считается
        if not paragraph:
            sections[-1].append(paragraph)  # объект добавляется по ссылке
        paragraph.append(line)
    return sections


def neutralise(text: str) -> str:
    text = text.replace("\u00a0", " ")
    return ABBREVIATION_RE.sub(lambda found: found.group(0).replace(".", "\u2024"), text)


def sentences_of(paragraph: list[str]) -> int:
    text = neutralise(" ".join(item.strip() for item in paragraph))
    count = len(LATIN_END.findall(text)) + len(CJK_END.findall(text)) + len(DANDA.findall(text))
    if count == 0 and text.strip():
        return 1
    return count


def profile(path: Path) -> list[list[int]]:
    return [[sentences_of(paragraph) for paragraph in section] for section in prose_paragraphs(read(path))]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    root = Path(args.root)

    base = profile(root / "README.md")
    print(f"README.md: разделов {len(base)}, абзацев {sum(len(s) for s in base)}")
    for index, section in enumerate(base, 1):
        print(f"  раздел {index}: абзацев {len(section)}, предложений {section}")

    print()
    for name in ("README.ru.md", "README.de.md", "README.es.md", "README.hi.md", "README.zh.md"):
        path = root / "community" / name
        other = profile(path)
        print(f"{name}: разделов {len(other)}, абзацев {sum(len(s) for s in other)}")
        for index in range(max(len(base), len(other))):
            left = base[index] if index < len(base) else []
            right = other[index] if index < len(other) else []
            flags = []
            if len(left) != len(right):
                flags.append(f"АБЗАЦЫ {len(left)}->{len(right)} (d{len(right) - len(left):+d})")
            for position in range(max(len(left), len(right))):
                a = left[position] if position < len(left) else 0
                b = right[position] if position < len(right) else 0
                if a != b:
                    flags.append(f"п{position + 1}: {a}->{b} (d{b - a:+d})")
            if flags:
                print(f"  раздел {index + 1}: " + "; ".join(flags))
            elif args.verbose:
                print(f"  раздел {index + 1}: совпадает ({len(left)} абз.)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
