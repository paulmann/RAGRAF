"""Три ложных FAIL из-за падежа и сдвига строк — исправление по свойству.

1. `tests/test_quality_loop.py:850` искал буквально `(\\d+)\\s+проверок`, а шапка
   теперь говорит «31 проверка» — правильная форма русского языка. Правило
   переписано на любую форму слова «проверка», как и в чекере.
2. Две ссылки `tools/Invoke-ProjectDoctrine.ps1:2753` вели на строку, которая
   сдвинулась после вставки 31-й проверки: реестр теперь на 2814. Ссылка — это
   адрес ФАКТА, поэтому правится адрес, а не текст утверждения.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOCTRINE = ROOT / "tools/Invoke-ProjectDoctrine.ps1"


def main() -> int:
    registry_line = None
    for number, line in enumerate(DOCTRINE.read_text(encoding="utf-8").splitlines(), 1):
        if line.startswith("$script:CheckFunctions = @("):
            registry_line = number
            break
    if registry_line is None:
        print("ОТКАЗ: строка реестра проверок не найдена")
        return 1
    print(f"  реестр проверок: tools/Invoke-ProjectDoctrine.ps1:{registry_line}")

    quality = ROOT / "tests/test_quality_loop.py"
    text = quality.read_text(encoding="utf-8")
    old = 'stated = re.findall(r"(\\d+)\\s+проверок", header.group(1)) if header else []'
    new = 'stated = re.findall(r"(\\d+)\\s+проверк[а-я]{0,2}", header.group(1)) if header else []'
    if text.count(old) == 1:
        quality.write_bytes(text.replace(old, new).encode("utf-8"))
        print("  test_quality_loop.py: разбор читает любую форму слова «проверка»")
    elif new in text:
        print("  test_quality_loop.py: уже исправлено")
    else:
        print("ОТКАЗ: шаблон в test_quality_loop.py не найден")
        return 1

    for name in ("AGENTS.md", "docs/AGENTS-context.md"):
        path = ROOT / name
        body = path.read_text(encoding="utf-8")
        old_ref = "tools/Invoke-ProjectDoctrine.ps1:2753"
        if old_ref not in body:
            print(f"  {name}: ссылки на 2753 нет")
            continue
        body = body.replace(old_ref, f"tools/Invoke-ProjectDoctrine.ps1:{registry_line}")
        path.write_bytes(body.encode("utf-8"))
        print(f"  {name}: ссылка 2753 → {registry_line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
