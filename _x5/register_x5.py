"""Регистрация X5: набор в CORE, документ в области проверки адресов, число 72."""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. CORE ----------------------------------------------------------------
p = ROOT / "tools" / "check_all.py"
text = p.read_text(encoding="utf-8")
anchor = '    "test_quality_cases.py",\n'
block = (anchor +
         '    # X5, 09.11.2026: подготовка корпуса к индексации (preflight: время,\n'
         '    # слепые зоны, готовность) и единый текст отказа. Набор герметичен:\n'
         '    # песочный каталог в %TEMP%, индекс строится только для проверки отказа.\n'
         '    "test_preflight.py",\n')
if '"test_preflight.py"' not in text:
    assert text.count(anchor) == 1, text.count(anchor)
    p.write_text(text.replace(anchor, block, 1), encoding="utf-8", newline="\n")
    print("check_all.py: набор в CORE")
else:
    print("check_all.py: набор уже в CORE")

# --- 2. SCOPE + пары --------------------------------------------------------
p = ROOT / "tools" / "check_line_refs.py"
text = p.read_text(encoding="utf-8")
anchor = '    "docs/03_implementation/QUALITY-CASES.md",\n'
new = anchor + '    "docs/03_implementation/PREFLIGHT.md",\n'
if "PREFLIGHT.md\",\n    " not in text and "PREFLIGHT.md" not in text:
    assert text.count(anchor) == 1, text.count(anchor)
    text = text.replace(anchor, new, 1)
    print("check_line_refs: документ в области проверки")

pairs_block = '''# X5 (09.11.2026): подготовка корпуса и единый текст отказа. Каждая ссылка
# документа PREFLIGHT.md проверяется попаданием.
PAIRS = PAIRS + (
    dict(doc="docs/03_implementation/PREFLIGHT.md",
         anchor="`preflight(root, sample=50)`",
         path="src/ragraf/preflight.py", marker="def scan"),
    dict(doc="docs/03_implementation/PREFLIGHT.md",
         anchor="### Погрешность оценки времени",
         path="src/ragraf/preflight.py", marker="def _parse_sample"),
    dict(doc="docs/03_implementation/PREFLIGHT.md",
         anchor="`util.next_action(operation, arg, kind=..., detail=...)`",
         path="src/ragraf/util.py", marker="def next_action"),
    dict(doc="docs/03_implementation/PREFLIGHT.md",
         anchor="Подключено в отказах",
         path="src/ragraf/facade.py", marker="_no_index"),
    dict(doc="docs/03_implementation/PREFLIGHT.md",
         anchor="Подключено в отказах",
         path="src/ragraf/facade.py", marker="_feature_refusal"),
)

'''
marker = "# Ловушка 54 (06.11.2026)"
if 'PREFLIGHT.md",\n         anchor=' not in text:
    assert text.count(marker) == 1
    text = text.replace(marker, pairs_block + marker, 1)
    print("check_line_refs: пары добавлены")
p.write_text(text, encoding="utf-8", newline="\n")

# --- 3. test_editions: действующее число операций ---------------------------
p = ROOT / "tests" / "test_editions.py"
text = p.read_text(encoding="utf-8")
old = """    # `doc_asof` и `dependents` (провенанс документа и вывода, издание pro), затем
    # `quality_pair` (парный прогон по фиксированным кейсам, этап X4):
    # действующее число — 71.
    check(len(BUILD_OPS) == 71, "операций в сборке — 71 (как в документах текущего состояния)","""
new = """    # `doc_asof` и `dependents` (провенанс документа и вывода, издание pro), затем
    # `quality_pair` (парный прогон по фиксированным кейсам, этап X4) и `preflight`
    # (цена и границы до старта, этап X5): действующее число — 72.
    check(len(BUILD_OPS) == 72, "операций в сборке — 72 (как в документах текущего состояния)","""
if text.count(old) == 1:
    p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print("test_editions: число 72")
else:
    print(f"!! test_editions: образец {text.count(old)} раз")
