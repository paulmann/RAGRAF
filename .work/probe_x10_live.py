# -*- coding: utf-8 -*-
"""Замер X10 на живом дереве: оба контракта в манифесте и в воротах."""
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools" / "release"))

import build_release as builder  # noqa: E402
import gate_release as gate  # noqa: E402

live = pathlib.Path(r"C:\AutoClaw\RAGRAF")
document = builder.pins_document(live)
print("версия:", document["version"], "| схема файла:", document["schema"])
print("операций:", document["ops_total"], "| инструментов:", document["tools_total"])
print("состояние:", document["pin_state"], "| операции:", document["pin_state_ops"],
      "| инструменты:", document["pin_state_tools"])
print("описания в файле:", len(document["details"]), "/", len(document["tool_details"]))
code, message = gate.check_contract_pin(live)
print("ворота:", code, "—", message[:240])
