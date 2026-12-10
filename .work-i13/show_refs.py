"""Печать фактического содержимого по ссылкам «файл:строка» — чтобы объявить ожидания.

Для каждой ссылки в документе печатаются первые строки диапазона: так видно,
попадает ли ссылка в объявленный объект.
"""
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOC = sys.argv[1] if len(sys.argv) > 1 else "AGENTS.md"

REF = re.compile(
    r"(?<![\w/\\])((?:[\w.\-]+[/\\])*[\w.\-]+\.(?:py|ps1|psm1|md|yaml|yml|json|toml|sql|sh|cs|php))"
    r":(\d+)(?:-(\d+))?"
)


def main() -> int:
    p = ROOT / DOC
    cache = {}
    for lineno, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        for m in REF.finditer(line):
            rel, first, last = m.group(1), int(m.group(2)), m.group(3)
            target = ROOT / rel.replace("\\", "/")
            print(f"\n--- {DOC}:{lineno} → {m.group(0)}")
            if not target.exists():
                print("    ФАЙЛА НЕТ")
                continue
            if target not in cache:
                cache[target] = target.read_text(encoding="utf-8", errors="replace").splitlines()
            body = cache[target]
            span = [first] if not last else [first, min(int(last), first + 2)]
            hi = span[-1]
            for i in range(first, min(hi, len(body)) + 1):
                print(f"    {i:>5}: {body[i - 1][:120]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
