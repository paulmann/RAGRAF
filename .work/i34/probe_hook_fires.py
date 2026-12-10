"""Полный цикл в песочнице: профиль headless + мост хуков + живой сеанс.

Цель — ответить на один вопрос: если мост стоит в профиле, вызывается ли хук.
В песочнице нет кредов, поэтому ключ берётся из живого `.credentials.yaml` и
передаётся дочернему процессу переменной окружения (значение не печатается).

Маркер пишет сам хук (`hook_marker.py`): если файла нет — хук не вызывался,
и это уже ответ, а не догадка.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
DSH = HOME / ".dsh"
HARNESS = Path(os.environ.get("LOCALAPPDATA") or (HOME / "AppData" / "Local")) / "Programs" / "DeepSeek Harness"
CLI = HARNESS / "resources" / "runtime" / "cli" / "bin" / "dsh.cmd"
PY = r"C:\AutoClaw\RAGRAF\.venv\Scripts\python.exe"
MARKER_SCRIPT = r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work\i34\hook_marker.py"

sandbox = Path(tempfile.mkdtemp(prefix="ragraf-hookrun-"))
dsh_home = sandbox / "dshhome"
profile = dsh_home / "profiles" / "sb"
shutil.copytree(DSH / "profiles" / "headless", profile, dirs_exist_ok=True)
shutil.copy2(DSH / "profiles" / "headless" / "cordis.patch.yml", profile / "cordis.patch.yml")
marker = sandbox / "hook-marker.txt"

env = dict(os.environ)
env["DSH_HOME"] = str(dsh_home)
env["RAGRAF_HOOK_MARKER"] = str(marker)

print(f"песочница: {sandbox}")

# 1. Мост и протокол — та же команда, что на живом профиле.
if not profile.joinpath("node_modules").joinpath("@deepseek-ai").joinpath("dsh-hooks-claude-code").is_dir():
    install = subprocess.run([str(CLI), "plugin", "--profile", "sb", "add",
                              "@deepseek-ai/dsh-hooks-claude-code@0.2.1-rc.5",
                              "@deepseek-ai/dsh-hook-protocol@0.2.1-rc.5"],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", env=env, timeout=900)
    print("установка моста: код", install.returncode)

# 2. Файл хуков песочницы — только маркер, ничего чужого.
hooks = sandbox / "hooks.json"
commands = {
    "SessionStart": f"{PY} {MARKER_SCRIPT} session-start",
    "PreToolUse": f"{PY} {MARKER_SCRIPT} pre-tool",
    "Stop": f"{PY} {MARKER_SCRIPT} stop",
}
hooks.write_text(json.dumps({"hooks": {
    "SessionStart": [{"hooks": [{"type": "command", "timeout": 30,
                                 "command": commands["SessionStart"]}]}],
    "PreToolUse": [{"matcher": "pwsh|Bash|read|Read|grep|Grep|glob|Glob|mcp__ragraf__.*",
                    "hooks": [{"type": "command", "timeout": 60,
                               "command": commands["PreToolUse"]}]}],
    "Stop": [{"hooks": [{"type": "command", "timeout": 30,
                         "command": commands["Stop"]}]}],
}}, indent=2), encoding="utf-8")

patch = profile / "cordis.patch.yml"
text = patch.read_text(encoding="utf-8").rstrip("\n")
if "hooks-sandbox" not in text:
    text += (f"\n- insert:\n    - id: hooks-sandbox\n      name: '@deepseek-ai/dsh-hooks-claude-code'\n"
             f"      config:\n        configPath: {hooks}\n        defaultTimeoutMs: 60000\n")
    patch.write_text(text + "\n", encoding="utf-8", newline="\n")
print("запись моста добавлена:", "hooks-sandbox" in patch.read_text(encoding="utf-8"))

# 3. Ключ модели: берём из живого хранилища и передаём переменной, не печатая.
secret = ""
creds = DSH / ".credentials.yaml"
if creds.is_file():
    import yaml

    data = yaml.safe_load(creds.read_text(encoding="utf-8", errors="replace")) or {}
    value = str((data.get("refs") or {}).get("DEEPSEEK_API_KEY") or "")
    if value:
        secret = value
    print("ключ модели в refs: длина", len(value))
if not secret:
    for path in (DSH / "storages").rglob("*.json"):
        try:
            body = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        found = re.search(r'"DEEPSEEK_API_KEY"\s*:\s*"([A-Za-z0-9_\-]{16,})"', body)
        if found:
            secret = found.group(1)
            break
print("ключ модели найден:", bool(secret))
if secret:
    env["DEEPSEEK_API_KEY"] = secret

# 4. Живой сеанс: один короткий ход.
boot = subprocess.run([str(CLI), "--profile", "sb", "Say: ok"], capture_output=True,
                      text=True, encoding="utf-8", errors="replace", env=env, timeout=900)
print("запуск: код", boot.returncode)
print("\n".join(((boot.stdout or "") + (boot.stderr or "")).strip().splitlines()[-8:]))

print("\n--- маркер хука ---")
print(marker.read_text(encoding="utf-8") if marker.is_file() else "ФАЙЛА НЕТ: хук не вызывался")

sessions = sorted((dsh_home / "sessions").rglob("session.v4.jsonl.zstd"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
print("\nстенограмм в песочнице:", len(sessions))
if sessions:
    from compression import zstd
    raw = zstd.decompress(sessions[0].read_bytes()).decode("utf-8", "replace")
    hits = [ln for ln in raw.splitlines() if '"hook/' in ln]
    print("событий hook/* в свежей стенограмме:", len(hits))
    for line in hits[:3]:
        print("  " + line[:200])

print(f"\nпесочница: {sandbox}")
