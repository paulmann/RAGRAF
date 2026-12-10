# -*- coding: utf-8 -*-
"""Абзац у таблицы источников: не повторять хэш головы, а ссылаться на заголовок.

Причина: таблица пересчитывается ПОСЛЕ коммита, поэтому её собственный коммит
сдвигает `main`. Хэш, вписанный в абзац, устаревал бы от самой правки; хэш
в заголовке — измеренное значение на момент сверки, и оно остаётся верным.
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

REPO = Path(os.environ.get("RAGRAF_ROOT", r"C:\AutoClaw\RAGRAF"))
DOC = REPO / "docs/03_implementation/RELEASE-SOURCES.md"

OLD = ("Таблица пересчитана **после** публикации 0.4.0 (голова `18d7bfe`): все 23 строки\n"
       "совпадают с публичным `main` побайтово, расхождений нет.")
NEW = ("Таблица пересчитана **после** публикации 0.4.0, и голова сверки названа в заголовке\n"
       "раздела выше: все 23 строки совпадают с публичным `main` побайтово, расхождений нет.\n"
       "Хэш в абзаце не повторяется намеренно: пересчёт идёт после коммита, поэтому сам\n"
       "коммит таблицы сдвигает `main` — вписанное здесь значение устаревало бы от правки\n"
       "того же файла.")


def main() -> int:
    dry = "--dry" in sys.argv
    text = DOC.read_text(encoding="utf-8")
    count = text.count(OLD)
    if count != 1:
        print(f"ОТКАЗ: анкор встречается {count} раз")
        return 1
    if dry:
        print("[dry] анкор найден один раз")
        return 0
    before = hashlib.sha256(DOC.read_bytes()).hexdigest()[:12]
    DOC.write_bytes(text.replace(OLD, NEW).encode("utf-8"))
    print(f"  {DOC.name}: {before} → {hashlib.sha256(DOC.read_bytes()).hexdigest()[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
