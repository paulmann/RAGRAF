# -*- coding: utf-8 -*-
"""CLI-плагин Claude Code: состав, отсутствие MCP, обёртка и клиентский валидатор.

Проверяется то, что чтением не подтвердить:

  1. манифесты `plugin-cli` и маркетплейса называют `ragraf-cli` и версию кода;
  2. у плагина НЕТ MCP-сервера (ни `.mcp.json`, ни `mcpServers`);
  3. хуки и команды зовут обёртку `scripts/ragraf.py`, а не инструменты MCP;
  4. обёртка находит установку, передаёт аргументы в CLI и отвечает на хук
     протоколом клиента с текстом про CLI-канал (не про MCP-сервер);
  5. справочники навыка побайтово равны проектным, а клиент `claude` (если он
     есть) пропускает плагин валидатором.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / "plugin-cli"
LAUNCHER = PLUGIN / "scripts" / "ragraf.py"
SKILLS = REPO / "docs" / "skills" / "ragraf-core"

PASS = 0
FAIL = 0


def check(condition: bool, title: str, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [OK ] {title}")
    else:
        FAIL += 1
        print(f"  [FAIL] {title}" + (f"\n      {detail}" if detail else ""))


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def code_version() -> str:
    init = (REPO / "src" / "ragraf" / "__init__.py").read_text(encoding="utf-8")
    for line in init.splitlines():
        if line.startswith("__version__"):
            return line.split('"')[1]
    return ""


def main() -> int:
    version = code_version()
    print("1. Манифесты CLI-плагина и маркетплейса")
    manifest = load(PLUGIN / ".claude-plugin" / "plugin.json")
    market = load(REPO / ".claude-plugin" / "marketplace.json")
    check(manifest.get("name") == "ragraf-cli", "plugin.json называет плагин ragraf-cli",
          str(manifest.get("name")))
    check(bool(version) and manifest.get("version") == version,
          "версия CLI-плагина совпадает с кодом",
          f"плагин {manifest.get('version')}, код {version}")
    listed = [p for p in market.get("plugins") or [] if p.get("name") == "ragraf-cli"]
    check(bool(listed) and listed[0].get("source") == "./plugin-cli",
          "маркетплейс объявляет ragraf-cli из ./plugin-cli",
          json.dumps(listed[:1])[:200])
    check(bool(listed) and listed[0].get("version") == version,
          "версия в маркетплейсе совпадает с кодом",
          str(listed[0].get("version") if listed else ""))
    check((PLUGIN / ".claude-plugin" / "icon.png").is_file(),
          "иконка каталога на месте")
    check(bool(manifest.get("displayName")), "у плагина есть displayName")
    readme = (PLUGIN / "README.md").read_text(encoding="utf-8")
    check(len(readme) > 1000 and all(w in readme for w in ("Install", "Privacy", "Boundaries")),
          "README описывает установку, приватность и границы")
    for name, source in (("LICENSE", REPO / "LICENSE"),
                         ("NOTICE", REPO / "NOTICE"),
                         ("EULA.md", REPO / "community" / "EULA.md")):
        target = PLUGIN / name
        check(target.is_file() and target.read_bytes() == source.read_bytes(),
              f"{name} в CLI-плагине совпадает с источником")

    print("2. MCP нет, канал — CLI")
    check(not (PLUGIN / ".mcp.json").exists(), "у CLI-плагина нет .mcp.json")
    check("mcpServers" not in manifest, "в манифесте нет mcpServers")
    hooks = load(PLUGIN / "hooks" / "hooks.json")
    events = hooks.get("hooks") if isinstance(hooks.get("hooks"), dict) else {}
    check(set(events) == {"SessionStart", "UserPromptSubmit", "PreToolUse", "Stop"},
          "в хуках те же четыре события", ", ".join(sorted(events)))
    commands_text: list[str] = []
    for event in events.values():
        for entry in event or []:
            for hook in entry.get("hooks") or []:
                commands_text.append(str(hook.get("command") or ""))
    check(len(commands_text) == 4 and all(
        "scripts/ragraf.py" in text and " hook " in text for text in commands_text),
        "все четыре хука зовут scripts/ragraf.py hook", "\n".join(commands_text))
    check(not any("mcp__" in text for text in commands_text),
          "в командах хуков нет MCP-инструментов")
    skill = (PLUGIN / "skills" / "ragraf-cli" / "SKILL.md").read_text(encoding="utf-8")
    check(all(token in skill for token in ("scripts/ragraf.py", "catalog", "ensure", "freshness")),
          "навык называет обёртку и ритуал входа")
    check("mcp__ragraf__" not in skill and "mcp__plugin" not in skill,
          "навык не ссылается на инструменты MCP")
    for relative in ("reference/operations.md", "reference/repair.md"):
        same = ((PLUGIN / "skills" / "ragraf-cli" / relative).read_bytes()
                == (SKILLS / relative).read_bytes())
        check(same, f"{relative} в CLI-плагине побайтово равен проектному")
    commands = sorted(p.name for p in (PLUGIN / "commands").glob("*.md"))
    check(commands == ["ragraf-search.md", "ragraf-status.md", "ragraf-task.md"],
          "три команды на месте", ", ".join(commands))
    for name in commands:
        text = (PLUGIN / "commands" / name).read_text(encoding="utf-8")
        check("scripts/ragraf.py" in text and "mcp__" not in text,
              f"команда {name} работает через CLI-обёртку")

    print("3. Обёртка: поиск установки, CLI, хук")
    where = subprocess.run([sys.executable, str(LAUNCHER), "where"],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
    located = {}
    try:
        located = json.loads(where.stdout or "{}")
    except ValueError:
        located = {}
    check(located.get("mode") in ("checkout", "package"),
          "обёртка находит установку RAGRAF", str(located)[:200])
    version_run = subprocess.run([sys.executable, str(LAUNCHER), "--version"],
                                 capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=180)
    check(version_run.returncode == 0 and bool(version)
          and version in (version_run.stdout or "") + (version_run.stderr or ""),
          "обёртка передаёт аргументы в CLI RAGRAF (--version)",
          ((version_run.stdout or "") + (version_run.stderr or ""))[-200:])
    payload = json.dumps({"session_id": "test-cli-plugin", "cwd": str(REPO),
                          "hook_event_name": "SessionStart", "source": "startup"})
    # Состояние гейта — во временном файле и с пометкой тестовой сессии:
    # проверка не имеет права писать в боевые счётчики и метки задач.
    hook_state = (Path(tempfile.mkdtemp(prefix="ragraf-cli-plugin-state-"))
                  / "gate_state.json")
    hook_env = {**os.environ, "RAGRAF_GATE_TEST": "1",
                "RAGRAF_GATE_STATE": str(hook_state)}
    hook_run = subprocess.run([sys.executable, str(LAUNCHER), "hook", "session-start"],
                              input=payload, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=180,
                              env=hook_env)
    hook_json = {}
    try:
        hook_json = json.loads(hook_run.stdout or "{}")
    except ValueError:
        hook_json = {}
    out = hook_json.get("hookSpecificOutput") or {}
    context = str(out.get("additionalContext") or "")
    check(out.get("hookEventName") == "SessionStart",
          "хук через обёртку отвечает по протоколу", str(hook_run.stdout)[:200])
    check("CLI плагина" in context and "MCP-сервер стартует" not in context,
          "SessionStart говорит о CLI-канале, а не о MCP-сервере", context[:300])

    print("4. Валидатор клиента и публикационный пакет")
    cli = shutil.which("claude")
    if cli:
        validated = subprocess.run([cli, "plugin", "validate", str(PLUGIN)],
                                   capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=300)
        check(validated.returncode == 0, "claude plugin validate пропускает CLI-плагин",
              ((validated.stdout or "") + (validated.stderr or ""))[-300:])
        profiled = subprocess.run([cli, "plugin", "validate", str(PLUGIN),
                                   "--profile", "directory"],
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=300)
        check(profiled.returncode == 0, "claude plugin validate --profile directory пропускает CLI-плагин",
              ((profiled.stdout or "") + (profiled.stderr or ""))[-300:])
    else:
        check(True, "claude plugin validate: CLI не найден — проверка пропущена (названо)")

    out = Path(tempfile.mkdtemp(prefix="ragraf-cli-pkg-"))
    try:
        packaged = subprocess.run(
            [sys.executable, str(REPO / "tools" / "package_plugin.py"),
             "--plugin", "cli", "--out", str(out), "--no-validate"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=300)
        archive = out / f"ragraf-cli-community-{version}.zip"
        form_path = out / f"ragraf-cli-community-{version}.submission.json"
        form = load(form_path) if form_path.is_file() else {}
        check(packaged.returncode == 0 and archive.is_file(),
              "пакет CLI-плагина собирается", (packaged.stdout + packaged.stderr)[-300:])
        check(form.get("plugin_path") == "plugin-cli" and form.get("name") == "ragraf-cli"
              and form.get("version") == version and form.get("edition") == "community",
              "бланк подачи называет путь, имя, версию и Community", json.dumps(form)[:250])
        if archive.is_file():
            import hashlib

            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            check(form.get("package_sha256") == digest,
                  "sha256 в бланке CLI-плагина совпадает с пакетом")
        else:
            check(False, "sha256 в бланке CLI-плагина совпадает с пакетом", "пакета нет")
        check((REPO / "docs" / "03_implementation" / "PLUGINS-PUBLISHING.en.md").is_file(),
              "английская инструкция публикации обоих плагинов на месте")
    finally:
        shutil.rmtree(out, ignore_errors=True)

    print()
    print(f"Итог: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
