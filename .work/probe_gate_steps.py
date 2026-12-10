# -*- coding: utf-8 -*-
"""Шаги ворот по порядку на живом дереве: где останавливается и что говорит мой шаг."""
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools" / "release"))

import gate_release as gate  # noqa: E402

live = pathlib.Path(r"C:\AutoClaw\RAGRAF")
for name, step in (("числа", gate.check_numbers),
                   ("строка реестра", gate.check_registry_line),
                   ("контракт операций", gate.check_contract_pin)):
    code, message = step(live)
    print(f"{name}: код {code}")
    print(f"  {message[:300]}")
