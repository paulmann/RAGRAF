"""Дополнение обоих файлов правил короткими блоками (английский, по делу).

Задача: вернуть в сжатую редакцию то, что было выброшено из моих правил, и
добавить в правила HARNESS то, что там пропало, — но коротко, чтобы блоки
читались, а не листались.

Порядок безопасный: каждый блок вставляется по ЯКОРЮ (точная строка файла),
повторный запуск ничего не дублирует (проверяется наличие заголовка блока),
результат пишется в `.sandbox-new`, живой файл не трогается.
"""

from __future__ import annotations

import sys
from pathlib import Path

PI = Path(sys.argv[1])
DSH = Path(sys.argv[2])

PI_OPERATION_MAP = """### Operation map (which operation answers which question)
| Question | Operation |
|---|---|
| Entry points: routes, `action=`, `src=`, CLI | `entrypoints` |
| Used nowhere / unreachable | `dead_code` |
| Identical files — which copy is live | `duplicates` |
| Where material lives (global pointer) | `route` |
| How much the index was used | `usage` |
| Index vs live DB: drift, coverage | `db_drift`, `db_cross` |
| Overall structure | `repo_map` |
| Function body (only when needed) | `code` |
| Which corpus answers right now | `context` |

### Staleness thresholds (why `ensure` is cheap after small edits)
- 1–4 file changes → fast reindex; 5–19 → still fast; 20+ or an index older than 15 min → full rebuild with the code graph.
- `freshness --force` after edits. `stale: true` means the facts describe the past, not "almost the present".

### Statistics and task label
- Calls are attributed by agent (`usage --agent "RAGRAF Core"`) and by task.
- Name the task once per session (`ragraf_task` / `query task_set --name "…"`), then report with `task_stats`.
- Report line: calls, facts with `file:line`, share verifiable.

### What the indexer skips (and what it must not skip)
- Always excluded: `.git`, `node_modules`, `vendor`, `.ragraf`, `.zwork`, `__pycache__`, `.venv`, `dist`, `build`, `*_bak*`, `*.min.js`.
- Never excluded globally: `bin`, `cache`, `obj`, `logs`, `storage`, `tmp`, `publish` — in some projects they hold working code; add them per corpus and re-measure the file count.
- Documentation duplicates collapse by `sha256`, never by file name (120 `readme.md` files → 103 distinct).

### Document roles
`doc_role` says what a document **is** — `tech_spec`, `agent_rules`, `acceptance`, `architecture`, `plan`, `report`, `changelog`, `readme`, `reference`. It says nothing about whether it is current: read before quoting.

### Editions and the panel
- Community: search, symbol tree, call graph, schema, live DB layer, local audit. Pro/Enterprise: document graph, OCR, index sharing, secret broker, SSO, SIEM, attestation.
- Panel: `python C:\\AutoClaw\\RAGRAF\\tools\\ragraf-admin.py` → `127.0.0.1:8777` (local only): corpora, index quality, thresholds, usage.
- `ragraf_mode` (`cli`, `mcp-stdio`, `mcp-http`, `both`) names the expected channel; a failed probe is not a broken index.

"""

PI_WRITE_GUARD = """### Masking vs blocking (measured 2026-10-05)
- `[REDACTED_SECRET]` in tool output is display masking only — the file on disk stays byte-identical.
- `artifact_secret_detected` refuses the **whole** file write; the check runs on the final text, not on the diff.
- Trigger: a credential word (`token`, `secret`, `password`, `apikey`, `credential`) followed by `=`/`:` and a value with no space.
- A space, a function call or a plain word defuses it; an edit that removes such a line is allowed, otherwise rewrite the file whole.

"""

PI_SKILLS = """### Slash commands are skills
- `/name` = a skill directory: `%USERPROFILE%\\.dsh\\skills\\<name>\\` (DSH) and `%USERPROFILE%\\.pi\\agent\\skills\\<name>\\` (AutoClaw).
- `SKILL.md` is the contract; `reference/` files are read on demand, not up front.
- RAGRAF family: `ragraf-core` (operations), `ragraf-secrets` (vault), `clean-bom-crlf` (file hygiene), `server-31` (Linux host).

"""

DSH_GATE = """- **Gate (mode `deny`):** file search (`grep`, `rg`, `Select-String`, glob, reading code) is **refused** until the index was used in this session. The refusal names the fix: `ragraf_ensure`, then `search_multi`. Repeating the same search is a loop, not a bypass.
- **More operations:** `entrypoints`, `dead_code`, `duplicates`, `route`, `db_drift`, `db_cross`, `repo_map`, `context` (which corpus answers).
"""

DSH_WIRING = """- **Keep this file under 64 KiB:** the preset's `agent-instructions` budget is 65 536 bytes and an oversized file is dropped whole (measured 2026-11-03: 74 442 bytes → `omitted ~/.dsh/AGENTS.md`).
- **Wiring files:** `$DSH_HOME\\ragraf\\dispatch.py` (locates RAGRAF), `$DSH_HOME\\ragraf\\hooks.json` (hook stages, `--mode=deny`), `$DSH_HOME\\ragraf\\install.json`. Diagnose: `python tools\\install_dsh_plugin.py check --profile desktop`.
"""

DSH_HOOKS = """- **Hooks silent** (no `SessionStart` line, no denials after a client update): the hook bridge is missing from the profile → `install_dsh_plugin.py check`, then `install`, then restart the app.
"""

#: (файл, якорь, вставка, признак «уже вставлено», заголовки +N)
PLAN = [
    (PI, "### Freshness Check\n", PI_OPERATION_MAP, "### Operation map (which operation", "PI: карта операций, пороги, статистика, исключения, роли, издания"),
    (PI, "### Masking vs Blocking\n", PI_WRITE_GUARD, "### Masking vs blocking (measured", "PI: защита записи — маскирование и отказ"),
    (PI, "**Rules:**\n- Don't duplicate reference", PI_SKILLS + "**Rules:**\n- Don't duplicate reference", "### Slash commands are skills", "PI: слэш-команды — навыки"),
    (DSH, "- **Git:** `.ragraf/` must be in `.gitignore`. Run `keep_cut.py` to archive to RAGRAF before deleting project files.\n",
     DSH_GATE, "**Gate (mode `deny`):**", "DSH: гейт и дополнительные операции"),
    (DSH, "  either. Details: `C:\\AutoClaw\\RAGRAF\\docs\\03_implementation\\DSH-PLUGIN.md`.\n",
     DSH_WIRING, "**Keep this file under 64 KiB:**", "DSH: бюджет инструкций и файлы связки"),
    (DSH, "- **Reporting:** Never claim", DSH_HOOKS + "- **Reporting:** Never claim",
     "**Hooks silent**", "DSH: диагностика молчащих хуков"),
]


def main() -> int:
    ok = True
    # Копим правки ПО ФАЙЛУ: каждая следующая применяется к тексту, а не к живому файлу.
    working: dict[Path, str] = {}
    for path, anchor, insert, marker, title in PLAN:
        text = working.get(path) or path.read_text(encoding="utf-8")
        if marker in text:
            print(f"  [SKIP] {title} — уже есть")
            working[path] = text
            continue
        if text.count(anchor) != 1:
            print(f"  [FAIL] {title} — якорь встречается {text.count(anchor)} раз, ожидалось 1")
            ok = False
            continue
        text = text.replace(anchor, insert, 1)
        working[path] = text
        print(f"  [OK ] {title} (+{len(insert.encode('utf-8'))} Б)")
    if not ok:
        return 1
    for path, text in working.items():
        sand = path.with_name(path.name + ".sandbox-new")
        sand.write_text(text, encoding="utf-8", newline="\n")
    print("\nитоги песочниц:")
    for path in (PI, DSH):
        sand = path.with_name(path.name + ".sandbox-new")
        if sand.is_file():
            body = sand.read_text(encoding="utf-8")
            fences = sum(1 for line in body.splitlines() if line.strip().startswith("```"))
            print(f"  {path.name} ({path.parent.name}): {len(body.encode('utf-8'))} Б, "
                  f"строк {body.count(chr(10))}, ограды {fences} "
                  f"({'чётно' if fences % 2 == 0 else 'НЕЧЁТНО'}), "
                  f"разделы ## {body.count(chr(10) + '## ')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
