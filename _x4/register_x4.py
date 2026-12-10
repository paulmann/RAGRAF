"""Регистрация набора X4: CORE в check_all.py, документ в области проверки адресов."""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. CORE: иначе набор не запускается никогда -----------------------------
p = ROOT / "tools" / "check_all.py"
text = p.read_text(encoding="utf-8")
anchor = '    "test_contracts_anchors.py",\n'
block = (anchor +
         '    # X4, 09.11.2026: кейсы поведения (шаги, запрет обхода, пин ревизии)\n'
         '    # и парный прогон по кейсам. Набор герметичен: песочный корпус в\n'
         '    # %TEMP%, векторы выключены, журнал и состояние гейта свои.\n'
         '    "test_quality_cases.py",\n')
if '"test_quality_cases.py"' not in text:
    assert text.count(anchor) == 1, text.count(anchor)
    p.write_text(text.replace(anchor, block, 1), encoding="utf-8", newline="\n")
    print("check_all.py: набор добавлен в CORE")
else:
    print("check_all.py: набор уже в CORE")

# --- 2. SCOPE проверки адресов ----------------------------------------------
p = ROOT / "tools" / "check_line_refs.py"
text = p.read_text(encoding="utf-8")
anchor = '    "docs/03_implementation/CONTRACT-ANCHORS.md",\n'
new = anchor + '    "docs/03_implementation/QUALITY-CASES.md",\n'
if "QUALITY-CASES.md" not in text:
    assert text.count(anchor) == 1, text.count(anchor)
    text = text.replace(anchor, new, 1)
    print("check_line_refs: документ в области проверки")
else:
    print("check_line_refs: документ уже в области")

# --- 3. Пары «утверждение → объект» для нового документа ---------------------
pairs_block = '''# X4 (09.11.2026): кейсы поведения и парный прогон. Каждая ссылка документа
# QUALITY-CASES.md проверяется попаданием: адрес обязан вести на строку с
# названным признаком.
PAIRS = PAIRS + (
    dict(doc="docs/03_implementation/QUALITY-CASES.md",
         anchor="Схема закрыта: ключ вне списка",
         path="src/ragraf/quality_cases.py", marker="def normalize_case"),
    dict(doc="docs/03_implementation/QUALITY-CASES.md",
         anchor="**Пин ревизии — часть кейса.**",
         path="src/ragraf/quality_cases.py", marker="кейс привязан к"),
    dict(doc="docs/03_implementation/QUALITY-CASES.md",
         anchor="**Трасса.** Шаги — это `op`",
         path="src/ragraf/telemetry.py", marker="CREATE TABLE IF NOT EXISTS usage_call"),
    dict(doc="docs/03_implementation/QUALITY-CASES.md",
         anchor="**Трасса.** Шаги — это `op`",
         path="src/ragraf/gate.py", marker="def note_decision"),
    dict(doc="docs/03_implementation/QUALITY-CASES.md",
         anchor="**Трасса.** Шаги — это `op`",
         path="src/ragraf/gate.py", marker="def decisions"),
    dict(doc="docs/03_implementation/QUALITY-CASES.md",
         anchor="**Блокирующее правило.**",
         path="src/ragraf/quality_cases.py", marker="regressions.append"),
    dict(doc="docs/03_implementation/QUALITY-CASES.md",
         anchor="`digest` прогона считается по измерению БЕЗ блока",
         path="src/ragraf/quality_loop.py", marker='if key not in ("digest", "journal", "cases")'),
)

'''
marker = "# Ловушка 54 (06.11.2026)"
if "QUALITY-CASES.md\",\n         anchor=" not in text:
    assert text.count(marker) == 1
    text = text.replace(marker, pairs_block + marker, 1)
    print("check_line_refs: пары добавлены")
p.write_text(text, encoding="utf-8", newline="\n")
