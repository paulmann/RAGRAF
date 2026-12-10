# -*- coding: utf-8 -*-
"""Подсадка X12: убрать вызов ворот из release.py — набор обязан упасть."""
import pathlib
import shutil
import subprocess
import sys

target = pathlib.Path("tools/release/release.py")
backup = target.with_suffix(".py.x12bak")
shutil.copy2(target, backup)
text = target.read_text(encoding="utf-8")
needle = """    gate_code, gate_output = gate(source, previous, allowed, break_reason, manifest)
    if gate_code != 0:"""
assert text.count(needle) == 1, "якорь не найден один раз"
broken = text.replace(needle, """    gate_code, gate_output = 0, "ворота не вызывались"
    if gate_code != 0:""")
target.write_text(broken, encoding="utf-8", newline="\n")
print("подсадка внесена")
try:
    done = subprocess.run([sys.executable, "tests/test_contract_pin.py"],
                          capture_output=True, text=True, check=False)
    tail = [line for line in (done.stdout or "").splitlines() if "ИТОГ" in line or "FAIL," in line]
    fails = [line for line in (done.stdout or "").splitlines() if "[FAIL]" in line]
    print("вердикт:", tail[-1] if tail else "(нет строки ИТОГ)")
    print("провалов:", len(fails))
    for line in fails[:6]:
        print("  ", line.strip()[:120])
finally:
    shutil.copy2(backup, target)
    backup.unlink()
    print("исходник восстановлен, байт:", target.stat().st_size)
