"""Точечная замена configPath в патче профиля песочницы (для проверки)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

patch = Path(sys.argv[1])
target = sys.argv[2]
text = patch.read_text(encoding="utf-8")
text, count = re.subn(r"(?m)^(\s*configPath:\s*).*$", lambda m: m.group(1) + target, text)
patch.write_text(text, encoding="utf-8", newline="\n")
print(f"заменено строк configPath: {count}")
for line in text.splitlines():
    if "configPath" in line:
        print("  " + line.strip())
