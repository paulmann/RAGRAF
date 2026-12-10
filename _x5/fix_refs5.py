"""Три последние правки пар X5.

1. Абзац якоря — до пустой строки: вставленная пустая строка отрезала ссылку от
   заголовка, и пара «не находила» её.
2. У абзаца «Подключено в отказах» одна ссылка на `facade.py`, поэтому и пара
   должна быть одна: вторая проверяла бы ссылку, которой нет.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. Абзац без пустой строки между заголовком и ссылкой -------------------
p = ROOT / "docs" / "03_implementation" / "PREFLIGHT.md"
text = p.read_text(encoding="utf-8")
old = ("### Погрешность оценки времени\n\n"
       "Считается в `src/ragraf/preflight.py:189` (`_parse_sample`): замер, половины, "
       "промилле.\n")
new = ("### Погрешность оценки времени\n"
       "Считается в `src/ragraf/preflight.py:189` (`_parse_sample`): замер на выборке, "
       "две половины, расхождение в промилле.\n")
assert text.count(old) == 1, text.count(old)
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("PREFLIGHT: абзац заголовка без разрыва")

# --- 2. Одна пара на абзац отказа -------------------------------------------
p = ROOT / "tools" / "check_line_refs.py"
text = p.read_text(encoding="utf-8")
extra = '''    dict(doc="docs/03_implementation/PREFLIGHT.md",
         anchor="Подключено в отказах",
         path="src/ragraf/facade.py", marker="_feature_refusal"),
'''
if extra in text:
    text = text.replace(extra, "", 1)
    print("check_line_refs: лишняя пара убрана")
p.write_text(text, encoding="utf-8", newline="\n")
