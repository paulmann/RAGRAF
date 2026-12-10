"""Числа возможностей после X5: enterprise 19, Pro 14.

Правятся и документы, и наборы: проверка, которая называет прежнее число,
охраняет прошлое, а не поведение. У каждого образца — проверка «ровно один раз».
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
EDITS = [
    # Документы поставки.
    ("enterprise/PRO-TIER.md", "`pro` (7 написанных платных возможностей), `enterprise` (все 18)",
     "`pro` (8 написанных платных возможностей), `enterprise` (все 19)"),
    ("enterprise/PRO-TIER.md", "написано и включается лицензией Pro **13 возможностей**",
     "написано и включается лицензией Pro **14 возможностей**"),
    ("docs/03_implementation/EDITIONS-PRO.md",
     "# 78 свойств, enterprise = 18 возможностей",
     "# 78 свойств, enterprise = 19 возможностей"),
    # Наборы: число берётся из данных, но само ожидание — литерал.
    ("tests/test_quality_loop.py",
     '"у enterprise восемнадцать возможностей", str(len(state.features)))',
     '"у enterprise девятнадцать возможностей", str(len(state.features)))'),
    ("tests/test_offline_attest.py",
     '"у enterprise восемнадцать возможностей (шесть базовых и двенадцать платных)",',
     '"у enterprise девятнадцать возможностей (шесть базовых и тринадцать платных)",'),
]

for rel, old, new in EDITS:
    path = ROOT / rel
    if not path.exists():
        print(f"!! нет файла {rel}")
        continue
    body = path.read_text(encoding="utf-8")
    count = body.count(old)
    if count != 1:
        print(f"!! {rel}: образец {count} раз: {old[:60]}")
        continue
    path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: обновлено")

# Проверить, что жёстких проверок на число 18 не осталось.
leftover = []
for rel in ("tests/test_quality_loop.py", "tests/test_editions.py",
            "tests/test_offline_attest.py"):
    body = (ROOT / rel).read_text(encoding="utf-8")
    for needle in ("== 18", "восемнадцать возможностей", "18 возможностей"):
        if needle in body:
            leftover.append((rel, needle))
print("остатки:", leftover)
