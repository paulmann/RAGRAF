"""Числа X6: 74 операции, 81 инструмент, 20 возможностей (Enterprise).

Pro остаётся 14: `contract-pin` — возможность Enterprise. Правятся и документы,
и наборы: проверка, называющая прошлое число, охраняет прошлое.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
EDITS = [
    # --- документы ---------------------------------------------------------
    ("docs/03_implementation/EDITIONS-PRO.md",
     "`provenance` + `preflight` + пять enterprise).",
     "`provenance` + `preflight` + шесть enterprise)."),
    ("docs/03_implementation/EDITIONS-PRO.md",
     "`provenance` + `preflight`), в `missing` — пять enterprise.",
     "`provenance` + `preflight`), в `missing` — пять enterprise."),
    ("docs/03_implementation/EDITIONS-PRO.md",
     "# 78 свойств, enterprise = 19 возможностей",
     "# 78 свойств, enterprise = 20 возможностей"),
    ("enterprise/PRO-TIER.md", "`enterprise` (все 19)", "`enterprise` (все 20)"),
    # --- наборы ------------------------------------------------------------
    ("tests/test_editions.py",
     "    # (цена и границы до старта, этап X5): действующее число — 72.\n"
     "    check(len(BUILD_OPS) == 72, \"операций в сборке — 72 (как в документах текущего состояния)\",",
     "    # (цена и границы до старта, этап X5) и `contract_pin_status` /\n"
     "    # `contract_pin_approve` (пиннинг подписи операций, этап X6):\n"
     "    # действующее число — 74.\n"
     "    check(len(BUILD_OPS) == 74, \"операций в сборке — 74 (как в документах текущего состояния)\","),
    ("tests/test_quality_loop.py", "check(len(state.features) == 19,",
     "check(len(state.features) == 20,"),
    ("tests/test_quality_loop.py", "у enterprise девятнадцать возможностей",
     "у enterprise двадцать возможностей"),
    ("tests/test_offline_attest.py",
     'check(len(env_payload.get("features") or []) == 19,',
     'check(len(env_payload.get("features") or []) == 20,'),
    ("tests/test_offline_attest.py",
     '"у enterprise девятнадцать возможностей (шесть базовых и тринадцать платных)",',
     '"у enterprise двадцать возможностей (шесть базовых и четырнадцать платных)",'),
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
    if old != new:
        path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
        print(f"{rel}: обновлено")
    else:
        print(f"{rel}: без изменений (образец уже верный)")
