#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер следующего слоя (для промта этапа И32): СТРОКИ СПИСКОВ.

Считает пункты маркированных и нумерованных списков вне блоков ограждения,
число списков, число пунктов с защищёнными частями (код, число, ссылка) и
сравнивает счёт с основным документом. Ничего не проверяет и не меняет.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\AutoClaw\RAGRAF")
FENCE = re.compile(r"^\s*(```|~~~)")
BULLET = re.compile(r"^(?P<indent>\s*)(?P<marker>[-*+]|\d+[.)])\s+(?P<body>\S.*)$")
CODE = re.compile(r"`[^`]+`")
NUMBER = re.compile(r"(?<!\d)\d+(?:[ \u00a0]\d{3})*(?:[.,]\d+)?(?!\d)")
LINK = re.compile(r"\]\(([^)]*)\)")


def scan(text: str) -> dict:
    in_fence = False
    items: list[tuple[int, str, str]] = []  # (строка, маркер, текст)
    ordered = 0
    current_section = ""
    sections: dict[str, int] = {}
    for number, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("#"):
            current_section = line.strip("# ").strip()[:48]
            continue
        match = BULLET.match(line)
        if not match:
            continue
        marker = match.group("marker")
        if marker[0].isdigit():
            ordered += 1
        items.append((number, marker, match.group("body")))
        sections[current_section] = sections.get(current_section, 0) + 1
    with_code = sum(1 for _, _, body in items if CODE.search(body))
    with_number = sum(1 for _, _, body in items
                      if NUMBER.search(CODE.sub(" ", body)))
    with_link = sum(1 for _, _, body in items if LINK.search(body))
    return {"items": items, "count": len(items), "ordered": ordered,
            "bullet": len(items) - ordered, "with_code": with_code,
            "with_number": with_number, "with_link": with_link, "sections": sections}


def main() -> int:
    states = json.loads((ROOT / "docs/03_implementation/translations.json")
                        .read_text(encoding="utf-8"))["states"]
    base = scan((ROOT / "README.md").read_text(encoding="utf-8"))
    print(f"README.md: пунктов {base['count']} (маркированных {base['bullet']}, "
          f"нумерованных {base['ordered']}), с кодом {base['with_code']}, "
          f"с числом {base['with_number']}, со ссылкой {base['with_link']}, "
          f"разделов со списками {len(base['sections'])}")
    top = sorted(base["sections"].items(), key=lambda item: -item[1])[:6]
    for name, count in top:
        print(f"   {count:3} — {name}")
    for state in states:
        path = ROOT / state["path"]
        other = scan(path.read_text(encoding="utf-8"))
        print(f"--- {state['language']}: пунктов {other['count']} "
              f"(маркированных {other['bullet']}, нумерованных {other['ordered']}), "
              f"с кодом {other['with_code']}, с числом {other['with_number']}, "
              f"со ссылкой {other['with_link']}: расхождение пунктов "
              f"{other['count'] - base['count']:+d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
