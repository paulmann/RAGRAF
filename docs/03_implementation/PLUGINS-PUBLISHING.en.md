# Publishing the RAGRAF plugins for Claude Code (MCP and CLI)

This document is the English, owner-facing runbook for publishing both plugins
shipped by this repository:

| Plugin | Directory | Channel | Marketplace slug |
|---|---|---|---|
| **RAGRAF Community** | `plugin/` | MCP server (`ragraf`, stdio, local) | `ragraf` |
| **RAGRAF CLI** | `plugin-cli/` | CLI wrapper `scripts/ragraf.py` (no MCP server) | `ragraf-cli` |

Both are declared in the same marketplace manifest,
`.claude-plugin/marketplace.json`, and are versioned together with the RAGRAF
code base. The publishing flow has two independent targets:

1. **The GitHub marketplace in this repository** — makes the plugins installable
   by anyone with `/plugin marketplace add paulmann/RAGRAF`.
2. **The Anthropic plugin directory** — makes each plugin discoverable in the
   plugin directory. Submission is an owner action on
   <https://claude.ai/directory/manage>.

Nothing in this document pushes to GitHub or submits to the portal
automatically. The packaging tool only prepares and validates local artifacts.

---

## 1. Prerequisites

- RAGRAF is installed or available as a checkout; the commands below are run from
  the repository root.
- Python 3.13 with project dependencies (`.venv` recommended).
- Claude Code CLI (`claude`) on `PATH` for validation (version 2.1.316 was used
  for the measurements below).
- GitHub push access to `paulmann/RAGRAF` (HTTPS credentials) for the public
  marketplace step.
- A `claude.ai` account connected to the same GitHub account for the Anthropic
  directory step.

Keep the versions aligned before packaging:

```powershell
python tools/install_claude_code.py --sync-plugin
```

This copies the shared skill references and licence files into both plugin
folders and writes the code version from `src/ragraf/__init__.py` into:

- `plugin/.claude-plugin/plugin.json`
- `plugin-cli/.claude-plugin/plugin.json`
- `.claude-plugin/marketplace.json` (both plugin entries)

---

## 2. Build and validate both packages

```powershell
python tools/package_plugin.py --all
```

The default output directory is outside the live tree (`%TEMP%\ragraf-plugin-dist`
on Windows). To choose another directory, pass `--out <dir>`. Do not create the
output directory inside the repository root: files there are not part of the
release manifest and will be reported as "files without a place".

For each plugin the tool:

1. runs preflight checks (manifest name/version, marketplace entry, description,
   licence files, icon, README sections `Install`, `Privacy`, `Boundaries`, and
   the channel rule — MCP must ship `.mcp.json`, CLI must not);
2. copies the plugin folder into a staging directory and builds a `.zip`;
3. runs the Claude Code validator twice:
   `claude plugin validate <staging-dir>` and
   `claude plugin validate <staging-dir> --profile directory`;
4. writes `<package-name>.submission.json` with all portal fields, the package
   SHA-256 and byte count.

Expected artifacts:

| Plugin | Package | Submission form |
|---|---|---|
| MCP | `ragraf-community-0.25.0.zip` | `ragraf-community-0.25.0.submission.json` |
| CLI | `ragraf-cli-community-0.25.0.zip` | `ragraf-cli-community-0.25.0.submission.json` |

(`0.25.0` is replaced by the current code version.)

Useful variants:

```powershell
python tools/package_plugin.py --plugin mcp        # MCP plugin only
python tools/package_plugin.py --plugin cli        # CLI plugin only
python tools/package_plugin.py --all --json        # machine-readable report
python tools/package_plugin.py --all --no-validate # build without calling claude
```

Add `--out .ragraf/plugin-dist` if you want the artifacts kept next to the
machine-local index (`.ragraf/` is excluded from the corpus and from release
checks).

Measured on 2026-12-16 (Claude Code 2.1.316):

- MCP package: 14 files, 47 676 bytes; validator: plain and directory profile
  both `Validation passed`.
- CLI package: 14 files, 50 246 bytes; validator: plain and directory profile
  both `Validation passed`.
- Hashes are in the generated `*.submission.json` files; the archive hash is
  computed from the zip after it is written.

If a validator check fails, read its output and fix the plugin folder before
continuing. The portal runs the same directory-profile checks during review.

---

## 3. Publish to the public GitHub marketplace

The public repository `paulmann/RAGRAF` reads plugins from the default branch
`main`:

- `.claude-plugin/marketplace.json`
- `plugin/` (MCP)
- `plugin-cli/` (CLI)

Both plugin folders are already listed in `tools/release/manifest.toml`, so a
release build includes them. Version `0.25.0` was released before `plugin-cli`
was added; choose one of the routes below.

### Route A — proper release pipeline (recommended)

Cut a new version (for example `0.25.1`) and let the pipeline build, verify,
commit, tag, push and publish the release:

1. Bump the version in `src/ragraf/__init__.py`.
2. Update `community/CHANGELOG.md` and `community/CITATION.cff` for the new
   version; run any project checks required by the release checklist.
3. Sync plugin manifests and references:

   ```powershell
   python tools/install_claude_code.py --sync-plugin
   ```

4. Publish the release from the live tree into the publication clone:

   ```powershell
   python tools/release/publish_release.py --release --out <temp-dir> --clone <publication-clone> --version 0.25.1 --notes-file <notes.md>
   ```

   The publication clone is the local git clone of `paulmann/RAGRAF` (on this
   machine it is the `RAGRAF` folder under the `RAGRAF.git` work root). The
   pipeline builds the release tree by manifest, runs verification and the
   release gate, commits as the owner, tags, pushes `main` and uploads the
   GitHub release.

After the push, verify from a clean shell:

```powershell
claude plugin marketplace update ragraf
claude plugin marketplace list
claude plugin install ragraf@ragraf
claude plugin install ragraf-cli@ragraf
claude plugin details ragraf
claude plugin details ragraf-cli
```

### Route B — quick post-release commit

Use this only when you want the plugins available immediately without waiting
for a new release tag:

1. Copy `plugin/`, `plugin-cli/` and `.claude-plugin/marketplace.json` from the
   live tree into the publication clone of `paulmann/RAGRAF`.
2. Commit as the owner (`Mikhail Deynekin <Mikhail@Deynekin.com>`) and push
   `main` (HTTPS). Check divergence first — no force push.
3. Users pick it up with `claude plugin marketplace update ragraf`.

The next release pipeline rebuilds the public tree from the live tree and
absorbs the commit; until then `main` is ahead of the release table.

### Installing from the public marketplace (what users run)

```text
/plugin marketplace add paulmann/RAGRAF
/plugin install ragraf@ragraf
```

or, for the CLI-only plugin:

```text
/plugin marketplace add paulmann/RAGRAF
/plugin install ragraf-cli@ragraf
```

Do not enable both plugins at the same time: each registers the same four hooks
(`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `Stop`) and they would run
twice. Keep one channel enabled; the MCP plugin adds the `ragraf_*` tools, the
CLI plugin calls RAGRAF through `scripts/ragraf.py` and adds no MCP server.

---

## 4. Submit to the Anthropic plugin directory

One application is one plugin folder. Submit both plugins as two separate
applications:

- application 1: path `plugin/`, slug `ragraf`
- application 2: path `plugin-cli/`, slug `ragraf-cli`

### Portal flow

1. Open <https://claude.ai/directory/manage> and sign in with the account whose
   GitHub identity has push access to `paulmann/RAGRAF`.
2. Connect GitHub; the repository may be private during review but must be
   **public** before publishing.
3. Fill the form from the matching `*.submission.json` file and upload the
   matching `.zip` package.
4. Click **Validate**, then **Submit for review**.
5. After review passes, click **Publish** (or let automatic publishing run if
   configured).

Portal quota: up to 10 applications per organization per day. The plugin `name`
is an immutable slug after publication (`ragraf` and `ragraf-cli` must not be
renamed; change `displayName` if the label needs to change).

### Portal field values — copy from the submission JSON

| Field | MCP plugin (`plugin/`) | CLI plugin (`plugin-cli/`) |
|---|---|---|
| Repository | `paulmann/RAGRAF` | `paulmann/RAGRAF` |
| Branch | `main` | `main` |
| Plugin path | `plugin` | `plugin-cli` |
| Name (slug) | `ragraf` | `ragraf-cli` |
| Display name | `RAGRAF Community` | `RAGRAF CLI` |
| Version | from `plugin.json` (currently `0.25.0`) | from `plugin.json` (currently `0.25.0`) |
| Category | `development` | `development` |
| Homepage | `https://ragraf.ru` | `https://ragraf.ru` |
| License | `BUSL-1.1` | `BUSL-1.1` |
| Author | Mikhail Deynekin, `Mikhail@Deynekin.com`, `https://Deynekin.com` | same |
| Package file | `ragraf-community-<version>.zip` | `ragraf-cli-community-<version>.zip` |
| SHA-256 | `package_sha256` in the form | `package_sha256` in the form |
| Edition | `community` | `community` |
| Channel | `mcp` | `cli` |

Descriptions and keywords are in the manifest and repeated in the submission
JSON; paste them verbatim.

### Reviewer notes — MCP plugin (`ragraf`)

> RAGRAF Community is a local, offline code index for Claude Code. The plugin
> registers a local stdio MCP server (`ragraf`) plus four hooks, a skill
> (`ragraf-core`) and two commands (`/ragraf-status`, `/ragraf-task`). It has
> no listening port and no outbound traffic during search; embeddings are
> computed locally. The server requires RAGRAF to be installed (`pip install
> ragraf`) or a checkout found through `RAGRAF_HOME` / known locations; the
> launcher `plugin/scripts/ragraf_launcher.py` resolves the interpreter and
> reports what it found. Validation with `claude plugin validate plugin` and
> `claude plugin validate plugin --profile directory` passes. Minimal test:
> install the plugin, open a project with an index, run `/ragraf-status`, then
> call `ragraf_ensure` and `ragraf_search`; facts come back with `path:line`
> references. The plugin does not read secrets or send telemetry; licence files
> are inside the package (`LICENSE`, `NOTICE`, `EULA.md`).

### Reviewer notes — CLI plugin (`ragraf-cli`)

> RAGRAF CLI uses the same local RAGRAF index through the CLI and ships **no
> MCP server** (zero MCP tool schemas in the session; `claude plugin details
> ragraf-cli` shows `MCP servers (0)`). It contains a skill (`ragraf-cli`),
> four hooks, three commands (`/ragraf-status`, `/ragraf-task`, `/ragraf-search`)
> and the wrapper `scripts/ragraf.py`, which locates the RAGRAF installation,
> picks its `.venv` interpreter, forwards arguments to `tools/ragraf.py` and
> tags calls as `claude-code`. Hooks call the same gate implementation
> (`tools/harness_gate.py`) with CLI wording. The wrapper requires RAGRAF to be
> installed or checked out (`RAGRAF_HOME` or known locations). Validation with
> `claude plugin validate plugin-cli` and `claude plugin validate plugin-cli
> --profile directory` passes. Minimal test: install the plugin, open an
> indexed project, run `/ragraf-status` and `/ragraf-search <term>`; the model
> runs `python "${CLAUDE_PLUGIN_ROOT}/scripts/ragraf.py" ...` through the shell.
> No telemetry, no outbound traffic during search; licence files are inside the
> package (`LICENSE`, `NOTICE`, `EULA.md`).

### Updates after publication

1. Bump `src/ragraf/__init__.py`.
2. Update `community/CHANGELOG.md` and `community/CITATION.cff`.
3. Run `python tools/install_claude_code.py --sync-plugin` (updates both plugin
   manifests and the marketplace entries).
4. Run `python tools/package_plugin.py --all` and confirm both validations pass.
5. Push the updated tree to the tracked branch (`main`) through the release
   pipeline. The directory picks up the commit for the published plugin; keep
   both plugin versions equal to the code version.

---

## 5. Local installation commands (already verified on the build machine)

The current live tree has both plugins validated and the CLI plugin installed
locally:

```powershell
claude plugin marketplace add .
claude plugin install ragraf@ragraf
claude plugin install ragraf-cli@ragraf
claude plugin list
claude plugin details ragraf
claude plugin details ragraf-cli
```

Measured on 2026-12-16 with Claude Code 2.1.316:

- `claude plugin validate plugin` — `Validation passed`.
- `claude plugin validate plugin-cli` — `Validation passed`.
- `claude plugin validate plugin-cli --profile directory` — `Validation passed`.
- `claude plugin details ragraf` — 3 skills, 4 hooks, 1 MCP server.
- `claude plugin details ragraf-cli` — 4 components (skill + 3 commands),
  4 hooks, **0 MCP servers**, always-on ~141 tokens.
- `claude mcp list` with the CLI plugin only — `No MCP servers configured`.

---

## 6. Checklist before clicking Publish

- [ ] `python tools/install_claude_code.py --sync-plugin` reports no drift.
- [ ] `python tools/package_plugin.py --all` exits 0 and both packages pass
      plain and `--profile directory` validation.
- [ ] `paulmann/RAGRAF` is public and contains `plugin/`, `plugin-cli/` and
      `.claude-plugin/marketplace.json` on `main`.
- [ ] Portal application 1 uses `plugin/` and `ragraf-community-*.zip`.
- [ ] Portal application 2 uses `plugin-cli/` and `ragraf-cli-community-*.zip`.
- [ ] Each uploaded zip matches the `package_sha256` in its submission JSON.
- [ ] License files (`LICENSE`, `NOTICE`, `EULA.md`) are present in both zips.
- [ ] Reviewer notes and test steps are pasted for both applications.
- [ ] The owner has connected the GitHub account with push rights and confirmed
      the submission on <https://claude.ai/directory/manage>.

## 7. Files involved

| Purpose | Path |
|---|---|
| Packaging and submission forms | `tools/package_plugin.py` |
| Manifest/marketplace sync | `tools/install_claude_code.py --sync-plugin` |
| MCP plugin folder | `plugin/` |
| CLI plugin folder | `plugin-cli/` |
| Marketplace manifest | `.claude-plugin/marketplace.json` |
| Release pipeline | `tools/release/publish_release.py` |
| Release manifest (includes both plugins) | `tools/release/manifest.toml` |
| Plugin tests | `tests/test_claude_code_integration.py`, `tests/test_claude_cli_plugin.py` |
