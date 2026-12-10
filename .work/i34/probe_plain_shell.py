"""Проверка: виновата ли песочная оболочка — заменить её на обычную и повторить.

В профиле смонтированы `dsh-pwsh-sandbox` и `dsh-bash-sandbox`; сборка содержит
и обычные `dsh-pwsh-local` / `dsh-bash-local`. Если с обычной оболочкой хук
запускается (exitCode 0 и файл-маркер), причина 0xC0000142 — песочница.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import yaml

HOME = Path(os.path.expanduser("~"))
HARNESS = Path(os.environ.get("LOCALAPPDATA") or (HOME / "AppData" / "Local")) / "Programs" / "DeepSeek Harness"
CLI = HARNESS / "resources" / "runtime" / "cli" / "bin" / "dsh.cmd"

sandbox = Path(sys.argv[1])
dsh_home = sandbox / "dshhome"
profile = dsh_home / "profiles" / "sb"
hooks = sandbox / "hooks.json"
marker = sandbox / "plain-marker.txt"

# Файл хуков: простой маркер через cmd.exe (никаких наших путей).
hooks.write_text(
    '{"hooks":{"Stop":[{"hooks":[{"type":"command","timeout":30,'
    f'"command":"C:/Windows/System32/cmd.exe /c echo PLAIN-RAN >> {marker}"}}]}}'
    "}}", encoding="utf-8")

patch = profile / "cordis.patch.yml"
text = patch.read_text(encoding="utf-8")
if "pwsh-plain" not in text:
    text = text.rstrip("\n") + """

# Опыт: обычная оболочка вместо песочной.
- id: pwsh-sandbox
  disabled: true
- id: bash-sandbox
  disabled: true
- insert:
    - id: pwsh-plain
      name: '@deepseek-ai/dsh-pwsh-local'
    - id: bash-plain
      name: '@deepseek-ai/dsh-bash-local'
"""
    patch.write_text(text + "\n", encoding="utf-8", newline="\n")
print("патч профиля обновлён (песочная оболочка отключена)")

creds = yaml.safe_load((HOME / ".dsh" / ".credentials.yaml").read_text(encoding="utf-8")) or {}
env = dict(os.environ)
env["DSH_HOME"] = str(dsh_home)
env["DEEPSEEK_API_KEY"] = str((creds.get("refs") or {}).get("DEEPSEEK_API_KEY") or "")

boot = subprocess.run([str(CLI), "--profile", "sb", "Say: ok"], capture_output=True, text=True,
                      encoding="utf-8", errors="replace", env=env, timeout=900)
print("запуск: код", boot.returncode)
tail = ((boot.stdout or "") + (boot.stderr or "")).strip().splitlines()[-5:]
print("\n".join(tail))

print("\nмаркер:", marker.is_file())
if marker.is_file():
    print("  " + marker.read_text(encoding="utf-8").strip())

sessions = sorted((dsh_home / "sessions").rglob("session.v4.jsonl.zstd"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
from compression import zstd

raw = zstd.decompress(sessions[0].read_bytes()).decode("utf-8", "replace")
for line in raw.splitlines():
    if '"hook/' in line:
        print("  " + line[:260])
