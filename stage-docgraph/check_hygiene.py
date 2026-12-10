# -*- coding: utf-8 -*-
"""Гигиена текста: BOM и CRLF у всех файлов, которых касалась правка этапа 1."""

from __future__ import annotations

from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")

FILES = (
    "src/ragraf/llm.py",
    "src/ragraf/docgraph.py",
    "src/ragraf/settings.py",
    "src/ragraf/store.py",
    "src/ragraf/cli.py",
    "src/ragraf/drift.py",
    "tools/check_all.py",
    "tests/test_docgraph_foundation.py",
    "docs/03_implementation/DOCGRAPH-FOUNDATION.md",
    "docs/AGENTS-context.md",
    "docs/00_plan/PLAN.md",
    "docs/00_plan/PLAN-AGENT-INTEGRATIONS.md",
    "README.md",
    "AGENTS.md",
    "docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
    "docs/03_implementation/HARNESS_INTEGRATION.md",
    "docs/03_implementation/AUTOCLAW_INTEGRATION.md",
)


def main() -> int:
    bad: list[str] = []
    for name in FILES:
        path = LIVE / name
        data = path.read_bytes()
        bom = data[:3] == b"\xef\xbb\xbf"
        crlf = b"\r\n" in data
        mark = []
        if bom:
            mark.append("BOM")
        if crlf:
            mark.append("CRLF")
        if mark:
            bad.append(f"{name}: {', '.join(mark)}")
        print(f"  {';'.join(mark) if mark else 'чисто':10s} {name} ({len(data)} б)")
    print()
    if bad:
        print("ТРЕБУЮТ ЧИСТКИ:")
        for item in bad:
            print("  " + item)
        return 1
    print("все файлы: BOM=False, CRLF=False")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
