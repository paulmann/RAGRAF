# -*- coding: utf-8 -*-
"""Подсадка X14: убрать index_rev из вырезаемых — свойство 1 обязано упасть."""
import pathlib
import shutil
import subprocess
import sys

target = pathlib.Path("src/ragraf/pin.py")
backup = pathlib.Path(".work/pin.py.x14bak")
shutil.copy2(target, backup)
text = target.read_text(encoding="utf-8")
needle = '    "index_rev", "freshness", "drift", "capability", "edition", "features",'
replacement = '    "freshness", "drift", "capability", "edition", "features",'
assert text.count(needle) == 1, "якорь списка не найден один раз"
target.write_text(text.replace(needle, replacement), encoding="utf-8", newline="\n")
print("подсадка внесена")
try:
    done = subprocess.run([sys.executable, "tests/test_contract_pin.py"],
                          capture_output=True, text=True, check=False)
    out = done.stdout or ""
    fails = [line.strip() for line in out.splitlines() if "[FAIL]" in line]
    итог = [line for line in out.splitlines() if "ИТОГ" in line]
    print("вердикт:", итог[-1] if итог else "(нет)")
    print("провалов:", len(fails))
    for line in fails[:5]:
        print("   ", line[:140])
finally:
    shutil.copy2(backup, target)
    backup.unlink()
    print("исходник восстановлен, байт:", target.stat().st_size)
