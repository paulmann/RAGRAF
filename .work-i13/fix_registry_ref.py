"""Адрес реестра проверок берётся из самого чекера, а не из памяти.

Правка чекера сдвигает строку реестра — за одну сессию это случилось дважды
(2426 → 2578 → 2631). Скрипт считает адрес по файлу и переписывает ссылки в тех
абзацах, где речь идёт о числе проверок. Ссылка на исторический пример
(`:2386` — «указывала в пустую строку») стоит в другом абзаце и не трогается.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
CHECKER = ROOT / "tools/Invoke-ProjectDoctrine.ps1"
DOCS = ("AGENTS.md", "docs/AGENTS-context.md")
PATTERN = re.compile(r"(Invoke-ProjectDoctrine\.ps1:)(\d+)(`)")


def main() -> int:
    lines = CHECKER.read_text(encoding="utf-8").splitlines()
    hits = [index + 1 for index, line in enumerate(lines)
            if line.startswith("$script:CheckFunctions = @(")]
    if len(hits) != 1:
        print(f"ОТКАЗ: реестр проверок найден {len(hits)} раз")
        return 1
    actual = hits[0]
    print(f"  реестр проверок: строка {actual}")

    for name in DOCS:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        paragraphs = text.split("\n\n")
        changed = 0
        for index, paragraph in enumerate(paragraphs):
            if "Invoke-ProjectDoctrine.ps1:" not in paragraph:
                continue
            if "проверок" not in paragraph and "CheckFunctions" not in paragraph:
                continue
            paragraphs[index], count = PATTERN.subn(
                lambda m: f"{m.group(1)}{actual}{m.group(3)}", paragraph)
            changed += count
        if changed == 0:
            print(f"  {name}: ссылка не найдена — проверить вручную")
            continue
        new_text = "\n\n".join(paragraphs)
        if new_text == text:
            print(f"  {name}: ссылки уже верны ({actual}), осмотрено {changed}")
            continue
        path.write_bytes(new_text.encode("utf-8"))
        print(f"  {name}: адрес реестра приведён к {actual} ({changed} ссылок)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
