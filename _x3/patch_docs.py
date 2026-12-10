import pathlib

root = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- EDITIONS-PRO.md: строка возможности contract-drift -------------------
p = root / "docs" / "03_implementation" / "EDITIONS-PRO.md"
t = p.read_text(encoding="utf-8")
old = ("| `contract-drift` | enterprise | `shipped` | `src/ragraf/contracts.py`: сверка "
       "замысла и кода по FQN — внешний YAML-манифест проекта (модули, зависимости, "
       "контракты с `bind`) против вычисленного графа; закрытый список видов дрейфа "
       "`module_without_code`, `code_without_module`, `unbound_fqn`, `stale_crosslink`, "
       "`contract_violation`, `missing_verification`; у каждого code-side расхождения "
       "адрес `файл:строка`; операции `contract_drift`, инструмент "
       "`ragraf_contract_drift`; проверка `tests/test_contracts.py` (44 свойства), "
       "замер выгоды `tools/measure_contract_drift.py` | — |")
new = ("| `contract-drift` | enterprise | `shipped` | `src/ragraf/contracts.py` и "
       "`src/ragraf/anchors.py`: сверка замысла и кода по FQN — внешний YAML-манифест "
       "проекта (модули, зависимости, контракты с `bind`) и якоря в комментариях "
       "(`START_MODULE_CONTRACT`, `START_CONTRACT`, `MODULE_MAP`) против вычисленного "
       "графа; манифест главнее якоря, расхождение — находка `anchor_conflict` с двумя "
       "адресами; закрытый список видов дрейфа из 11 (`module_without_code`, "
       "`code_without_module`, `unbound_fqn`, `stale_crosslink`, `contract_violation`, "
       "`missing_verification`, `declared_edge_missing`, `computed_edge_unexpected`, "
       "`anchor_conflict`, `markup_malformed`, `map_mismatch`); у каждого code-side "
       "расхождения адрес `файл:строка`; операции `contract_drift` (параметр `source`: "
       "`manifest` по умолчанию, `anchors`, `both`), инструмент `ragraf_contract_drift`; "
       "проверки `tests/test_contracts.py` (44 свойства) и "
       "`tests/test_contracts_anchors.py` (35 свойств), замер выгоды "
       "`tools/measure_contract_drift.py`; подробности — "
       "[Якоря замысла](CONTRACT-ANCHORS.md) | — |")
assert t.count(old) == 1, ("EDITIONS-PRO", t.count(old))
p.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")

# --- PRO-TIER.md: таблица возможностей -----------------------------------
p = root / "enterprise" / "PRO-TIER.md"
t = p.read_text(encoding="utf-8")
old = "| `contract-drift` | enterprise | `contract_drift` | `src/ragraf/contracts.py` | `tests/test_contracts.py` (44 свойства) |"
new = ("| `contract-drift` | enterprise | `contract_drift` | `src/ragraf/contracts.py`, "
       "`src/ragraf/anchors.py` | `tests/test_contracts.py` (44 свойства), "
       "`tests/test_contracts_anchors.py` (35 свойств) |")
assert t.count(old) == 1, ("PRO-TIER", t.count(old))
p.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")

# --- community/EULA.md и plugin/EULA.md: перечень операций ---------------
for rel in ("community/EULA.md", "plugin/EULA.md"):
    p = root / rel
    if not p.exists():
        continue
    t = p.read_text(encoding="utf-8")
    old = ("`contract-drift` (`contract_drift` — сверка замысла и кода по FQN: модули, "
           "зависимости, контракты; у каждого расхождения на стороне кода адрес "
           "`файл:строка`)")
    new = ("`contract-drift` (`contract_drift` — сверка замысла и кода по FQN: модули, "
           "зависимости, контракты из манифеста и из якорей в комментариях, 11 видов "
           "расхождений; у каждого расхождения на стороне кода адрес `файл:строка`)")
    if t.count(old) == 1:
        p.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")
        print("EULA updated:", rel)
    else:
        print("EULA skip:", rel, t.count(old))

# --- docs/index.md: ссылка на новый документ ------------------------------
p = root / "docs" / "index.md"
t = p.read_text(encoding="utf-8")
old = "| Откуда берутся числа в документах | [Числа поверхности](03_implementation/SURFACE-NUMBERS.md) |\n"
new = (old +
       "| Как проверяется замысел, записанный в коде | "
       "[Якоря замысла](03_implementation/CONTRACT-ANCHORS.md) |\n")
assert t.count(old) == 1, ("index", t.count(old))
p.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")
print("ok")
