# -*- coding: utf-8 -*-
"""Замер X11 на живом дереве: предупреждение без --previous и сводка «сам с собой»."""
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools" / "release"))

import build_release as builder  # noqa: E402
import gate_release as gate  # noqa: E402

live = pathlib.Path(r"C:\AutoClaw\RAGRAF")
print("без --previous:", gate.check_previous(None, live))

sandbox = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x11-"))
manifest = sandbox / builder.PINS_ARTIFACT
document = builder.pins_document(live)
import json  # noqa: E402

manifest.write_text(json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
print("сводка набора с собой:", gate.check_contract_diff(manifest, manifest))
print("версия живой сборки:", document["version"], "| состояние:", document["pin_state"])
