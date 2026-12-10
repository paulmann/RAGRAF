# -*- coding: utf-8 -*-
"""Порядок строк в таблице «Чем проверено» документа этапа 4.

Строка про `themes` без модели встала последней, после раздела 7, и читалась как
приложение к другому разделу. Она относится к разделу 4 — переносится туда, к своему
месту, и нумерация разделов остаётся возрастающей.
"""

from __future__ import annotations

import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
DOC = LIVE / "docs" / "03_implementation" / "DOCGRAPH-SEARCH.md"

LAST = "| 7 | `themes` говорит, что тем ещё нет, и когда они появятся |\n"
ORPHAN = "| 4 | `themes` без модели называет слой, а не ненастроенный LLM |\n"
ANCHOR = "| 4 | пустой слой назван `layer_empty`, отсутствие издания — `edition` |\n"


def main() -> int:
    text = DOC.read_text(encoding="utf-8")
    if text.count(ORPHAN) != 1:
        print(f"  строка-сирота: вхождений {text.count(ORPHAN)} — пропуск")
        return 0
    if text.count(ANCHOR) != 1:
        raise SystemExit(f"якорь раздела 4: вхождений {text.count(ANCHOR)}")
    if text.count(LAST) != 1:
        raise SystemExit(f"строка раздела 7: вхождений {text.count(LAST)}")
    text = text.replace(ORPHAN, "", 1)
    text = text.replace(
        ANCHOR,
        ANCHOR + "| 4.5 | `themes` без модели называет слой, а не ненастроенный LLM |\n",
        1,
    )
    DOC.write_text(text, encoding="utf-8", newline="\n")
    print("  DOCGRAPH-SEARCH.md: строка про themes встала к разделу 4 (как 4.5)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
