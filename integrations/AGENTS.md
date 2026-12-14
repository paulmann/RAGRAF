# AGENTS.md — working with the RAGRAF integrations folder

This file is for an agent that was pointed at this repository and told to
"integrate RAGRAF" or "install RAGRAF from git". Read it before touching anything.

## Read this first

| If you need | Read |
|---|---|
| One page that gets you from `git clone` to a working index | [`HARNESS-INTEGRATION.md`](HARNESS-INTEGRATION.md) |
| Normative installation reference (Windows, Linux, upgrade, offline, service) | [`../docs/02_architecture/INSTALL.md`](../docs/02_architecture/INSTALL.md) |
| What was measured on a clean machine, step by step | [`../docs/03_implementation/INSTALL-FROM-SCRATCH.md`](../docs/03_implementation/INSTALL-FROM-SCRATCH.md) |
| The level model (L0–L4) and which client is actually supported | [`../docs/03_implementation/AGENT-INTEGRATIONS.md`](../docs/03_implementation/AGENT-INTEGRATIONS.md) |
| A ready-made instruction block that makes an agent use the CLI first | [`CLI-FIRST.md`](CLI-FIRST.md) |
| Your specific client: config path, template, smoke script | the matching subdirectory here, listed in [`index.json`](index.json) |

`HARNESS-INTEGRATION.md` is a recipe, not a second specification. Where the two
disagree, `docs/02_architecture/INSTALL.md` wins and the recipe is the bug.

## Rules that keep the result honest

1. **Every fact carries `path:line`.** An answer from the index without a
   location is a guess; do not present it as a finding.
2. **`ensure` before you trust anything.** A stale index describes the past.
   `query index_status` says whether the facts are current.
3. **CLI first, MCP second.** The CLI is 2–40× cheaper per answer and always reads
   the current sources; the MCP server keeps the code it started with.
4. **Never edit the corpus state.** `<project>/.ragraf/` is data, not source;
   changing it by hand corrupts the freshness check.
5. **No secrets in files, command lines or chat.** RAGRAF has a vault
   (`[secrets]` extra); use it or ask the owner.
6. **Ask before destructive or irreversible steps:** deleting a corpus, `--force`
   reindex over someone's state, force-push, `DROP`/`ALTER` on a live database.
   Installing dependencies into a fresh virtual environment is not destructive.
7. **Report what you could not verify.** A named gap is worth more than a
   confident sentence.
8. **The opening procedure is mandatory, not advisory.** `catalog` -> `ensure`
   -> `freshness` runs before the first substantive answer to any request about
   code, schema or project documents, unless the user explicitly opts out for
   that chat. A missing corpus is created by `ensure <project dir>`; a stale one
   is brought up to date by the same call. Neither case is a licence to read
   files: an error is retried through the other channel and named, and only an
   unavailable RAGRAF (no python, no permission, server down) allows a file
   fallback with the reason stated.
9. **`-p` is a config FILE, not a project directory.** Pass `config/<name>.yaml`.
   A corpus directory is now resolved through the registry, but do not rely on
   guessing: read the config path from `catalog`. A directory passed where a
   file was expected reports `Permission denied` on Windows (opening a directory
   as a file is Errno 13), which is an argument error, not an ACL problem — do
   not ask for wider permissions and do not replace `ensure` with `index`.

## When something refuses

| Refusal | Meaning | Action |
|---|---|---|
| `EditionRefusal: ... no such operations in this build` | the server process predates the code on disk | `ragraf server restart`, or restart the client |
| `EditionRefusal: ... published in edition pro` | paid feature, no valid licence | `ragraf edition` for the state and reason; do not edit data files |
| `not_a_project` | the directory does not look like a project | confirm the path with the owner; do not silently read files |
| `status: error` from `ensure` | the corpus could not be built | read `reason`, repeat through the other channel, report the code and text |
| no corpus in `catalog` | the project was never indexed | `ensure <project dir>` — it registers and builds the index |
| `stale` in an answer | index behind the code | `ensure <project dir>` (or `query ... --reindex-on-stale`) |
| `crypto_missing` | PyNaCl missing | `pip install -e ".[secrets]"`, then restart the server |
| `ConfigError: не установлен PyYAML …` on every corpus | the process runs on an interpreter without the dependencies | start it with `<RAGRAF>\.venv\Scripts\python.exe`, run `pip install -r requirements.txt`, or set `RAGRAF_PYTHON`; the build after 0.22.0 re-runs itself when a working interpreter is nearby (`HARNESS-INTEGRATION.md` §0) |
| `ConfigError: … Permission denied` on a config path | `-p` received a DIRECTORY: on Windows opening a directory as a file is `Errno 13` | pass `-p config/<name>.yaml`, or the corpus directory (it now resolves via the registry); this is not an ACL problem — do not widen permissions, do not swap `ensure` for `index` |
| `code_stale: true` in an answer | process older than disk | restart the server, or use the CLI |
