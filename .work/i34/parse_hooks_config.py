"""Разбор нашего файла хуков самим плагином: принимает ли мост конфигурацию.

Плагин уже стоит в песочном профиле (опыт probe_plugin_load.py). Здесь берём его
экспорт `parseClaudeCodeConfig` и подаём `harness/all-hooks.json` — ровно тот файл,
на который смотрит `configPath` живого профиля. Ошибка разбора объяснила бы
молчание хуков: мост в этом случае регистрирует НИЧЕГО и только пишет warning.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sandbox = Path(sys.argv[1])
config = Path(r"C:\AutoClaw\RAGRAF\harness\all-hooks.json")
print("конфиг:", config, "|", config.stat().st_size, "Б")

script = f"""
import {{ readFileSync }} from "node:fs";
const raw = JSON.parse(readFileSync({json.dumps(str(config))}, "utf8"));
const mod = await import("@deepseek-ai/dsh-hooks-claude-code");
const keys = Object.keys(mod);
console.log("экспорты плагина:", keys.join(", "));
const configMod = await import("@deepseek-ai/dsh-hooks-claude-code/lib/index.js").catch(() => null);
const parse = mod.parseClaudeCodeConfig || (configMod && configMod.parseClaudeCodeConfig);
if (!parse) {{ console.log("parseClaudeCodeConfig не экспортируется"); process.exit(0); }}
try {{
  const parsed = parse(raw);
  console.log("разобрано без ошибки; события:", Object.keys(parsed.config).join(", ") || "нет");
  for (const [event, groups] of Object.entries(parsed.config)) {{
    console.log("  " + event + ": групп " + groups.length + ", хуков " +
      groups.reduce((n, g) => n + (g.hooks ? g.hooks.length : 0), 0));
  }}
  console.log("пропущено (не command):", JSON.stringify(parsed.skipped));
}} catch (error) {{
  console.log("ОШИБКА РАЗБОРА:", error && error.message);
}}
"""
proc = subprocess.run(["node", "--input-type=module", "-e", script],
                      cwd=str(sandbox / "dshhome" / "profiles" / "sb"),
                      capture_output=True, text=True, encoding="utf-8", errors="replace",
                      timeout=300)
print("код:", proc.returncode)
print(proc.stdout.strip())
if proc.stderr.strip():
    print("stderr:", proc.stderr.strip()[:800])
