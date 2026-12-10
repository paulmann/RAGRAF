"""Что найдёт расширенный обход копий: те же маски, корни как в новой проверке."""
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
EXCL = re.compile(
    r"\\(?:\.git|\.zwork|\.dev_agent|\.venv|\.tools|\.ort_gpu_probe|\.staging|\.ragraf|"
    r"node_modules|vendor|bower_components|__pycache__|workspace|archive)\\", re.IGNORECASE)
NAME = re.compile(r"\.(bak|orig|old|save|before|after)(\.|$)|\.bak-", re.IGNORECASE)
ROOTS = ("src", "tools", "tests", "scripts", "docs", "harness", "config", "catalog", "admin")
RULES = (
    ("config", re.compile(r"\.yaml\.bak\.\d{8}-\d{6}-[a-z]+$", re.IGNORECASE)),
    ("catalog", re.compile(r"\.json\.bak(-|\.)", re.IGNORECASE)),
)


def main() -> int:
    hits = []
    for rel_root in ROOTS:
        base = ROOT / rel_root
        if not base.exists():
            print(f"нет корня: {rel_root}")
            continue
        for p in base.rglob("*"):
            if not p.is_file() or EXCL.search(str(p)):
                continue
            if not NAME.search(p.name):
                continue
            hits.append(str(p.relative_to(ROOT)).replace("\\", "/"))
    root_files = [p.name for p in ROOT.iterdir()
                  if p.is_file() and NAME.search(p.name) and not EXCL.search(str(p))]
    hits += root_files

    declared, undeclared = [], []
    for rel in sorted(hits):
        rule = next((r for r in RULES
                     if rel.lower().startswith(r[0] + "/") and r[1].search(Path(rel).name)), None)
        (declared if rule else undeclared).append(rel)

    print(f"копий в расширенном обходе: {len(hits)}")
    print(f"  объявлено правилом: {len(declared)}")
    print(f"  не объявлено: {len(undeclared)}")
    for rel in undeclared:
        print(f"   НАХОДКА  {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
