# -*- coding: utf-8 -*-
"""Правка `run()` в verify_corruptions_i25.py: инструмент и корень — разные вещи.

Пустой вход проверяется ТЕМ ЖЕ инструментом (`sandbox/tools/check_translations.py`)
с `--root` пустого каталога; если выводить путь инструмента из корня, запуск
падает с кодом 2 («файла нет»), и провал выглядел бы как «не поймано».
"""
from __future__ import annotations

import io
from pathlib import Path

PATH = Path(__file__).resolve().parent / "verify_corruptions_i25.py"
text = io.open(PATH, encoding="utf-8").read()

old = '''def run(root: Path, strict: bool = False) -> tuple[int, list[str], str]:
    command = [sys.executable, str(root / "tools" / "check_translations.py"),
               "--root", str(root), "--project", str(PROJECT)]'''
new = '''def run(root: Path, strict: bool = False, tool: Path | None = None) -> tuple[int, list[str], str]:
    tool = tool or (SANDBOX / "tools" / "check_translations.py")
    command = [sys.executable, str(tool),
               "--root", str(root), "--project", str(PROJECT)]'''
assert old in text, "функция run() не найдена в ожидаемом виде"
text = text.replace(old, new, 1)
io.open(PATH, "w", encoding="utf-8", newline="\n").write(text)
print("записано")
