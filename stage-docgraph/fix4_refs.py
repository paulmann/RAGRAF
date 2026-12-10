# -*- coding: utf-8 -*-
"""Правка номеров строк в документах после вставки кода этапа 4.

Почему это нужно. Вставка `_apply_levels` в `facade.py` сдвинула номера строк, и
ссылки вида `src/ragraf/facade.py:NNNN` в документах стали указывать не туда.
Проверка `check_line_refs` поймала 11 таких ссылок — это её работа, а не поломка.

Порядок: сначала проверяется, что на НОВОМ номере стоит нужное утверждение (иначе
правка была бы подгонкой числа), и только потом номер записывается. Каждая замена —
ровно одно вхождение в своём файле.

Сдвиги замерены, а не угаданы:

  facade.py   +3 до вставки метода (сигнатура `op_search`, проверка режима), затем
              +241 сам метод: всё, что выше ~4046, сдвинулось на 3, что ниже — на 244;
  cli.py      +4 (`MODE_CHOICES`, `MODE_DEFAULT_BY_OP`, строка разбора);
  mcp_server  +8 (поле `mode` в схеме инструмента).
"""

from __future__ import annotations

import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")

#: файл документа -> [(старый фрагмент, новый фрагмент, что обязано стоять на новом номере)]
EDITS: dict[str, list[tuple[str, str, str, str]]] = {
    "AGENTS.md": [
        ("`src/ragraf/cli.py:389`", "`src/ragraf/cli.py:393`", "src/ragraf/cli.py",
         "record_index_run"),
    ],
    "docs/AGENTS-context.md": [
        ("(`src/ragraf/facade.py:932`)", "(`src/ragraf/facade.py:935`)",
         "src/ragraf/facade.py", "def _install_guard"),
        ("(`src/ragraf/facade.py:592` — сам конверт", "(`src/ragraf/facade.py:595` — сам конверт",
         "src/ragraf/facade.py", "class Envelope"),
        ("`:2250` — единая точка сборки", "`:2253` — единая точка сборки",
         "src/ragraf/facade.py", "def make_env"),
        ("обёрток (`src/ragraf/facade.py:991`)", "обёрток (`src/ragraf/facade.py:994`)",
         "src/ragraf/facade.py", "def _install_edition_gate"),
        ("(`src/ragraf/facade.py:742`)", "(`src/ragraf/facade.py:745`)",
         "src/ragraf/facade.py", "Все операции чтения. Индекс не изменяется"),
        ("(`src/ragraf/facade.py:6352` — запись в `calibration`, `:6435` — фиксация)",
         "(`src/ragraf/facade.py:6596` — запись в `calibration`, `:6599` — фиксация)",
         "src/ragraf/facade.py", "INSERT INTO calibration"),
        ("(`_OUTPUT_SCHEMA`, `src/ragraf/mcp_server.py:1944`)",
         "(`_OUTPUT_SCHEMA`, `src/ragraf/mcp_server.py:1952`)",
         "src/ragraf/mcp_server.py", "_OUTPUT_SCHEMA"),
        ("(`src/ragraf/cli.py:33`, `:533-536`)", "(`src/ragraf/cli.py:33`, `:533-540`)",
         "src/ragraf/cli.py", "return EXIT_UNAVAILABLE"),
        ("`facade.op_db_drift` (`src/ragraf/facade.py:1451`)",
         "`facade.op_db_drift` (`src/ragraf/facade.py:1454`)",
         "src/ragraf/facade.py", "def op_db_drift"),
        ("(`src/ragraf/facade.py:1484`)", "(`src/ragraf/facade.py:1487`)",
         "src/ragraf/facade.py", "drift_note = str("),
    ],
}


def line_at(path: Path, number: int) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not 0 < number <= len(lines):
        return ""
    return lines[number - 1]


def main() -> int:
    problems: list[str] = []
    for document, edits in EDITS.items():
        doc = LIVE / document
        text = doc.read_text(encoding="utf-8")
        for old, new, target, feature in edits:
            if text.count(new) == 1 and text.count(old) == 0:
                print(f"  {document}: уже {new!r} — пропуск")
                continue
            if text.count(old) != 1:
                problems.append(f"{document}: {old!r} встречается {text.count(old)} раз(а)")
                continue
            # Проверка смысла: на новом номере обязано стоять нужное утверждение.
            digits = "".join(ch for ch in new.split(":")[-1].split("`")[0].split(")")[0]
                             if ch.isdigit() or ch == "-")
            first = int(digits.split("-")[0]) if digits else 0
            snippet = line_at(LIVE / target, first)
            if feature not in snippet:
                problems.append(f"{document}: на {target}:{first} нет {feature!r} "
                                f"(там: {snippet.strip()[:60]!r})")
                continue
            text = text.replace(old, new, 1)
            print(f"  {document}: {old} → {new}")
        doc.write_text(text, encoding="utf-8", newline="\n")

    if problems:
        print("\nНЕ ИСПРАВЛЕНО:")
        for item in problems:
            print(f"  - {item}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
