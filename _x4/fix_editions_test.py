"""test_editions: действующее число операций сборки после X4 (71)."""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_editions.py")
t = p.read_text(encoding="utf-8")
old = """    # Этап 4 (02.11.2026) добавил `doc_search_levels` (dual-level поиск), этап 5 —
    # `themes` и `global_overview` (темы и карта графа). 07.11.2026 — `contract_drift`
    # (сверка замысла и кода по FQN, издание enterprise). 09.11.2026 —
    # `doc_asof` и `dependents` (провенанс документа и вывода, издание pro):
    # действующее число — 70.
    check(len(BUILD_OPS) == 70, "операций в сборке — 70 (как в документах текущего состояния)","""
new = """    # Этап 4 (02.11.2026) добавил `doc_search_levels` (dual-level поиск), этап 5 —
    # `themes` и `global_overview` (темы и карта графа). 07.11.2026 — `contract_drift`
    # (сверка замысла и кода по FQN, издание enterprise). 09.11.2026 —
    # `doc_asof` и `dependents` (провенанс документа и вывода, издание pro), затем
    # `quality_pair` (парный прогон по фиксированным кейсам, этап X4):
    # действующее число — 71.
    check(len(BUILD_OPS) == 71, "операций в сборке — 71 (как в документах текущего состояния)","""
assert t.count(old) == 1, t.count(old)
p.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")
print("test_editions: число 71")
