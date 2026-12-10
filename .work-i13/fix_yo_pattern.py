"""Образец снимка: «рёбер», а не «ребр».

Измерено прогоном: шаблон `ребр` не совпадает со словом «рёбер» (буква «ё» — не
«е»), поэтому проверка объявила, что README не называет ревизию, — при том что
называет. Класс тот же, что у проверки написания: шаблон, не совпавший с
текстом, молча закрывает проверку. Замена — `р[её]б\\w*`.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

# PowerShell: в файле одна обратная косая черта.
PS_OLD = r"([\d ]+?)\s*ребр')"
PS_NEW = r"([\d ]+?)\s*р[её]б\w*')"
# Python-тест: тот же образец записан двойными косами (сырая строка).
TEST_OLD = r'([\\d ]+?)\\s*ребр", readme_text)'
TEST_NEW = r'([\\d ]+?)\\s*р[её]б\\w*", readme_text)'

TARGETS = {
    "tools/Invoke-ProjectDoctrine.ps1": (PS_OLD, PS_NEW),
    "tests/test_quality_loop.py": (TEST_OLD, TEST_NEW),
}


def main() -> int:
    for name, (old, new) in TARGETS.items():
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ {name}: фрагмент встречается {count} раз: {old!r}")
            return 1
        path.write_bytes(text.replace(old, new).encode("utf-8"))
        print(f"  {name}: образец слова «рёбер» исправлен")
    return 0


if __name__ == "__main__":
    sys.exit(main())
