"""Маркер хука: пишет строку в файл, чтобы было видно, что хук ВЫЗВАН."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

target = Path(os.environ.get("RAGRAF_HOOK_MARKER") or (Path(__file__).parent / "hook-marker.txt"))
stage = sys.argv[1] if len(sys.argv) > 1 else "?"
try:
    payload = sys.stdin.read()
except Exception:
    payload = ""
line = {
    "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    "stage": stage,
    "stdin_bytes": len(payload),
    "keys": sorted(json.loads(payload).keys()) if payload.strip().startswith("{") else [],
}
with target.open("a", encoding="utf-8") as fh:
    fh.write(json.dumps(line, ensure_ascii=False) + "\n")

# Ответ в формате протокола: контекст сеанса, чтобы видеть, что мост его принял.
sys.stdout.buffer.write(json.dumps({"hookSpecificOutput": {
    "hookEventName": "SessionStart" if stage.startswith("session") else "PreToolUse",
    "additionalContext": "RAGRAF probe: hook fired",
}}).encode("utf-8"))
sys.stdout.flush()
