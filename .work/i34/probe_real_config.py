"""Песочница с РЕАЛЬНЫМ файлом хуков RAGRAF: монтируется ли он и вызываются ли хуки."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

HOME = Path(os.path.expanduser("~"))
HARNESS = Path(os.environ.get("LOCALAPPDATA") or (HOME / "AppData" / "Local")) / "Programs" / "DeepSeek Harness"
CLI = HARNESS / "resources" / "runtime" / "cli" / "bin" / "dsh.cmd"
REAL = r"C:\AutoClaw\RAGRAF\harness\all-hooks.json"

sandbox = Path(sys.argv[1])
dsh_home = sandbox / "dshhome"
profile = dsh_home / "profiles" / "sb"

creds = yaml.safe_load((HOME / ".dsh" / ".credentials.yaml").read_text(encoding="utf-8")) or {}
env = dict(os.environ)
env["DSH_HOME"] = str(dsh_home)
env["DEEPSEEK_API_KEY"] = str((creds.get("refs") or {}).get("DEEPSEEK_API_KEY") or "")

patch = profile / "cordis.patch.yml"
text = patch.read_text(encoding="utf-8")
import re

text = re.sub(r"(?m)^(\s*configPath:\s*).*$", lambda m: m.group(1) + REAL, text)
patch.write_text(text, encoding="utf-8", newline="\n")
print("configPath →", REAL)

boot = subprocess.run([str(CLI), "--profile", "sb", "Say: ok"], capture_output=True, text=True,
                      encoding="utf-8", errors="replace", env=env, timeout=900)
print("запуск: код", boot.returncode)
print("\n".join(((boot.stdout or "") + (boot.stderr or "")).strip().splitlines()[-4:]))

sessions = sorted((dsh_home / "sessions").rglob("session.v4.jsonl.zstd"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
from compression import zstd

raw = zstd.decompress(sessions[0].read_bytes()).decode("utf-8", "replace")
hits = [ln for ln in raw.splitlines() if '"hook/' in ln]
print(f"\nсобытий hook/* : {len(hits)}")
for line in hits[:6]:
    print("  " + line[:240])
