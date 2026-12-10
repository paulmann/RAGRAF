"""Второй заход: сравнить системный бинарник и python в одной и той же песочнице.

Если `cmd.exe` из хука запускается, а python — нет (0xC0000142), причина в среде
запуска интерпретатора, а не в мосте. Если не запускается ни один — среда хука
закрыта целиком.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
DSH = HOME / ".dsh"
HARNESS = Path(os.environ.get("LOCALAPPDATA") or (HOME / "AppData" / "Local")) / "Programs" / "DeepSeek Harness"
CLI = HARNESS / "resources" / "runtime" / "cli" / "bin" / "dsh.cmd"
PY = r"C:\AutoClaw\RAGRAF\.venv\Scripts\python.exe"
MARKER_SCRIPT = r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work\i34\hook_marker.py"

sandbox = Path(sys.argv[1])
dsh_home = sandbox / "dshhome"
profile = dsh_home / "profiles" / "sb"
marker = sandbox / "hook-marker.txt"
cmd_marker = sandbox / "cmd-marker.txt"

import yaml

creds = yaml.safe_load((DSH / ".credentials.yaml").read_text(encoding="utf-8")) or {}
env = dict(os.environ)
env["DSH_HOME"] = str(dsh_home)
env["RAGRAF_HOOK_MARKER"] = str(marker)
env["DEEPSEEK_API_KEY"] = str((creds.get("refs") or {}).get("DEEPSEEK_API_KEY") or "")

hooks = sandbox / "hooks.json"
hooks.write_text(json.dumps({"hooks": {
    "SessionStart": [{"hooks": [{"type": "command", "timeout": 30,
                                 "command": f"C:/Windows/System32/cmd.exe /c echo SS-RAN >> {cmd_marker}"}]}],
    "PreToolUse": [{"matcher": "pwsh|Bash|read|Read|grep|Grep|glob|Glob|mcp__ragraf__.*",
                    "hooks": [{"type": "command", "timeout": 60,
                               "command": f"{PY} {MARKER_SCRIPT} pre-tool"}]}],
    "Stop": [{"hooks": [{"type": "command", "timeout": 30,
                         "command": f"C:/Windows/System32/cmd.exe /c echo STOP-RAN >> {cmd_marker}"}]}],
}}, indent=2), encoding="utf-8")
print("hooks.json обновлён")

boot = subprocess.run([str(CLI), "--profile", "sb", "Say: ok"], capture_output=True,
                      text=True, encoding="utf-8", errors="replace", env=env, timeout=900)
print("запуск: код", boot.returncode)
print("\n".join(((boot.stdout or "") + (boot.stderr or "")).strip().splitlines()[-6:]))

print("\nкуда смотреть:")
print("  маркер cmd.exe :", cmd_marker, cmd_marker.is_file())
print("  маркер python  :", marker, marker.is_file())

sessions = sorted((dsh_home / "sessions").rglob("session.v4.jsonl.zstd"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
if sessions:
    from compression import zstd
    raw = zstd.decompress(sessions[0].read_bytes()).decode("utf-8", "replace")
    for line in raw.splitlines():
        if '"hook/' in line:
            print("  " + line[:260])
