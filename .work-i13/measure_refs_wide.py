"""Широкий замер ссылок «файл:строка»: все .md проекта, кроме исторических отчётов.

Печатает по документам: сколько ссылок, сколько неверных. Нужен, чтобы выбрать
явный список документов текущего состояния для проверки.
"""
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

REF = re.compile(
    r"(?<![\w/\\])((?:[\w.\-]+[/\\])*[\w.\-]+\.(?:py|ps1|psm1|md|yaml|yml|json|toml|sql|sh|cs|php))"
    r":(\d+)(?:-(\d+))?"
)
EXCL_DIRS = {"node_modules", ".git", ".ragraf", ".staging", ".venv", "vendor", "workspace",
             ".zwork", ".dev_agent", ".tools", ".ort_gpu_probe", "archive", "site-packages"}


def docs():
    seen = set()
    for p in ROOT.rglob("*.md"):
        if p in seen:
            continue
        seen.add(p)
        if any(part in EXCL_DIRS for part in p.relative_to(ROOT).parts):
            continue
        yield p


def main() -> int:
    rows = []
    failures = []
    for p in sorted(docs()):
        rel = str(p.relative_to(ROOT)).replace("\\", "/")
        text = p.read_text(encoding="utf-8", errors="replace")
        n = 0
        bad = 0
        for lineno, line in enumerate(text.splitlines(), 1):
            for m in REF.finditer(line):
                n += 1
                target_rel, first, last = m.group(1), int(m.group(2)), m.group(3)
                target = ROOT / target_rel.replace("\\", "/")
                if not target.exists():
                    bad += 1
                    failures.append((rel, lineno, m.group(0), "файла нет"))
                    continue
                count = len(target.read_text(encoding="utf-8", errors="replace").splitlines())
                lastn = int(last) if last else first
                if first < 1 or lastn > count:
                    bad += 1
                    failures.append((rel, lineno, m.group(0), f"строк в файле {count}"))
        if n:
            rows.append((rel, n, bad))

    print("документов со ссылками:", len(rows))
    for rel, n, bad in rows:
        flag = "  ← неверных " + str(bad) if bad else ""
        print(f"   {n:>4}  {rel}{flag}")
    print("неверных всего:", len(failures))
    for rel, lineno, ref, why in failures:
        print(f"   {rel}:{lineno}  {ref}  — {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
