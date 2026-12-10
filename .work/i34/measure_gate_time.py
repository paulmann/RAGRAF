"""Сколько времени занимает гейт хука: замер по стадиям, как его вызывает клиент."""
from __future__ import annotations

import json
import subprocess
import sys
import time

PY = r"C:\AutoClaw\RAGRAF\.venv\Scripts\python.exe"
HOOK = r"C:\AutoClaw\RAGRAF\tools\harness_gate.py"

payload = {
    "session_id": "perf-check",
    "cwd": r"C:\AutoClaw\RAGRAF",
    "hook_event_name": "PreToolUse",
    "tool_name": "pwsh",
    "tool_input": {"command": "Select-String -Path src/ragraf/gate.py -Pattern 'DEFAULT_MODE'"},
}
for stage in ("selftest", "session-start", "pre-tool"):
    body = "" if stage == "selftest" else json.dumps(payload)
    started = time.perf_counter()
    proc = subprocess.run([PY, HOOK, stage, "--mode=warn"], input=body, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300)
    spent = time.perf_counter() - started
    print(f"{stage:14} {spent:7.2f} с  код={proc.returncode}  "
          f"вывод={ (proc.stdout or proc.stderr or '').strip()[:120] }")
