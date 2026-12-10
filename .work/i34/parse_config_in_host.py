"""Проверка конфигурации хуков ВНУТРИ загрузчика клиента.

Отдельный `node` не видит peer-зависимости моста (их даёт загрузчик HARNESS),
поэтому разбор конфигурации делается пробным плагином во время запуска песочного
профиля. Плагин берёт `harness/all-hooks.json` и вызывает `parseClaudeCodeConfig`
самого моста — это ровно тот разбор, который клиент делает при монтировании.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
DSH = HOME / ".dsh"
HARNESS = Path(os.environ.get("LOCALAPPDATA") or (HOME / "AppData" / "Local")) / "Programs" / "DeepSeek Harness"
CLI = HARNESS / "resources" / "runtime" / "cli" / "bin" / "dsh.cmd"

sandbox = Path(sys.argv[1])
profile = sandbox / "dshhome" / "profiles" / "sb"
config = Path(r"C:\AutoClaw\RAGRAF\harness\all-hooks.json")
report = sandbox / "config-parse.json"

probe_dir = profile / "node_modules" / "ragraf-probe"
(probe_dir / "index.js").write_text(f"""
import {{ readFileSync, writeFileSync }} from "node:fs";
const out = {{ entered: true, configPath: {json.dumps(str(config))} }};
try {{
  const bridge = await import("@deepseek-ai/dsh-hooks-claude-code");
  out.exports = Object.keys(bridge);
  const raw = JSON.parse(readFileSync({json.dumps(str(config))}, "utf8"));
  const parse = bridge.parseClaudeCodeConfig;
  if (!parse) {{
    out.error = "parseClaudeCodeConfig не экспортируется";
  }} else {{
    const parsed = parse(raw);
    out.events = Object.keys(parsed.config || {{}});
    out.counts = Object.fromEntries(Object.entries(parsed.config || {{}}).map(
      ([event, groups]) => [event, groups.reduce((n, g) => n + ((g.hooks || []).length), 0)]));
    out.skipped = parsed.skipped || [];
  }}
}} catch (error) {{
  out.error = String(error && error.name) + ": " + String(error && error.message).slice(0, 400);
}}
writeFileSync({json.dumps(str(report))}, JSON.stringify(out, null, 2));
export function apply() {{}}
""", encoding="utf-8")

env = dict(os.environ)
env["DSH_HOME"] = str(sandbox / "dshhome")
boot = subprocess.run([str(CLI), "--profile", "sb", "ping"], capture_output=True, text=True,
                      encoding="utf-8", errors="replace", env=env, timeout=300)
print("запуск: код", boot.returncode)
print("\n".join(((boot.stdout or "") + (boot.stderr or "")).strip().splitlines()[-4:]))
print("\n--- config-parse.json ---")
print(report.read_text(encoding="utf-8") if report.is_file() else "файла нет")
