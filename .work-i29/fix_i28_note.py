#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Правка заметки этапа И28: её голова публикации не должна переписываться этапом И29.

Дефект найден замером: перевод адресов строк таблицы на новую голову заменил номер и
в исторической заметке И28, из-за чего она стала утверждать, что её таблица
пересчитана на голове 600c2cf. Это ложь об истории: И28 пересчитал её на 4079744.
Правка возвращает заметке её собственную голову, адреса строк таблицы остаются на
новой.
"""

from pathlib import Path

DOC = Path(r"C:\AutoClaw\RAGRAF\docs\03_implementation\RELEASE-SOURCES.md")
HEAD_I29 = "600c2cf6f1b9c3f2ec63a795b72ee8032307f0a7"
HEAD_I28 = "407974446ee0c3246f97b6b861dc3637f892e55f"
MARK = "> **Изменение 27.10.2026 (этап И28).**"

text = DOC.read_text(encoding="utf-8")
start = text.index(MARK)
end = text.index("\n\n", start)
block = text[start:end]

if "таблица пересчитана на голове публикации\n> `" not in block:
    raise SystemExit("ОСТАНОВ: заметка И28 не в ожидаемой форме — разбор не тот")
if HEAD_I29 not in block:
    raise SystemExit("ОСТАНОВ: в заметке И28 нет головы И29 — править нечего")

fixed = block.replace(HEAD_I29, HEAD_I28)
if fixed == block:
    raise SystemExit("ОСТАНОВ: замена не изменила блок")
DOC.write_text(text[:start] + fixed + text[end:], encoding="utf-8", newline="\n")
print("заметка этапа И28 вернула свою голову публикации 4079744…")
