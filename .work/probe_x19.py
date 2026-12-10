# -*- coding: utf-8 -*-
"""X19: замер машинного итога — три представления одного состояния."""
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

REPO = pathlib.Path(".").resolve()
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools" / "release"))

import gate_release as gate  # noqa: E402


def state(**kwargs):
    base = {"version": "0.11.0", "ops": "agreed", "tools": "agreed",
            "behaviour": "checked", "behaviour_note": "поведение сверено по 5 пробам",
            "blocks": [], "warnings": [], "actions": []}
    base.update(kwargs)
    return base


work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x19-"))
for name, item in (
    ("allowed", state()),
    ("warnings", state(warnings=["смены с прошлого выпуска: 3 (Михаил: 3)"])),
    ("unknown", state(behaviour="unknown", behaviour_note="проб поведения нет")),
    ("stopped", state(blocks=["числа README не совпадают"], actions=["выровнять числа"])),
):
    code, lines = gate.render_summary(item)
    document = gate.summary_json(item)
    text = gate.summary_markdown(item)
    print(f"{name}: код {code} | verdict {document['verdict']} / {document['exit_code']} | "
          f"md-вердикт {'да' if document['verdict_text'] in text else 'НЕТ'}")
    print("   ", lines[-1])

one = work / "one.json"
two = work / "two.json"
for target in (one, two):
    target.write_bytes((json.dumps(gate.summary_json(state()), ensure_ascii=False,
                                  indent=2, sort_keys=True) + "\n").encode("utf-8"))
print("JSON двух прогонов одинаков:",
      hashlib.sha256(one.read_bytes()).hexdigest() == hashlib.sha256(two.read_bytes()).hexdigest())

# Реальный прогон с --json-out: человеческий итог остаётся в stdout.
done = subprocess.run([sys.executable, "tools/release/gate_release.py",
                       "--source", r"C:\AutoClaw\RAGRAF",
                       "--json-out", str(work / "live.json")],
                      capture_output=True, text=True, encoding="utf-8", check=False)
tail = [line for line in (done.stdout or "").splitlines() if line.startswith("вердикт:")]
print("код процесса:", done.returncode, "|", tail[-1] if tail else "(нет строки вердикта)")
live = json.loads((work / "live.json").read_text(encoding="utf-8"))
print("машинный итог:", live["verdict"], live["exit_code"], live["blocks"])
import shutil  # noqa: E402

shutil.rmtree(work, ignore_errors=True)
