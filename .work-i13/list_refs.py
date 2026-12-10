"""Ссылки «файл:строка» в документах текущего состояния с окрестным текстом.

Нужен, чтобы: (1) увидеть уже неверные, (2) объявить пары «документ → объект».
"""
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

SCOPE = [
    "AGENTS.md",
    "AGENTS-TRAPS.md",
    "docs/AGENTS-context.md",
    "docs/02_architecture/ARCHITECTURE.md",
    "docs/03_implementation/HARNESS_INTEGRATION.md",
    "docs/03_implementation/RELEASE-SOURCES.md",
    "docs/skills/ragraf-core/SKILL.md",
    "docs/skills/ragraf-core/reference/repair.md",
    "harness/skills/ragraf-core/reference/repair.md",
]

REF = re.compile(
    r"(?<![\w/\\])((?:[\w.\-]+[/\\])*[\w.\-]+\.(?:py|ps1|psm1|md|yaml|yml|json|toml|sql|sh|cs|php))"
    r":(\d+)(?:-(\d+))?"
)


def main() -> int:
    total = 0
    for doc in SCOPE:
        p = ROOT / doc
        if not p.exists():
            print(f"НЕТ: {doc}")
            continue
        print(f"\n### {doc}")
        for lineno, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            hits = [m.group(0) for m in REF.finditer(line)]
            if not hits:
                continue
            total += len(hits)
            snippet = line.strip()
            if len(snippet) > 110:
                snippet = snippet[:110] + "…"
            print(f"  {lineno:>5}  {', '.join(hits):<45} | {snippet}")
    print(f"\nвсего ссылок: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
