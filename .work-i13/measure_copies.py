"""Инвентарь копий вне осмотра Test-SourceMaterialHygiene (ПРОМТ-И13, п.4).

Осматривает весь проект той же маской, что и чекер, но по ВСЕМ корням,
и делит найденное на «внутри обхода» и «вне обхода».
"""
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

EXCL = re.compile(
    r"\\(?:\.git|\.zwork|\.dev_agent|\.venv|\.tools|\.ort_gpu_probe|\.staging|"
    r"node_modules|vendor|bower_components|__pycache__|workspace)\\",
    re.IGNORECASE,
)
SCANNED_ROOTS = ("src", "tools", "tests", "scripts", "docs/skills", "harness/skills")
NAME = re.compile(r"\.(bak|orig|old|save|before|after)(\.|$)|\.bak-", re.IGNORECASE)


def is_scanned(rel: str) -> bool:
    low = rel.replace("\\", "/").lower()
    for root in SCANNED_ROOTS:
        r = root.lower()
        if low == r or low.startswith(r + "/"):
            return True
    return False


def main() -> int:
    hits = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if EXCL.search(str(path)):
            continue
        if not NAME.search(path.name):
            continue
        rel = str(path.relative_to(ROOT)).replace("\\", "/")
        hits.append((rel, path.stat().st_size, is_scanned(rel)))

    inside = sorted(h for h in hits if h[2])
    outside = sorted(h for h in hits if not h[2])
    print(f"всего копий по маске: {len(hits)}")
    print(f"внутри обхода чекера: {len(inside)}")
    for rel, size, _ in inside:
        print(f"   IN   {size:>8}  {rel}")
    print(f"вне обхода чекера: {len(outside)}")
    for rel, size, _ in outside:
        print(f"   OUT  {size:>8}  {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
