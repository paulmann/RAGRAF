"""test_documented_numbers: числа-приманки берутся из замера, а не из литерала.

Измеренный дефект: проверка подсаживала в песочницу литерал «**70 operations**».
После X4 поверхность стала 71, replace не срабатывал, и четыре свойства падали не
потому, что генератор сломан, а потому, что тест держал прежнее число. Числа — это
данные: приманка считается от того же замера, что и ожидание.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_documented_numbers.py")
text = p.read_text(encoding="utf-8")

old = '''    readme_path = root / "README.md"
    original = readme_path.read_text(encoding="utf-8")
    broken = original.replace("<!-- surface:figures -->**70 operations**",
                              "<!-- surface:figures -->**69 operations**", 1)
    check(broken != original, "в песочнице есть размеченный абзац чисел")'''
new = '''    readme_path = root / "README.md"
    original = readme_path.read_text(encoding="utf-8")
    # Приманка считается ОТ ЗАМЕРА: число поверхности меняется от этапа к этапу,
    # и литерал в наборе превращал бы изменение числа в ложный провал.
    ops_now = int(counts_live.get("facade_ops") or 0)
    marker_ok = f"<!-- surface:figures -->**{ops_now} operations**"
    marker_bad = f"<!-- surface:figures -->**{ops_now - 1} operations**"
    broken = original.replace(marker_ok, marker_bad, 1)
    check(broken != original, "в песочнице есть размеченный абзац чисел")'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

old2 = '''    check(any("69" in item and "70" in item for item in findings),
          "находка называет ожидаемое и фактическое", str(findings[:2]))'''
new2 = '''    check(any(str(ops_now - 1) in item and str(ops_now) in item for item in findings),
          "находка называет ожидаемое и фактическое", str(findings[:2]))'''
assert text.count(old2) == 1
text = text.replace(old2, new2, 1)

old3 = '''    check("<!-- surface:figures -->**70 operations**" in fixed,
          "в документе снова число из кода")'''
new3 = '''    check(marker_ok in fixed, "в документе снова число из кода")'''
assert text.count(old3) == 1
text = text.replace(old3, new3, 1)

p.write_text(text, encoding="utf-8", newline="\n")
print("test_documented_numbers: приманки считаются от замера")
