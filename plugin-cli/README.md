# RAGRAF CLI — local code index for Claude Code without an MCP server

RAGRAF indexes your repository on your own machine: a symbol tree, a call graph,
full-text search, vectors and a database schema parsed from migrations. Every
answer comes with an evidence link — `path:line` — and your code never leaves the
machine.

This plugin is the **CLI-first** way to bring that index into Claude Code. It
registers **no MCP server**: the model calls the RAGRAF CLI through the shell,
so no tool schemas are added to every session and only the operations actually
used cost context.

## What you get in Claude Code

| Component | What it does |
|---|---|
| Skill `ragraf-cli` | when and how to use the index through the CLI: the opening ritual (`catalog` → `ensure` → `freshness`), which operation answers which question, when reading files is allowed, what to do on errors |
| `scripts/ragraf.py` | plugin wrapper: finds your RAGRAF installation, picks the interpreter with dependencies, forwards arguments to `tools/ragraf.py`, tags calls as `claude-code` |
| Hook `SessionStart` | adds one line to the session: corpus, revision, whether the index is fresh (CLI wording, not MCP) |
| Hook `UserPromptSubmit` | the first prompt of a session becomes the task label for usage statistics |
| Hook `PreToolUse` | before file search and reads, reminds the model to ask the index first (mode `warn` by default) |
| Hook `Stop` | appends a per-task usage line (calls, facts, share with `file:line`) |
| `/ragraf-status` | corpus state as a table, read through the CLI |
| `/ragraf-task <name>` | name the current task so index calls are counted in it |
| `/ragraf-search <query>` | quick search through the CLI (`search` / `search_multi`) |

Nothing is always-on except the skill description and command names.

## Install

```text
/plugin marketplace add paulmann/RAGRAF
/plugin install ragraf-cli@ragraf
```

From a shell (equivalent):

```powershell
claude plugin marketplace add <path-to-RAGRAF-checkout>
claude plugin install ragraf-cli@ragraf
```

Do not keep both `ragraf` (the MCP plugin) and `ragraf-cli` enabled at the same
time: both register the same four hooks and they would run twice. Disable one:

```powershell
claude plugin disable ragraf        # keep the CLI plugin only
```

Then, in the project you want indexed:

```powershell
python "${CLAUDE_PLUGIN_ROOT}/scripts/ragraf.py" catalog
python "${CLAUDE_PLUGIN_ROOT}/scripts/ragraf.py" ensure "<project directory>"
python "${CLAUDE_PLUGIN_ROOT}/scripts/ragraf.py" -p "<corpus config>" query search "text" --limit 5
```

`${CLAUDE_PLUGIN_ROOT}` is expanded by Claude Code in plugin skills and
commands. If you call the wrapper from a plain shell, use the absolute path to
`plugin-cli/scripts/ragraf.py` instead.

Requirements:

* **RAGRAF itself is installed** — either a checkout (`RAGRAF_HOME`, or a known
  location such as `C:\AutoClaw\RAGRAF`, `~/RAGRAF`, `~/src/RAGRAF`, `/opt/ragraf`,
  `/usr/local/share/ragraf`) or the Python package (`pip install ragraf`).
  The wrapper locates it at start-up and reports what it found:
  `python scripts/ragraf.py where`.
* **`python` on PATH** — Claude Code runs the hooks with it; the wrapper then
  prefers the project's `.venv` (or `RAGRAF_PYTHON`) so dependencies resolve.
* The **gate hooks** need a checkout (`tools/harness_gate.py` lives there). With
  a package-only installation the CLI, skill and commands work, and hooks write
  to stderr why they are skipped — a session is never broken by that.

## Editions

The plugin is the **Community** edition: free, complete for a single developer,
and limited by licence file, not by a different package.

| Included in Community | Requires a licence |
|---|---|
| search, symbol tree, call graph, schema from migrations, live database layer, local audit | document graph over documents (entities and relations), OCR of scans, index sharing between machines, secret broker token for teams, quality loop |
| CLI, hooks, skill, commands as described above | SSO, SIEM export, offline licence and attestation (Enterprise) |

Paid tiers are described in `EULA.md` (shipped with the plugin) and on the
project page. Without a licence file the CLI runs as Community and refuses gated
operations with a message naming the edition they belong to — it does not
degrade silently.

## Privacy and security

* The index and the CLI are **local**: no listening port, no outbound traffic
  during search. Embeddings are computed locally.
* **No telemetry by default.** Usage statistics stay in the local index
  database; `query task_stats` reads them from there.
* **The hooks do not read your code.** They open the index, read the session id
  and tool name, and write one JSON line back to Claude Code. The gate can only
  *advise* or *block a call*; it cannot rewrite a command.
* **No secrets are collected.** Values are not indexed; they live in RAGRAF's
  local vault and are handed out only with a reason recorded in an audit log.

## Boundaries

* The hook never reindexes: a full rebuild takes minutes. Freshness is reported,
  and the model is asked to run `ensure` first; the gate reminds it before file
  search.
* The plugin does not grant itself permissions. If Claude Code prompts on every
  CLI call, allow the wrapper command narrowly (for example a `Bash(python:*)`
  rule in `permissions.allow`) instead of turning confirmation off.
* The MCP plugin `ragraf` remains available from the same marketplace for clients
  that want typed tools instead of shell calls.

## Support and licence

* Issues and documentation: <https://github.com/paulmann/RAGRAF>
* Licence: Business Source License 1.1 — see `LICENSE`. Notice: `NOTICE`. Paid
  tiers: `EULA.md`.

The reference files in `skills/ragraf-cli/reference/` are byte-identical copies
of the project skill; `SKILL.md` is written for the CLI entry point.
