# Install RAGRAF from git and give a harness access to it

One page, executable: from `git clone` to an index a client can query.
This is a **recipe**, not a specification — the normative installation reference is
[`../docs/02_architecture/INSTALL.md`](../docs/02_architecture/INSTALL.md), and a
measured clean-machine run is
[`../docs/03_implementation/INSTALL-FROM-SCRATCH.md`](../docs/03_implementation/INSTALL-FROM-SCRATCH.md).
Where this page and `INSTALL.md` disagree, `INSTALL.md` wins and this page is the bug.

Per-client config paths, templates and smoke scripts are in the sibling directories,
listed in [`index.json`](index.json); the support levels (L0–L4) are explained in
[`../docs/03_implementation/AGENT-INTEGRATIONS.md`](../docs/03_implementation/AGENT-INTEGRATIONS.md).

---

## 0. Preconditions

| Item | Minimum | Check |
|---|---|---|
| Python | 3.13, **full distribution** | `python --version` **and** `python -c "import venv"` |
| Git | any | `git --version` |
| PowerShell | 7.6 (Windows installer only) | `$PSVersionTable.PSVersion` |
| Disk | 3 GB for the tool + 0.5–3 GB per corpus | corpus state lives in `<project>/.ragraf/` |
| Network | first run only | embedding model ≈240 MB, downloaded once |

The second check matters. The installer takes `python` from `PATH`, and an
application-bundled interpreter (IDE or vendor runtime) often ships without the
`venv` module. Measured on this machine 03.12.2026: `scripts/install.ps1` stopped
with `FAIL venv module` and the message *“interpreter … has no venv module. A full
Python 3.13+ distribution is required (not an app-bundled one)”*. That is a correct
refusal, not a bug — pass `-Python` with a full interpreter (`py -0p` lists the
installed ones on Windows).

No API key, no cloud service, no outbound calls at query time.

**The interpreter must be the one that has the dependencies.** The `tools/*.py` wrappers
run the package without installing it, but they do not carry dependencies — the
interpreter you call them with supplies them. The failure signature is a stream of
`ConfigError`: on 2026-12-11 the settings panel, started with a full Python 3.14 that had
no PyYAML, reported *“failed to check: ConfigError”* for 62 of 70 corpora while the same
configs loaded fine through the CLI. From the build after 0.22.0 every entry point checks
PyYAML first: it re-runs itself under the interpreter recorded in `.interpreter` (then
`.venv`, then `~/.ragraf/venv`, or `RAGRAF_PYTHON`), and otherwise stops with exit code 3
naming the exact `pip install -r requirements.txt` command. Put that same interpreter into
the client's `command` field (§5) — `"python"` from PATH is what causes the stream.

## 1. Clone

```powershell
git clone --depth 1 https://github.com/paulmann/RAGRAF.git <repo>
```

Clone **outside** the project you are going to index: a tool tree inside the project
would end up inside the corpus.

## 2. Install into a virtual environment

Windows — the installer creates the environment, installs dependencies and verifies
the result:

```powershell
pwsh -NoProfile -File <repo>\scripts\install.ps1 -SummaryJson <repo>\.install.json
# if PATH python has no venv module:
pwsh -NoProfile -File <repo>\scripts\install.ps1 -Python "C:\Program Files\Python313\python.exe" -SummaryJson <repo>\.install.json
```

Default target is a virtual environment **outside** the repository (`~/.ragraf/venv`),
so a reinstall never lands inside an indexed corpus.

A deployment install — the tool plus client auto-connect — is the root installer of
the checkout (parameters verified 03.12.2026: `-InstallDir`, `-SourceDir`,
`-Repo`, `-Ref`, `-VenvDir`, `-Python`, `-Yes`, `-SkipDeps`, `-SkipClients`,
`-SummaryJson`):

```powershell
pwsh -NoProfile -File <repo>\install.ps1 -SourceDir <repo> -InstallDir C:\RAGRAF -Yes -SummaryJson C:\RAGRAF\install.json
```

`-SourceDir` makes it install the checkout instead of downloading a release
package; `-Yes` keeps it non-interactive. Both installers print in Russian; the
JSON summary is not localised.

Linux / macOS:

```bash
bash <repo>/scripts/ragraf-install.sh --prefix ~/.local
```

Manual equivalent, if the environment must be controlled explicitly:

```powershell
python -m venv <venv>
<venv>\Scripts\python -m pip install -r <repo>\requirements.txt
<venv>\Scripts\python -m pip install -e "<repo>[secrets]" "tree-sitter-language-pack>=1.20,<1.21"
```

**The last constraint is not optional on a checkout whose `pyproject.toml` still allows
`<2.0`.** Measured 03.12.2026 on a fresh clone: `pip install -e .` pulled
`tree-sitter-language-pack` 1.29, which downloads grammars into
`%LOCALAPPDATA%` at first parse and died there with
`DownloadError: Failed to create cache directory … Access is denied (os error 5)`.
A failed parse is not fatal — the file is simply not indexed — so `ensure`
reported success while **710 of 958 files were unparsed**: 958 files yielded
1,289 nodes and 1,844 edges instead of 6,989 and 89,520. Installing 1.20.0 and
reindexing gave `files_ok=709, files_failed=0`. The repository pins `<1.21` from
that measurement on; until a release carries it, pass the constraint yourself.

The `[secrets]` extra (PyNaCl) is only needed for the credential vault and offline
licence signatures; without it the vault answers `crypto_missing` and a paid edition
silently degrades to community.

`scripts/install.ps1` exit codes: `0` success · `1` install error · `2` bad arguments ·
`3` unsuitable environment. Its messages are printed in Russian; `-SummaryJson` is not
localised. Transcript: `~/.ragraf/logs/install-<timestamp>.log`.

## 3. Verify before using

```powershell
<venv>\Scripts\ragraf --version                                      # console command from the wheel
<repo>\.venv\Scripts\python.exe <repo>\tools\ragraf.py --version     # sources via the wrapper
```

Both print `ragraf <version>`. They fail differently, so check both: the console
command proves the package metadata, the wrapper proves the sources are readable.
The wrapper (`tools/ragraf.py`) runs the package **without installing it** — that is
why a half-finished install still gives a working CLI.

## 4. Build the corpus for the project you were asked about

```powershell
<repo>\.venv\Scripts\python.exe <repo>\tools\ragraf.py ensure <project>
```

`ensure` is the command to remember: it registers the corpus, compares the corpus
fingerprint with the indexed one and rebuilds when they differ.

Status values: `actual` (nothing to do) · `reindexed` · `created` · `not_a_project`
(ask the owner before forcing) · `error` (reason printed) · `partial` (the run hit a
limit; the old index stays working).

**The first build has a time budget.** `index.budget_seconds` defaults to 120 s, and
a ~1,000-file corpus does not always finish inside it. Measured 03.12.2026: `ensure`
returned `partial` with exit code 1 and the reason *“time budget exhausted at the
`lexvec` stage: the run was interrupted, the revision is not sealed, the previous
index stays working”*, leaving 149 MB of unclaimed rows. The cure is in the message —
raise the limit in the corpus config and run again:

```yaml
index:
  budget_seconds: 1800
```

The rerun then finishes in seconds (the graph from the interrupted run is reused).
Reclaim the aborted run's space with `ragraf compact --apply`.

**Verify the coverage, not just the status.** A successful `ensure` says nothing
about how much of the tree was actually parsed:

```powershell
<py> <repo>\tools\ragraf.py -p <cfg> query index_status
```

Read the `покрытие` line (or `result.coverage` in JSON): `files_ok` must be close to
`files_failed + files_ok`, and `files_failed` must be 0. A large `files_failed` with a
reported success is the signature of a broken parser pack (see §2), not of a bad
project.

The same state is summarised for you in `result.parse`: `files_total`, `files_failed`,
`share`, up to three `reasons` (status, note, file count) and `warning` — a ready
sentence naming the count, the share and the first cause. `warning` is empty below a
5 % failure share, so its presence always means something.

The first build downloads the embedding model and takes minutes; do not run it under a
tool call with a short timeout. Without Java/Joern the build still succeeds and reports
`capability=degraded`, and `slice` refuses with a reason.

## 5. Register the stdio server in the client

JSON (Claude Code, Cursor, Cline, OpenClaw, OpenCode, Pi, AutoClaw, Manus):

```json
{
  "mcpServers": {
    "ragraf": {
      "command": "C:\\path\\to\\venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\RAGRAF\\tools\\ragraf-mcp.py", "--agent", "my-harness"],
      "env": { "RAGRAF_PROJECT": "C:\\path\\to\\RAGRAF\\config\\ragraf.yaml" }
    }
  }
}
```

TOML (Codex CLI):

```toml
[mcp_servers.ragraf]
command = "C:\\path\\to\\venv\\Scripts\\python.exe"
args = ["C:\\path\\to\\RAGRAF\\tools\\ragraf-mcp.py", "--agent", "codex-cli"]
```

YAML (Hermes, DeepSeek Harness):

```yaml
mcpServers:
  ragraf:
    command: /opt/ragraf/.venv/bin/python
    args: ["/opt/ragraf/tools/ragraf-mcp.py", "--agent", "my-harness"]
    env:
      RAGRAF_PROJECT: /opt/ragraf/config/ragraf.yaml
```

OpenCode and clients built on it (for example MultiTool) keep servers under the `mcp` key, not `mcpServers`, and `command` is an array of strings. See [`opencode/opencode.template.json`](opencode/opencode.template.json) and [`multitool/multitool.template.json`](multitool/multitool.template.json).

Server options: `--project/-p <corpus config>` (or `RAGRAF_PROJECT` / `RAGRAF_CONFIG`),
`--agent` (statistics), `--agent-kind autoclaw|external|internal`, `--access-label`,
`--debug`. Diagnostics go to stderr and never corrupt the protocol stream.

`--project/-p` takes the YAML config FILE. A corpus directory is resolved through
the registry; a directory passed where a file was expected surfaces as
`Permission denied` — Windows reports Errno 13 when a directory is opened as a
file, so this is an argument error, not an ACL problem.

## 6. Prove it works, then report

```powershell
<py> <repo>\tools\ragraf.py -p <cfg> query index_status
<py> <repo>\tools\ragraf.py -p <cfg> query search "a string you know is in the code" --limit 3
<py> <repo>\tools\ragraf.py -p <cfg> query symbol --name a_known_function
```

First line of every answer is the envelope:

```text
[search] rev=rev-0042 capability=full provenance=index found=True
```

Report back: version, corpus revision, the three commands, whether each returned
`found=True`, and every `path:line` you cite. A claim without `path:line` is a guess.

`found=False` on a symbol you can see in the file is a PARSE gap, not a healthy
corpus: the usual cause is a foreign interpreter (no `tree-sitter-language-pack`)
— rerun with `<repo>\.venv\Scripts\python.exe` and `ensure` again, and say what
you observed rather than "the index does not parse this language".

## 7. Daily use: CLI first, MCP second

Same facts, different price. An MCP answer carries the same JSON three times (text
block, a string inside `content`, and `structuredContent`). Measured with identical
arguments (tiktoken `o200k_base`):

| Operation | CLI tokens | MCP tokens | Ratio |
|---|---|---|---|
| `symbol` | 2,198 | 5,327 | 2.4× |
| `search --limit 5` | 350 | 4,245 | 12× |
| `entrypoints` (empty result) | 122 | 1,846 | 15× |
| `callers` (empty result) | 203 | 8,124 | 40× |

Use MCP only for operations the CLI does not expose (`context`, `use_project`) or when
the client cannot run a command.

A ready-to-paste instruction block is in [`CLI-FIRST.md`](CLI-FIRST.md) — English
and Russian, with the place to put it for each kind of client. It states more than
the price: the opening ritual (`catalog` → `ensure` → `freshness` before the first
answer), the source priority, and the closed list of cases where reading files is
allowed at all.

Measured on one corpus (`rev-1755`, 102 tools): the MCP tool list alone costs
44 148 tokens, while CLI `symbol` costs 136 and `search "versiya" --limit 5` costs
496. The prompt does not remove the tool list — only not registering the server
does; it removes the cost of answers.

| Question | Command |
|---|---|
| Bring the corpus up to date | `ensure <project>` |
| Find text / file / name | `query search "<text>" --limit 5` |
| Several patterns at once | `query search_multi --queries "a\|b" --regex` |
| Literal occurrence (not tokens) | `query grep "<pattern>" --limit 20 [--all-hits]` |
| Where is it defined | `query symbol --name <name>` |
| Who calls / is called | `query callers --name <name>`, `query callees --name <name>` |
| What a change touches | `query impact --name <name>` |
| Function body (only when needed) | `query code --name <name> --source index` |
| Table schema / live database | `query schema`, `query db_schema`, `query db_table --table <t>` |
| Before any INSERT/UPDATE | `query write_check <table> --columns "a,b"` |
| Permissions and access | `query policy_trace <function>` |
| Index state and freshness | `query index_status`, `query freshness --force` |

Attribute the work: `query task_set --name "<what you are doing>"` once per session;
`query task_stats` prints the closing report line.

## 8. Reading answers

- `[op] rev=… capability=full|degraded provenance=index|disk found=True|False`.
- `found=False` with exit code 0 is an **empty result**, not an error.
- Exit code `3` means the operation is impossible right now (for example `slice`
  without the code property graph); the reason is printed.
- `stale_warnings` / `! INDEX IS STALE`: the facts describe a previous state — `ensure` first.
- `code_stale: true`: the MCP server process is older than the sources on disk —
  `ragraf server restart` (the client respawns it), or use the CLI.
- `capability=degraded` is honest degradation, not a failure: the answer says what is
  missing instead of pretending.

## 9. When it refuses

| Symptom | Cause | Action |
|---|---|---|
| `EditionRefusal: … no such operations in this build: X` | server process started before operation X existed | `ragraf server restart`, or restart the client |
| `EditionRefusal: … published in edition pro` | paid feature without a valid licence | `ragraf edition` names the state and reason; never edit data files |
| `crypto_missing` | PyNaCl absent | `pip install -e ".[secrets]"`, then restart the server |
| every corpus answers `ConfigError: …` | the process runs on an interpreter without PyYAML | point `command` at `<venv>\Scripts\python.exe`, or `pip install -r requirements.txt`; `RAGRAF_PYTHON` names it explicitly (§0) |
| `not_a_project` | directory has no recognisable source tree | confirm the path with the owner |
| `ensure` succeeds but the index is thin, `files_failed` large | parser pack downloads grammars and cannot | pin `tree-sitter-language-pack>=1.20,<1.21`, `reindex` (§2) |
| `ensure` returns `partial`, code 1 | the run hit `index.budget_seconds` | raise `budget_seconds` in the corpus config, run again (§4) |
| `provenance=disk` | index missing or unusable, files read directly | `ensure` |
| a shell `rg` / `Select-String` call is refused | optional index gate hook in `deny` mode | use the CLI (it counts as index use) or read files; reads are never blocked |
| first query minutes, later fast | embedding model download + vector build | wait once; state is reused from `<project>/.ragraf/` |

## 9.1 Skills over MCP (optional)

The server declares the `io.modelcontextprotocol/skills` extension (SEP-2640), so a
client that speaks it can load skills natively; a client that does not still sees
ordinary resources and the `ragraf_skill_*` tools.

| What | How |
|---|---|
| list skills | `skills/list` (paged, `nextCursor`), or `ragraf_skill_sources` to see where skills live on this machine |
| one skill with digests | `skills/get` by URI, or `ragraf_skill_entry` |
| read a file | `resources/read` with `skill://<source>/<name>/SKILL.md`; reading does **not** activate the skill |
| directory listing | `resources/directory/read` (`directoryRead: true` is declared) |
| move a set to another harness | `ragraf_skill_export` (bundle with a `sha256` manifest), then `ragraf_skill_import` — plan first, `dry_run: false` to write |

Rules that the tool enforces and you should not bypass:

- a bundle is written under `.ragraf/exchange/` — anywhere else inside the corpus
  changes the corpus hash and triggers a full rebuild;
- import writes only declared config keys (`skills`, `instructions`), keeps a
  `*.bak-YYYYMMDD-HHMMSS` copy and can roll back by `operation_id`;
- a skill that is not publishable (bad name, name/frontmatter mismatch, no
  description, over 512 files or 16 MiB) is still transferable as files, but is
  not served over `skill://`; the reason is named in `skill_sources`;
- a tampered bundle fails `skill_verify` and `import` refuses before writing.

## 10. Boundaries

- **Static analysis only** — runtime values and dynamic dispatch are outside the model.
- **Read-only on databases** — the live layer reads schema and samples; personal and
  secret columns are excluded before the fetch; there is no write or DDL path.
- **No secret material** — files classified as secret-bearing are never opened,
  printed or indexed; the index records name, size and rule only.
- **One corpus per project** — state in `<project>/.ragraf/`, which belongs in
  `.gitignore` and in nobody's patch.
- **Licence BUSL-1.1** — editions and paid features are declared in
  `src/ragraf/edition_baseline.json`; an operation outside your edition is refused
  with a reason instead of half-executing.
