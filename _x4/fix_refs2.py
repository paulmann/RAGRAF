"""Добить адреса X4: сдвиг check_all.py и две пары нового документа."""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. Документы: адреса в check_all.py сдвинулись на 4 строки --------------
EDITS = [
    ("docs/AGENTS-context.md", "(`tools/check_all.py:339`)",
     "(`tools/check_all.py:343`)"),
    ("AGENTS-TRAPS.md", "(`tools/check_all.py:376`)",
     "(`tools/check_all.py:380`)"),
    ("AGENTS-TRAPS.md", "`tools/check_all.py:323-342`",
     "`tools/check_all.py:327-346`"),
    # digest считается на двух строках: адрес указывает на саму строку условия.
    ("docs/03_implementation/QUALITY-CASES.md",
     "(`src/ragraf/quality_loop.py:210`)",
     "(`src/ragraf/quality_loop.py:210-211`)"),
]
for rel, old, new in EDITS:
    path = ROOT / rel
    body = path.read_text(encoding="utf-8")
    count = body.count(old)
    if count != 1:
        print(f"!! {rel}: {count} раз: {old[:50]}")
        continue
    path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: {old[-46:]} -> {new[-46:]}")

# --- 2. Пара для «Блокирующее правило»: признак — ветка вердикта -------------
p = ROOT / "tools" / "check_line_refs.py"
text = p.read_text(encoding="utf-8")
anchor = ('    dict(doc="docs/03_implementation/QUALITY-CASES.md",\n'
          '         anchor="**Блокирующее правило.**",\n'
          '         path="src/ragraf/quality_cases.py", marker="regressions.append"),')
if anchor in text:
    text = text.replace(
        anchor,
        anchor.replace('marker="regressions.append"', 'marker="elif regressions"'), 1)
    print("check_line_refs: признак пары заменён на ветку вердикта")

# Объявления пар в check_all.py (те, что проверяют пары) тоже сдвинулись —
# они лежат в этом же файле строкой ниже.
old_pair = 'anchor="\\u043f\\u0440\\u043e\\u0433\\u043e\\u043d \\u043f\\u0440\\u043e\\u0432\\u0435\\u0440\\u043e\\u043a (`tools/check_all.py:376`)"'
new_pair = 'anchor="\\u043f\\u0440\\u043e\\u0433\\u043e\\u043d \\u043f\\u0440\\u043e\\u0432\\u0435\\u0440\\u043e\\u043a (`tools/check_all.py:380`)"'
if text.count(old_pair) == 1:
    text = text.replace(old_pair, new_pair, 1)
    print("check_line_refs: объявление пары обновлено на 380")
p.write_text(text, encoding="utf-8", newline="\n")
