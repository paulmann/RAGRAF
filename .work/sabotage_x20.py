# -*- coding: utf-8 -*-
"""X20: подсадка «убрать changes из JSON» на копии инструмента и набора."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

NL = chr(10)
REPO = pathlib.Path(".").resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-sab-x20-"))
tool = work / "gate_release.py"
tool.write_bytes((REPO / "tools/release/gate_release.py").read_bytes())

text = tool.read_text(encoding="utf-8")
anchor = '        "changes": {' + NL
if text.count(anchor) != 1:
    raise SystemExit("якорь changes не найден один раз")
replacement = '        "changes_disabled": {' + NL
text = text.replace(anchor, replacement)
compile(text, str(tool), "exec")
tool.write_text(text, encoding="utf-8", newline=NL)

suite = (REPO / "tests/test_release_gate.py").read_text(encoding="utf-8")
patched = suite.replace('REPO / "tools" / "release" / "gate_release.py"',
                        repr(str(tool)))
(work / "test_release_gate.py").write_text(patched, encoding="utf-8", newline=NL)

env = dict(os.environ)
env["PYTHONPATH"] = str(REPO / "src")
run = subprocess.run([sys.executable, str(work / "test_release_gate.py")],
                     capture_output=True, text=True, encoding="utf-8", env=env)
tail = [line for line in run.stdout.splitlines()
        if "ИТОГ" in line or "FAIL" in line or "changes" in line]
print(NL.join(tail[-10:]))
print("код:", run.returncode)
shutil.rmtree(work, ignore_errors=True)
