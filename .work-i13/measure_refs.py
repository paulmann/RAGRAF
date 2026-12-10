"""Инвентарь ссылок «файл:строка» в документах и проверка их существования.

ПРОМТ-И13, п.3: класс «документ указывает в пустоту» должен ловиться проверкой.
"""
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

# Документы текущего состояния: те, что читает агент, принимая решение.
DOCS = [
    "README.md",
    "README.ru.md",
    "AGENTS.md",
    "AGENTS-TRAPS.md",
    "docs/AGENTS-context.md",
    "docs/03_implementation/INTEGRATION.md",
    "docs/03_implementation/ARCHITECTURE.md",
    "docs/02_architecture/ARCHITECTURE.md",
    "docs/02_architecture/TZ.md",
    "docs/02_architecture/ACCEPTANCE.md",
    "docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
    "docs/03_implementation/AUTOCLAW_INTEGRATION.md",
    "docs/03_implementation/HARNESS_INTEGRATION.md",
    "docs/03_implementation/SECRETS-VAULT.md",
    "docs/03_implementation/LICENSING.md",
]

# путь:строка или путь:строка-строка. Путь — с расширением, без пробелов.
REF = re.compile(
    r"(?<![\w/\\])((?:[\w.\-]+[/\\])*[\w.\-]+\.(?:py|ps1|psm1|md|yaml|yml|json|toml|sql|sh|cs|php))"
    r":(\d+)(?:-(\d+))?"
)

# Строки, где ссылка — иллюстрация формата, а не адрес факта.
ILLUSTRATIVE = re.compile(r"`файл:строка`|`path:line`|файл:строка")


def main() -> int:
    total = 0
    bad = []
    per_doc = []
    for doc in DOCS:
        p = ROOT / doc
        if not p.exists():
            print(f"НЕТ ДОКУМЕНТА: {doc}")
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        n = 0
        for lineno, line in enumerate(lines, 1):
            for m in REF.finditer(line):
                total += 1
                n += 1
                rel, first, last = m.group(1), int(m.group(2)), m.group(3)
                target = ROOT / rel.replace("\\", "/")
                if not target.exists():
                    bad.append((doc, lineno, m.group(0), "файла нет"))
                    continue
                try:
                    count = len(target.read_text(encoding="utf-8", errors="replace").splitlines())
                except OSError as exc:
                    bad.append((doc, lineno, m.group(0), f"не читается: {exc}"))
                    continue
                lastn = int(last) if last else first
                if first < 1 or lastn > count:
                    bad.append((doc, lineno, m.group(0), f"строк в файле {count}"))
        per_doc.append((doc, n))

    print("ссылок с строкой всего:", total)
    for doc, n in per_doc:
        print(f"   {n:>4}  {doc}")
    print(f"неверных: {len(bad)}")
    for doc, lineno, ref, why in bad:
        print(f"   {doc}:{lineno}  {ref}  — {why}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
