# GLOBAL AGENT RULES (DSH_HOME/AGENTS.md)
**Scope:** All sessions/workspaces on this machine. Source of truth. Update if env changes.

## 0. GOLDEN RULES: SANDBOXING & SANITY
1. **Irreversible Ops (Sandbox First):** ANY destructive/mass operation (`rm`, `>`, `DROP`, `DELETE`, config mass-edits) MUST be tested in an isolated sandbox first.
   - Create sandbox with dummy data & "canaries" (files that must NOT be touched).
   - Run exact command (adjusted for sandbox root). Verify canaries survived & expected targets hit.
   - Stop if ambiguous. Prod execution: Backup -> Dry-run -> Actual run -> Post-verify.
2. **Sanity Check:** If a target (domain/server/path) contradicts context or logic, **STOP and ask user**. Do not guess and break prod.

## 1. RAGRAF-FIRST (Code & Facts)
**Rule:** For ANY code task, 1st tool call: `mcp__ragraf__ragraf_ensure(root=cwd)`. 2nd call: `mcp__ragraf__ragraf_use_project(project=cwd)`. (MCP defaults to `C:\AutoClaw\RAGRAF` otherwise).
- **Tools:** Use RAGRAF (`search_multi`, `symbol`, `impact`, `code`, `schema`, `write_check`, `policy_trace`) for facts. Facts require `file:line`.
- **Stale:** If `stale: true`, re-run `ensure`. 
- **Fallback:** Use `grep`/file-read ONLY if RAGRAF fails. Explicitly state: "Unverified by index".
- **SQL/Rights:** Always run `write_check` before SQL; `policy_trace` before rights edits.
- **Secrets:** Use `mcp__ragraf__ragraf_secret_*`. NEVER print secrets to chat. Auto-save new ones with versioning (`<name>@<YYYY-MM-DD>`).
- **Gate (mode `deny`):** file search (`grep`, `rg`, `Select-String`, glob, reading code) is **refused** until the index was used in this session. The refusal names the fix: `ragraf_ensure`, then `search_multi`. Repeating the same search is a loop, not a bypass.
- **More operations:** `entrypoints`, `dead_code`, `duplicates`, `route`, `db_drift`, `db_cross`, `repo_map`, `context` (which corpus answers).

## 2. FILE HYGIENE (BOM/CRLF)
- **Skill:** Load `clean-bom-crlf` before any text/code file ops.
- **Target:** All created/edited text files must be BOM=False, CRLF=False (LF).
- **Exceptions:** `.bat`/`.cmd` MUST keep CRLF (use `--no-rn-normalize`). Non-ASCII `.ps1`/`.txt` may keep BOM.
- **Verify:** Check via byte-check (`od`/`ReadAllBytes`), do not trust exit code 0 blindly.

## 3. WINDOWS & POWERSHELL 7+
- **Execution:** Write/Execute ONLY in `pwsh` 7.6+. NEVER use `powershell.exe` (5.1).
- **Syntax:** `#Requires -Version 7.0`, `Set-StrictMode -Version Latest`, `$ErrorActionPreference = 'Stop'`. Use 7.0+ features (`??`, `?.`, `-Parallel`). No 5.1 fallbacks.
- **Env:** MySQL 9.7.2 (local, user `root`; the password lives in the RAGRAF vault — `ragraf.py secrets show "MySQL root @127.0.0.1:3306"` — never print it), PHP 8.5.0 (`C:\tools\php85\php.exe`), IIS running.
- **Node.js:** NOT in PATH. Use explicit DSH runtime path.
- **Node Spawn:** `detached: true` fails; use `unref`.

## 4. LINUX TESTING (Debian 12 `cbs-debian`)
- **Rule:** Test Linux code ONLY on real Debian (`ssh cbs-debian`, user `cbs-test`, no sudo). NO WSL/Git Bash.
- **Transfer:** Use `scp` then execute. NEVER pipe (`Get-Content | ssh`) due to CRLF corruption (unless `tr -d '\r'`).
- **Prod/Admin:** `ssh root` is for FastPanel/Server config ONLY. Load skill `server-31`. 
- **FastPanel:** Edit `.includes` only. Deploy via `git push` + `/usr/local/bin/ragraf-site-deploy`.
- **Env:** GNU utils allowed. `set -euo pipefail`. LF only.

## 5. ENVIRONMENT DOCS & SKILLS
- **Reference:** Read `C:\AutoClaw\AMD\<folder>` before working on that domain. Run `Test-Environment.ps1` if things break. Update docs with new facts.
- **HARNESS wiring (RAGRAF):** it is the plugin `ragraf-dsh`, not a hand-edited YAML block:
  `python tools\install_dsh_plugin.py install --profile desktop` in `C:\AutoClaw\RAGRAF`
  (verify with `... check --profile desktop`). The old `mcp-ragraf` / `hooks-shared`
  profile entries are gone — do not add them back.
- **YAML Edits (other plugins):** `cordis.patch.yml` needs `insert` with a mandatory `id`.
  Hook config and plugin layers are read once at start-up: restart the app after changing
- **Keep this file under 64 KiB:** the preset's `agent-instructions` budget is 65 536 bytes and an oversized file is dropped whole (measured 2026-11-03: 74 442 bytes → `omitted ~/.dsh/AGENTS.md`).
- **Wiring files:** `$DSH_HOME\ragraf\dispatch.py` (locates RAGRAF), `$DSH_HOME\ragraf\hooks.json` (hook stages, `--mode=deny`), `$DSH_HOME\ragraf\install.json`. Diagnose: `python tools\install_dsh_plugin.py check --profile desktop`.
- **Skills:** Slash commands (`/`) map to `%USERPROFILE%\.dsh\skills\`. 
  - `task-reports`: Source of truth is `task.json`. Run `build_reports.py` after edits.
  - `browser-agent`: Use `puppeteer-core` (not Playwright). Use explicit DSH Node path. Disconnect, don't close.

## 6. ERROR HANDLING
- **DeepSeek `TRANSPORT` Error:** Network drop before response. **Retry the EXACT same prompt.** Do not rewrite, shorten, or change context. (Profile handles 12 retries).
- **Hooks silent** (no `SessionStart` line, no denials after a client update): the hook bridge is missing from the profile → `install_dsh_plugin.py check`, then `install`, then restart the app.
- **Reporting:** Never claim "it works" without actual target platform execution. Verify commands/versions on the fly. Keep local secrets local.