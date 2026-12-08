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

## When something refuses

| Refusal | Meaning | Action |
|---|---|---|
| `EditionRefusal: ... no such operations in this build` | the server process predates the code on disk | `ragraf server restart`, or restart the client |
| `EditionRefusal: ... published in edition pro` | paid feature, no valid licence | `ragraf edition` for the state and reason; do not edit data files |
| `not_a_project` | the directory does not look like a project | confirm the path with the owner |
| `crypto_missing` | PyNaCl missing | `pip install -e ".[secrets]"`, then restart the server |
| `code_stale: true` in an answer | process older than disk | restart the server, or use the CLI |
