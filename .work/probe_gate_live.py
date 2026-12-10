# -*- coding: utf-8 -*-
"""Замер ворот выпуска на ЖИВОМ дереве: пинов там нет, состояние должно быть none."""
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools" / "release"))
sys.path.insert(0, str(REPO / "src"))

import build_release as builder  # noqa: E402
import gate_release as gate  # noqa: E402

live = pathlib.Path(r"C:\AutoClaw\RAGRAF")
print("живое дерево существует:", live.is_dir())
document = builder.pins_document(live)
print("версия:", document["version"])
print("операций:", document["ops_total"])
print("состояние пина:", document["pin_state"])
print("пинов в файле:", len(document["pins"]))
print("возраст:", document["pin_age_seconds"])
print("ворота:", gate.check_contract_pin(live))
print("возраст словами:", gate._age_text(3 * 86400), "/", gate._age_text(11 * 3600))
