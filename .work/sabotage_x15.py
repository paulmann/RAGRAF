# -*- coding: utf-8 -*-
"""Подсадка X15: убрать запись истории в accept — свойство 4 обязано упасть."""
import pathlib
import shutil
import subprocess
import sys

target = pathlib.Path("src/ragraf/pin.py")
backup = pathlib.Path(".work/pin.py.x15bak")
shutil.copy2(target, backup)
text = target.read_text(encoding="utf-8")
needle = '''        if previous != fresh["value_hash"]:
            conn.execute(
                "INSERT INTO pin_history(op, kind, hash, approved_at, approved_by,"
                " note, previous_hash) VALUES(?,?,?,?,?,?,?)",
                (op, "sample", fresh["value_hash"], now, str(by).strip(),
                 str(note or ""), previous))'''
replacement = '''        if previous != fresh["value_hash"]:
            pass'''
assert text.count(needle) == 1, "якорь записи истории не найден один раз"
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
    for line in fails[:6]:
        print("   ", line[:140])
finally:
    shutil.copy2(backup, target)
    backup.unlink()
    print("исходник восстановлен, байт:", target.stat().st_size)
