"""Опыт: грузится ли плагин из профиля и разрешаются ли его peer-зависимости.

Ставим в песочный профиль пробный плагин без зависимостей, который сам пишет
отчёт: вошёл ли он в исполнение, разрешился ли `@deepseek-ai/dsh-llm` (peer моста
хуков) и разрешился ли сам мост. Запускаем песочный профиль через `dsh` и читаем
отчёт. Кредов в песочнице нет, поэтому запуск останавливается на модели — но
монтирование плагинов происходит раньше, и этого достаточно.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HOME = Path(os.path.expanduser("~"))
DSH = HOME / ".dsh"
HARNESS = Path(os.environ.get("LOCALAPPDATA") or (HOME / "AppData" / "Local")) / "Programs" / "DeepSeek Harness"
CLI = HARNESS / "resources" / "runtime" / "cli" / "bin" / "dsh.cmd"

sandbox = Path(tempfile.mkdtemp(prefix="ragraf-probe-"))
dsh_home = sandbox / "dshhome"
profile = dsh_home / "profiles" / "sb"
shutil.copytree(DSH / "profiles" / "headless", profile, dirs_exist_ok=True)
shutil.copy2(DSH / "profiles" / "headless" / "cordis.patch.yml", profile / "cordis.patch.yml")

env = dict(os.environ)
env["DSH_HOME"] = str(dsh_home)
env["RAGRAF_GATE_MODE"] = "warn"

report = sandbox / "probe.json"
print(f"песочница: {sandbox}")

# 1. Ставим в песочный профиль то же, что стоит на живом: мост и протокол.
install = subprocess.run([str(CLI), "plugin", "--profile", "sb", "add",
                          "@deepseek-ai/dsh-hooks-claude-code@0.2.1-rc.5",
                          "@deepseek-ai/dsh-hook-protocol@0.2.1-rc.5"],
                         capture_output=True, text=True, encoding="utf-8",
                         errors="replace", env=env, timeout=900)
print("установка в песочницу: код", install.returncode)
print("\n".join((install.stdout or "").strip().splitlines()[-3:]))

# 2. Пробный плагин: ни одной статической зависимости от @deepseek-ai.
probe_dir = profile / "node_modules" / "ragraf-probe"
probe_dir.mkdir(parents=True, exist_ok=True)
(probe_dir / "package.json").write_text(json.dumps({
    "name": "ragraf-probe", "version": "0.0.0", "type": "module", "main": "index.js",
}, indent=2), encoding="utf-8")
(probe_dir / "index.js").write_text(f"""
import {{ writeFileSync }} from "node:fs";
const out = {{ at: Date.now(), entered: true, cwd: process.cwd() }};
try {{
  const llm = await import("@deepseek-ai/dsh-llm");
  out.llm = Object.keys(llm).length;
}} catch (error) {{
  out.llmError = String(error && error.code) + " " + String(error && error.message).slice(0, 240);
}}
try {{
  const bridge = await import("@deepseek-ai/dsh-hooks-claude-code");
  out.bridge = Object.keys(bridge).length;
}} catch (error) {{
  out.bridgeError = String(error && error.code) + " " + String(error && error.message).slice(0, 240);
}}
writeFileSync({json.dumps(str(report))}, JSON.stringify(out, null, 2));
export const name = "ragraf-probe";
export function apply() {{ writeFileSync({json.dumps(str(report.with_name("mounted.json")))},
  JSON.stringify({{ mounted: true }})); }}
""", encoding="utf-8")

patch = profile / "cordis.patch.yml"
text = patch.read_text(encoding="utf-8").rstrip("\n")
text += "\n- insert:\n    - id: ragraf-probe\n      name: 'ragraf-probe'\n"
patch.write_text(text + "\n", encoding="utf-8", newline="\n")
print("пробный плагин и запись добавлены")

# 3. Запуск: до модели не дойдёт (кредов нет), но плагины монтируются раньше.
boot = subprocess.run([str(CLI), "--profile", "sb", "ping"], capture_output=True,
                      text=True, encoding="utf-8", errors="replace", env=env, timeout=300)
print("\nзапуск: код", boot.returncode)
print("\n".join(((boot.stdout or "") + (boot.stderr or "")).strip().splitlines()[-6:]))

# 4. Что записалось.
for path in (report, report.with_name("mounted.json")):
    print(f"\n--- {path.name} ---")
    print(path.read_text(encoding="utf-8") if path.is_file() else "файла нет")

print(f"\nпесочница осталась: {sandbox}")
