"""Три правки в preflight по итогам первого прогона набора.

1. `$this->{$name}()` — такой вызов в PHP встречается чаще, чем `$obj->$method`,
   и прежний шаблон его не ловил: имя метода собирается в фигурных скобках.
2. Оценка «0 мс» читается как «время не измерено», хотя это замер очень мелких
   файлов. Меньше миллисекунды — показываем 1 и говорим об этом в методе.
3. Счётчик файлов кода включал миграцию на PHP — это верно, ожидание набора
   было неверным (правится набор, а не код).
"""

import pathlib

root = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. Шаблоны PHP ---------------------------------------------------------
p = root / "src" / "ragraf" / "preflight.py"
text = p.read_text(encoding="utf-8")
old = '''    "php": (
        ("call_user_func", r"call_user_func(?:_array)?\\s*\\("),
        ("variable_method", r"\\$[A-Za-z_]\\w*\\s*->\\s*\\$[A-Za-z_]\\w*\\s*\\("),
'''
new = '''    "php": (
        ("call_user_func", r"call_user_func(?:_array)?\\s*\\("),
        ("variable_method", r"\\$[A-Za-z_]\\w*\\s*->\\s*\\$[A-Za-z_]\\w*\\s*\\("),
        # Имя метода в фигурных скобках — тот же случай, что `$obj->$method`, и
        # встречается чаще: `$this->{$name}()`. Прежний шаблон его не ловил,
        # поэтому «динамических вызовов нет» могло быть ложью.
        ("variable_method", r"\\$[A-Za-z_]\\w*\\s*->\\s*\\{[^}\\n]*\\}\\s*\\("),
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

# --- 2. Ноль миллисекунд ----------------------------------------------------
old = '''        "estimated_total_ms": int(round(per_file * total)),'''
new = '''        # Меньше миллисекунды — показываем 1: ноль читается как «не измерено»,
        # а состояния «нечем измерить» и «измерено, вышло мало» разные.
        "estimated_total_ms": max(1, int(round(per_file * total))),'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("preflight: шаблон PHP и нижняя граница времени")

# --- 3. Ожидание набора -----------------------------------------------------
p = root / "tests" / "test_preflight.py"
text = p.read_text(encoding="utf-8")
old = '''    check(int(files.get("code_files") or 0) == 5,
          "файлы кода посчитаны отдельно от прочих", str(files.get("code_files")))'''
new = '''    # Шесть, а не пять: миграция тоже написана на PHP и обязана попасть в счёт
    # файлов кода — иначе «сколько файлов разбирать» было бы занижено.
    check(int(files.get("code_files") or 0) == 6,
          "файлы кода посчитаны отдельно от прочих", str(files.get("code_files")))'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("test_preflight: ожидание счётчика исправлено")
