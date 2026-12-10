# -*- coding: utf-8 -*-
"""X18: замер трёх вердиктов на живом дереве и детерминизм --report."""
import hashlib
import json
import pathlib
import sqlite3
import sys
import tempfile

sys.path.insert(0, "src")
sys.path.insert(0, "tools/release")

from ragraf import pin as pin_mod  # noqa: E402
import build_release as builder  # noqa: E402
import gate_release as gate  # noqa: E402

live = pathlib.Path(r"C:\AutoClaw\RAGRAF")
work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x18-"))

# 1. Вердикты на синтетических состояниях.
states = {
    "всё сверено": {"version": "0.11.0", "ops": "agreed", "tools": "agreed",
                    "behaviour": "checked", "blocks": [], "warnings": []},
    "предупреждение": {"version": "0.11.0", "ops": "agreed", "tools": "agreed",
                       "behaviour": "changed", "blocks": [],
                       "warnings": ["поведение с выпуска 0.10.0: изменилось у 1"]},
    "поведение не проверено": {"version": "0.11.0", "ops": "agreed", "tools": "agreed",
                               "behaviour": "unknown", "blocks": [], "warnings": []},
    "остановлено": {"version": "0.11.0", "ops": "diverged", "tools": "agreed",
                    "behaviour": "unknown", "blocks": ["описание разошлось с пином"],
                    "warnings": [], "actions": ["contract_pin_approve --all-ops"]},
}
for name, item in states.items():
    code, lines = gate.render_summary(item)
    print(f"{name}: код {code} | {lines[-1]}")

# 2. Детерминизм markdown.
one = work / "report-one.md"
two = work / "report-two.md"
for target in (one, two):
    target.write_text(gate.summary_markdown(states["всё сверено"]), encoding="utf-8", newline="\n")
digest = [hashlib.sha256(item.read_bytes()).hexdigest()[:16] for item in (one, two)]
print("markdown двух прогонов:", digest[0] == digest[1], digest[0])
print("в отчёте нет путей машины:", "C:\\" not in one.read_text(encoding="utf-8")
      and "/tmp" not in one.read_text(encoding="utf-8"))

# 3. Состояние пробами на копии журнала: деградация → unknown.
corpus = work / "corpus"
(corpus / "src" / "ragraf").mkdir(parents=True)
(corpus / ".ragraf").mkdir(parents=True)
(corpus / "src" / "ragraf" / "facade.py").write_text(
    "class Facade:\n    def op_alpha(self, limit: int = 10) -> dict:\n        return {}\n",
    encoding="utf-8")
shutil_target = corpus / ".ragraf" / "control.sqlite"
conn = sqlite3.connect(shutil_target)
pin_mod.ensure_schema(conn)
pin_mod.take(conn, corpus, call=lambda op, args: {"op": op, "found": False,
                                                  "error": "индекс не собран"},
             ready=lambda need: need != "index")
doc = builder.pins_document(corpus)
conn.close()
state, note = gate.behaviour_state(doc)
print("пробы деградированы →", state, "|", note)
print("вердикт:", gate.render_summary(
    {"version": doc.get("version"), "ops": doc.get("pin_state_ops"),
     "tools": doc.get("pin_state_tools"), "behaviour": state, "behaviour_note": note,
     "blocks": [], "warnings": []})[1][-1])
print("живое дерево (только чтение):", gate.check_behaviour(live))
import shutil  # noqa: E402

shutil.rmtree(work, ignore_errors=True)
