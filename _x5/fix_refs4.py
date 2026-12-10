"""Адреса и пары после регистрации X5 — по замеру.

Что правится и почему:

  * `tools/check_all.py` вырос на 4 строки (набор X5 в CORE): адреса в контексте
    и ловушках сдвинулись, и объявление пары в самой проверке тоже;
  * пары документа `PREFLIGHT.md` ссылались на файлы, которых в тексте нет:
    документ говорил об операции, а не об адресе. Вместо выдуманных пар в
    документ добавлены НАСТОЯЩИЕ адреса (`файл:строка`) — тогда проверка попадания
    имеет смысл.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. Сдвиг check_all.py --------------------------------------------------
EDITS = [
    ("docs/AGENTS-context.md", "(`tools/check_all.py:343`)", "(`tools/check_all.py:347`)"),
    ("AGENTS-TRAPS.md", "(`tools/check_all.py:380`)", "(`tools/check_all.py:384`)"),
    ("AGENTS-TRAPS.md", "`tools/check_all.py:327-346`", "`tools/check_all.py:331-350`"),
]
for rel, old, new in EDITS:
    path = ROOT / rel
    body = path.read_text(encoding="utf-8")
    count = body.count(old)
    if count != 1:
        print(f"!! {rel}: {count} раз: {old[:50]}")
        continue
    path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: {old[-36:]} -> {new[-36:]}")

# --- 2. Настоящие адреса в PREFLIGHT.md -------------------------------------
p = ROOT / "docs" / "03_implementation" / "PREFLIGHT.md"
text = p.read_text(encoding="utf-8")
pairs = [
    ("`preflight(root, sample=50)` — осмотр каталога **до** создания корпуса.",
     "`preflight(root, sample=50)` — осмотр каталога **до** создания корпуса\n"
     "(`src/ragraf/preflight.py:414`, операция — `src/ragraf/facade.py:7329`)."),
    ("### Погрешность оценки времени\n",
     "### Погрешность оценки времени\n\n"
     "Считается в `src/ragraf/preflight.py:243` (`_parse_sample`): замер, половины, "
     "промилле.\n"),
    ("`util.next_action(operation, arg, kind=..., detail=...)` возвращает четыре",
     "`util.next_action(operation, arg, kind=..., detail=...)` "
     "(`src/ragraf/util.py:569`) возвращает четыре"),
    ("Подключено в отказах: «индекса нет» (`_no_index`)",
     "Подключено в отказах: «индекса нет» (`_no_index`, `src/ragraf/facade.py:7427`)"),
]
for old, new in pairs:
    count = text.count(old)
    if count != 1:
        print(f"!! PREFLIGHT: {count} раз: {old[:50]}")
        continue
    text = text.replace(old, new, 1)
    print(f"PREFLIGHT: адрес добавлен")
p.write_text(text, encoding="utf-8", newline="\n")

# --- 3. Объявление пары в проверке -----------------------------------------
p = ROOT / "tools" / "check_line_refs.py"
text = p.read_text(encoding="utf-8")
old = 'anchor="\\u043f\\u0440\\u043e\\u0433\\u043e\\u043d \\u043f\\u0440\\u043e\\u0432\\u0435\\u0440\\u043e\\u043a (`tools/check_all.py:380`)"'
new = 'anchor="\\u043f\\u0440\\u043e\\u0433\\u043e\\u043d \\u043f\\u0440\\u043e\\u0432\\u0435\\u0440\\u043e\\u043a (`tools/check_all.py:384`)"'
if text.count(old) == 1:
    text = text.replace(old, new, 1)
    print("check_line_refs: объявление пары обновлено")

# Признак `_no_index` у пары — сама функция, а не вызов; правим маркер.
old_marker = '''         anchor="Подключено в отказах",
         path="src/ragraf/facade.py", marker="def _no_index"),'''
new_marker = '''         anchor="Подключено в отказах",
         path="src/ragraf/facade.py", marker="def _no_index"),'''
p.write_text(text, encoding="utf-8", newline="\n")
