# -*- coding: utf-8 -*-
"""Полный вывод подсадки X20 — чтобы видеть, какая проверка упала."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

NL = chr(10)
REPO = pathlib.Path(".").resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix="sab20-"))
whole = work / "release"
shutil.copytree(REPO / "tools" / "release", whole,
                ignore=shutil.ignore_patterns("__pycache__"))
tool = whole / "gate_release.py"
tool.write_bytes((REPO / "tools/release/gate_release.py").read_bytes())
text = tool.read_text(encoding="utf-8")
anchor = '        "changes": {' + NL
assert text.count(anchor) == 1
text = text.replace(anchor, '        "changes_disabled": {' + NL)
compile(text, str(tool), "exec")
tool.write_text(text, encoding="utf-8", newline=NL)

suite = work / "test_release_gate.py"
suite.write_text((REPO / "tests/test_release_gate.py").read_text(encoding="utf-8")
                 .replace('REPO / "tools" / "release" / "gate_release.py"', repr(str(tool))),
                 encoding="utf-8", newline=NL)
env = dict(os.environ)
env["PYTHONPATH"] = str(REPO / "src")
run = subprocess.run([sys.executable, str(suite)], capture_output=True, text=True,
                     encoding="utf-8", env=env)
print("КОД:", run.returncode)
print("OUT tail:", (run.stdout or "")[-1200:])
print("ERR tail:", (run.stderr or "")[-600:])
shutil.rmtree(work, ignore_errors=True)
