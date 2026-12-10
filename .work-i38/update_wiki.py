import pathlib
import shutil

WIKI = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF.wiki")
STAGE = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i38")

# 1. Новая страница.
shutil.copyfile(STAGE / "14-Claude-Code-Plugin.md", WIKI / "14-Claude-Code-Plugin.md")
print("страница 14-Claude-Code-Plugin.md добавлена")

# 2. Home: бейджи, версия, блок про плагин, ссылки.
home = WIKI / "Home.md"
text = home.read_text(encoding="utf-8")
replacements = [
    ('[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](https://github.com/paulmann/RAGRAF/blob/main/LICENSE)',
     '[![License: BUSL-1.1](https://img.shields.io/badge/license-BUSL--1.1-blue.svg)](https://github.com/paulmann/RAGRAF/blob/main/LICENSE)'),
    ('[![MCP tools](https://img.shields.io/badge/MCP-40%20tools-8A2BE2)](06-MCP-Integration)',
     '[![MCP tools](https://img.shields.io/badge/MCP-74%20tools-8A2BE2)](06-MCP-Integration)'),
    ('[![Facade ops](https://img.shields.io/badge/facade-38%20operations-success)](04-Operations-Reference)',
     '[![Facade ops](https://img.shields.io/badge/facade-67%20operations-success)](04-Operations-Reference)\n'
     '[![Version](https://img.shields.io/badge/version-0.5.6-informational)](https://github.com/paulmann/RAGRAF/releases)'),
    ('1. **[Operations Reference](04-Operations-Reference)** — all 38 operations + the answer envelope',
     '1. **[Operations Reference](04-Operations-Reference)** — all 67 operations + the answer envelope'),
    ('4. **[Troubleshooting](10-Troubleshooting)** — recovery recipes',
     '4. **[Claude Code plugin](14-Claude-Code-Plugin)** — one-command install: MCP, hooks, skill, commands\n'
     '5. **[Troubleshooting](10-Troubleshooting)** — recovery recipes'),
]
for old, new in replacements:
    if old not in text:
        print("Home: не найдено —", old[:60])
        continue
    text = text.replace(old, new, 1)

plugin_block = """---

## 🔌 Use it from Claude Code

```text
/plugin marketplace add paulmann/RAGRAF
/plugin install ragraf@ragraf
```

One command brings the MCP server, four hooks (session facts, task label, gate before file
search, per-task usage line), the `ragraf-core` skill and two slash commands. The plugin is
the **Community** edition: nothing to license, nothing leaves the machine. Details —
**[14 · Claude Code Plugin](14-Claude-Code-Plugin)**.

"""
if "Use it from Claude Code" not in text:
    marker = "---\n\n## Start here"
    if marker in text:
        text = text.replace(marker, plugin_block + "## Start here", 1)
    else:
        print("Home: не найден якорь для блока плагина")

# Ссылки: глобальный сайт рядом с русским.
if "raggraf.com" not in text and "ragraf.ru" in text:
    text = text.replace("(https://ragraf.ru)", "(https://raggraf.com)")
    print("Home: ссылка на сайт переведена на raggraf.com")
home.write_text(text, encoding="utf-8")

# 3. Sidebar: новый пункт.
sidebar = WIKI / "_Sidebar.md"
text = sidebar.read_text(encoding="utf-8")
if "14 · Claude Code Plugin" not in text:
    target = "- [09 · Admin Panel](09-Admin-Panel)"
    assert target in text
    text = text.replace(target, target + "\n- [14 · Claude Code Plugin](14-Claude-Code-Plugin)", 1)
    if "raggraf.com" not in text and "ragraf.ru" in text:
        text = text.replace("(https://ragraf.ru)", "(https://raggraf.com)")
    sidebar.write_text(text, encoding="utf-8")
    print("sidebar: пункт 14 добавлен")

# 4. 06-MCP-Integration: раздел про плагин.
page = WIKI / "06-MCP-Integration.md"
text = page.read_text(encoding="utf-8")
section = """
## Claude Code: install as a plugin

Claude Code 2.1.316 installs the whole integration — MCP server, four hooks, the skill and
two slash commands — from a marketplace that lives in this repository:

```text
/plugin marketplace add paulmann/RAGRAF
/plugin install ragraf@ragraf
```

No `.mcp.json` editing and no manual hook wiring. Note the tool names: a plugin server is
mounted as `mcp__plugin_ragraf_ragraf__ragraf_<tool>`, while a server registered directly in
`~/.claude.json` is `mcp__ragraf__ragraf_<tool>`; the gate and the skill understand both.
What the hooks do, the token cost and the boundaries are on
[14 · Claude Code Plugin](14-Claude-Code-Plugin); the manual route is
`docs/03_implementation/CLAUDE_CODE_INTEGRATION.md`.

"""
if "install as a plugin" not in text:
    text = text.rstrip("\n") + "\n" + section
    page.write_text(text, encoding="utf-8")
    print("06-MCP-Integration: раздел про плагин добавлен")

# 5. 04-Operations-Reference: числа поверхности.
ops = WIKI / "04-Operations-Reference.md"
text = ops.read_text(encoding="utf-8")
if "**38**" in text:
    text = text.replace("**38**", "**67**")
    text = text.replace("All 38 facade operations", "All 67 facade operations")
    text = text.replace("re-measured 2026-10-16", "re-measured 2026-11-03")
    ops.write_text(text, encoding="utf-8")
    print("04-Operations-Reference: 38 → 67")
