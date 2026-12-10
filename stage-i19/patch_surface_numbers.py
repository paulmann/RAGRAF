# -*- coding: utf-8 -*-
"""Числа поверхности в переводах README и в аннотации CITATION (этап И19).

Замер 26.10.2026 по собранному дереву: операций фасада 54, инструментов MCP 61,
query-операций CLI 50, подкоманд CLI 21, Python в `src/ragraf` — 67 файлов и
52 527 строк. Пять переводов README и `CITATION.cff` называли 38 / 40 / 39 / 14
и 50 / 37 592 — то есть описывали сборку до этапов И15–И18.

Правки перечислены поштучно: число заменяется только в той фразе, где оно
означает именно это. Каждая замена печатается, чтобы результат читался глазами,
а не принимался на веру.

Запуск: python patch_surface_numbers.py [--dry]   (RAGRAF_ROOT)
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

REPO = Path(os.environ.get("RAGRAF_ROOT", r"C:\AutoClaw\RAGRAF"))

# (файл, что заменить, на что, сколько раз ожидается)
EDITS: list[tuple[str, str, str, int]] = [
    # --- CITATION: аннотация, её читают менеджеры ссылок и кнопка «Cite this repository»
    ("community/CITATION.cff",
     "a fixed set of 38 operations (40 tools over MCP)",
     "a fixed set of 54 operations (61 tools over MCP)", 1),

    # --- README.ru.md: русский, поэтому меняется и падеж существительного
    ("community/README.ru.md", "40 инструментов MCP", "61 инструмент MCP", 3),
    ("community/README.ru.md", "**38 операций** над репозиторием", "**54 операции** над репозиторием", 1),
    ("community/README.ru.md", "| Операции фасада | **38** |", "| Операции фасада | **54** |", 1),
    ("community/README.ru.md", "| Инструменты MCP | **40** —", "| Инструменты MCP | **61** —", 1),
    ("community/README.ru.md", "| 14 / **39** |", "| 21 / **50** |", 1),
    ("community/README.ru.md", "| 50 файлов · 37 592 строки |", "| 67 файлов · 52 527 строк |", 1),

    # --- README.de.md
    ("community/README.de.md", "40 MCP-Werkzeuge", "61 MCP-Werkzeuge", 3),
    ("community/README.de.md", "**38 Operationen**", "**54 Operationen**", 1),
    ("community/README.de.md", "| Operationen der Fassade | **38** |", "| Operationen der Fassade | **54** |", 1),
    ("community/README.de.md", "| MCP-Werkzeuge | **40** —", "| MCP-Werkzeuge | **61** —", 1),
    ("community/README.de.md", "| 14 / **39** |", "| 21 / **50** |", 1),
    ("community/README.de.md", "| 50 Dateien · 37 592 Zeilen |", "| 67 Dateien · 52 527 Zeilen |", 1),

    # --- README.es.md
    ("community/README.es.md", "40 herramientas MCP", "61 herramientas MCP", 3),
    ("community/README.es.md", "**38 operaciones**", "**54 operaciones**", 1),
    ("community/README.es.md", "| Operaciones de la fachada | **38** |", "| Operaciones de la fachada | **54** |", 1),
    ("community/README.es.md", "| Herramientas MCP | **40** —", "| Herramientas MCP | **61** —", 1),
    ("community/README.es.md", "| 14 / **39** |", "| 21 / **50** |", 1),
    ("community/README.es.md", "| 50 archivos · 37 592 líneas |", "| 67 archivos · 52 527 líneas |", 1),

    # --- README.hi.md
    ("community/README.hi.md", "40 MCP टूल", "61 MCP टूल", 3),
    ("community/README.hi.md", "**38 ऑपरेशन**", "**54 ऑपरेशन**", 1),
    ("community/README.hi.md", "| फ़साड ऑपरेशन | **38** |", "| फ़साड ऑपरेशन | **54** |", 1),
    ("community/README.hi.md", "| MCP टूल | **40** —", "| MCP टूल | **61** —", 1),
    ("community/README.hi.md", "| 14 / **39** |", "| 21 / **50** |", 1),
    ("community/README.hi.md", "| 50 फ़ाइलें · 37 592 पंक्तियाँ |", "| 67 फ़ाइलें · 52 527 पंक्तियाँ |", 1),

    # --- README.zh.md
    ("community/README.zh.md", "40 个 MCP 工具", "61 个 MCP 工具", 3),
    ("community/README.zh.md", "**38 个操作**", "**54 个操作**", 1),
    ("community/README.zh.md", "| 门面操作 | **38** |", "| 门面操作 | **54** |", 1),
    ("community/README.zh.md", "| MCP 工具 | **40**——", "| MCP 工具 | **61**——", 1),
    ("community/README.zh.md", "| 14 / **39** |", "| 21 / **50** |", 1),
    ("community/README.zh.md", "| 50 个文件 · 37 592 行 |", "| 67 个文件 · 52 527 行 |", 1),
]


def main() -> int:
    dry = "--dry" in sys.argv
    texts: dict[str, str] = {}
    ok = True

    for name, old, new, expected in EDITS:
        if name not in texts:
            texts[name] = (REPO / name).read_text(encoding="utf-8")
        count = texts[name].count(old)
        if count != expected:
            print(f"  ОТКАЗ {name}: {old[:50]!r} встречается {count} раз, ожидалось {expected}")
            ok = False
            continue
        texts[name] = texts[name].replace(old, new)
        print(f"  {name}: {old[:48]!r} → {new[:48]!r} (×{count})")

    if not ok:
        print("ИТОГ: есть отказы, файлы не записаны")
        return 1

    for name, text in texts.items():
        path = REPO / name
        if dry:
            print(f"  [dry] {name}: {len(text.encode('utf-8'))} б")
            continue
        before = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        path.write_bytes(text.encode("utf-8"))
        after = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
        print(f"  записано {name}: {before} → {after}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
