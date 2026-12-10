#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Адреса строк обвязки таблицы источников — на голову, названную в шапке.

Правило проверки (`tools/check_community_wrapper.py`, строка 245): каждая строка
обвязки обязана содержать коммит, названный в шапке документа. Правило касается
строк обвязки (community/**); строки `scripts/**` живут своим адресом и не
переписываются — их проверка не спрашивает.

Заметки прошлых этапов НЕ трогаются: они хранят свои головы, и это их смысл.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
DOC = LIVE / "docs" / "03_implementation" / "RELEASE-SOURCES.md"
HEADER_COMMIT = re.compile(r"Публичный\s+`main`\s+на\s+момент\s+сверки:[^\n]{0,40}?([0-9a-f]{40})")
WRAPPER_ROW = re.compile(r"^\| community/(?P<rest>[^|]+?) \| (?P<pre>https://github\.com/paulmann/RAGRAF/blob/)(?P<commit>[0-9a-f]{40})(?P<post>/[^|]+) \|")


def main() -> int:
    apply = "--apply" in sys.argv
    text = DOC.read_text(encoding="utf-8")
    match = HEADER_COMMIT.search(text)
    if not match:
        print("ОСТАНОВ: шапка документа не называет коммит публичного main")
        return 1
    head = match.group(1)
    lines = text.splitlines(keepends=True)
    changed = 0
    for index, line in enumerate(lines):
        row = WRAPPER_ROW.match(line.rstrip("\n"))
        if not row or row.group("commit") == head:
            continue
        lines[index] = line.replace(row.group("commit"), head, 1)
        changed += 1
        print(f"  community/{row.group('rest')}: {row.group('commit')[:12]}… → {head[:12]}…")
    print(f"голова шапки: {head}; строк обвязки переведено: {changed}")
    if apply and changed:
        DOC.write_text("".join(lines), encoding="utf-8", newline="")
        print("записано")
    elif not apply:
        print("сухой прогон (--apply)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
