# LOCAL EXECUTION RULES: PowerShell 7.6 (pwsh)

**Scope:** All local code (scripts, commands, builds, tests) in this project.

## 0. GOLDEN RULES

### 0.1 Sandbox First (Irreversible Ops)
**ANY destructive operation** (`rm`, `del`, `Remove-Item`, `>`, `DROP`, `DELETE`, mass edits, `git clean`) **MUST be tested in isolated sandbox first.**

**Order:**
1. Create sandbox with dummy data + "canaries" (files that must NOT be touched)
2. Run EXACT same command (adjusted for sandbox root)
3. Verify: expected targets hit, canaries survived, count matches
4. **STOP** if ambiguous or over-deleted
5. Prod: Backup → Dry-run → Actual → Post-verify

### 0.2 RAGRAF First (Code Tasks)
**Before ANY code task**, ensure index is fresh:
```powershell
python C:\AutoClaw\RAGRAF\tools\ragraf.py ensure <project_dir>
```
- Status `actual`/`reindexed` → trust index
- Status `error`/`not_a_project` → read files directly, state "unverified by index"
- Use RAGRAF tools (`search`, `symbol`, `impact`, `write_check`, `policy_trace`) BEFORE file reads
- Facts require `file:line` reference

---

## 1. POWERSHELL 7.6 ENVIRONMENT

**Target:** PowerShell 7.6+ (Core) ONLY. **NEVER** use `powershell.exe` (5.1).

### Execution
```powershell
pwsh -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File .\script.ps1
```

### File Headers (Mandatory)
```powershell
#Requires -Version 7.6
#Requires -PSEdition Core
[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$OutputEncoding = [Console]::InputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
```

### Allowed (7.0+ Features)
`??`, `??=`, `?.`, `?:`, `ForEach-Object -Parallel`, `ConvertFrom-Json -AsHashtable`, `Test-Json`, `Get-ChildItem -Depth`, `-Encoding utf8NoBOM`

### Forbidden (5.1 Legacy)
- `Get-WmiObject` → use `Get-CimInstance`
- `Get-EventLog` → use `Get-WinEvent`
- `New-WebServiceProxy` → use `Invoke-RestMethod`
- `Set-Content -Encoding Unicode/ansi/oem` → use `utf8NoBOM`
- `$env:APPDATA`, `$env:LOCALAPPDATA`, `$env:HOME` → use `[Environment]::GetFolderPath(...)`

### Environment Variables (AutoClaw Exec Session)
**Available:** `PATH`, `TEMP`, `USERPROFILE`, `PSModulePath`, `USERNAME`, `ProgramFiles`, `PWD`  
**Missing:** `APPDATA`, `LOCALAPPDATA`, `HOME`, `USER`, `TMP`, `LANG`, `LC_ALL`, `TERM`

**Path Resolution:**
```powershell
$roaming = [Environment]::GetFolderPath('ApplicationData')
$local = [Environment]::GetFolderPath('LocalApplicationData')
$userHome = [Environment]::GetFolderPath('UserProfile')
$tempDir = [System.IO.Path]::GetTempPath()
```

### Verification (Before Delivery)
```powershell
pwsh -NoLogo -NoProfile -NonInteractive -Command {
    if ($PSVersionTable.PSVersion -lt [version]'7.6') { throw "Requires PS 7.6+" }
    $errors = $null
    $null = [System.Management.Automation.Language.Parser]::ParseFile(
        (Resolve-Path .\script.ps1), [ref]$null, [ref]$errors)
    if ($errors.Count -gt 0) { $errors | Format-List; throw 'Syntax errors' }
}
```

### API Verification (Don't Trust Memory)
**Before using ANY cmdlet/parameter:**
```powershell
Get-Command <Name>
(Get-Command <Name>).Parameters.Keys
(Get-Command <Name>).Parameters.ContainsKey('<Param>')
$PSVersionTable.ContainsKey('<Key>')
```

**Deprecated → Current:**
| Deprecated (5.1) | Current (7.6) |
|---|---|
| `$PSVersionTable.CLRVersion` | `[System.Runtime.InteropServices.RuntimeInformation]::FrameworkDescription` |
| `Get-WmiObject` | `Get-CimInstance` |
| `Set-Content -Encoding Unicode` | `-Encoding utf8NoBOM` |
| `$home = ...` | `$userHome = [Environment]::GetFolderPath('UserProfile')` |
| `$IsWindows = $true` | Read-only, don't assign |

### Linter (Mandatory)
```powershell
$lint = '.\Test-PwshApiVintage.ps1'
if (-not (Test-Path $lint)) {
    $lint = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.pi\agent\tools\Test-PwshApiVintage.ps1'
}
pwsh -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $lint -Path . -Recurse
```
Catches: WinPS-compat calls, missing params, forbidden `-Encoding`, `$PSVersionTable.CLRVersion`, missing `#Requires`.

---

## 2. BOM/CRLF CLEANING (Mandatory)

**Rule:** All text files created/modified must be **BOM=False, CRLF=False** (LF only).

**Tool:** `C:\AutoClaw\Clean_BOM_Senior\clean-bom-senior.sh` (v3.0.0)

**Execution:**
```powershell
$bash = 'C:\Program Files\Git\bin\bash.exe'
$tool = 'C:\AutoClaw\Clean_BOM_Senior\clean-bom-senior.sh'
& $bash -c "bash '$($tool -replace '\\','/')' '<file1>' '<file2>'"
```

**Exceptions:**
- `.bat`, `.cmd`, `.reg` → MUST keep CRLF (use `--no-rn-normalize`)
- Non-ASCII `.ps1`/`.txt` → may keep BOM
- UTF-16/32, binary, NUL bytes → never touched

**Verification (Byte-level):**
```powershell
$bytes = [IO.File]::ReadAllBytes('<path>')
$hasBom = $bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF
$hasCrlf = ([IO.File]::ReadAllText('<path>')) -match "`r`n"
"BOM=$hasBom  CRLF=$hasCrlf"  # Expected: False False
```

**Exit Codes:** 0=success, 10=needs cleaning, 1=errors, 2=args error, 3=env error, 4=internal

---

## 3. LOCAL MYSQL (Test Environment)

**Service:** MySQL 9.7.2, Running, Port 3306, `utf8mb4`

**Credentials:** host `127.0.0.1`, user `root`, password — in the **RAGRAF vault only**:
record `MySQL root @127.0.0.1:3306`. Never put it into a file, a rule, a command line or a chat message.
(Measured 2026-11-03: the value that used to sit in these rules no longer authenticates; the
vault record does.)

**Usage (Environment Variable Only):**
```powershell
$env:MYSQL_PWD = (python C:\AutoClaw\RAGRAF\tools\ragraf.py secrets reveal "MySQL root @127.0.0.1:3306" --reason "local MySQL check")
& 'C:\tools\mysql\current\bin\mysql.exe' -u root -t --default-character-set=utf8mb4 -e 'SELECT VERSION();'
Remove-Item Env:\MYSQL_PWD
```

**Test Databases:**
- `z_bsdocs_test` - project test schema
- `z_bsdocs_premig` - pre-migration state
- `bsdocs` - local copy of prod (39 tables, 61k rows)

**Restrictions:**
- NO elevated rights (cannot restart service)
- NO `DROP`/`ALTER` on prod copy without explicit request
- NO secrets in output (print user/db/error code only)
- Big tables (`domofon` 38k, `stock` 6k) → aggregates only

---

## 4. RAGRAF (Code Index - Mandatory)

### First Step (Every Code Task)
```powershell
python C:\AutoClaw\RAGRAF\tools\ragraf.py ensure <project_dir>
```

### MCP Tools (Prefer Over CLI)
If available: `mcp__ragraf__ragraf_ensure`, `mcp__ragraf__ragraf_search`, `mcp__ragraf__ragraf_symbol`, etc.

**Tool Selection:**
| Task | Tool |
|---|---|
| First code access | `ensure` / `ragraf_ensure` |
| Find string/file | `search` / `search_multi` |
| Where defined | `symbol` |
| Who calls / impact | `callers`, `impact` |
| Table schema | `schema`, `db_schema` |
| Before SQL INSERT/UPDATE | `write_check` |
| Rights/permissions | `policy_trace` |
| CSS class usage | `class_usage` |
| Document PDF/DOCX | `search` (kind=file) + `live_read` |
| DB structure | `db_schema`, `db_table`, `db_relations` |

### Operation map (which operation answers which question)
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
- Calls are attributed by agent (`usage --agent AutoClaw`) and by task.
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
- Panel: `python C:\AutoClaw\RAGRAF\tools\ragraf-admin.py` → `127.0.0.1:8777` (local only): corpora, index quality, thresholds, usage.
- `ragraf_mode` (`cli`, `mcp-stdio`, `mcp-http`, `both`) names the expected channel; a failed probe is not a broken index.

```powershell
python .../ragraf.py -p <config> query freshness --force
```
- `stale: true` → cannot trust facts, wait for reindex
- `reindexed: true` → index updated, continue

### SQL Safety (Before ANY INSERT/UPDATE)
```powershell
python .../ragraf.py -p <config> query write_check <table> --columns "Col1,Col2"
```
Catches: non-existent columns BEFORE runtime error.

### Policy Trace (Before Rights Changes)
```powershell
python .../ragraf.py -p <config> query policy_trace <function>
```
**Red flag:** `default_behavior: allow` → unknown action gets permission (defect).

### New Project Onboarding
```powershell
python .../ragraf.py init C:\path\to\project
python .../ragraf.py -p <config_path> register
python .../ragraf.py -p <config_path> index
python .../ragraf.py -p <config_path> query search "known_function"
```

### Reporting
Every code task report MUST include:
- Index revision
- Checksum match status
- Number of RAGRAF calls
- Facts with `file:line` references

**No reference = guess, not fact.**

### Secrets Vault
**Before asking user for password/token/key:**
```powershell
ragraf_secret_list --query <what>
ragraf_secret_show <name>
ragraf_secret_reveal <name> --reason "<why>"
```

**Capture encountered secrets:**
- No record → `ragraf_secret_set(..., captured=true)`
- Record exists, value matches → note "up to date"
- Record exists, value differs → save as `<name>@<YYYY-MM-DD>` (never overwrite)

### Deleted Code Archive
**Before deleting files/functions:**
```powershell
python C:\AutoClaw\RAGRAF\tools\keep_cut.py --paths <what> --reason "<why>"
python C:\AutoClaw\RAGRAF\tools\ragraf.py -p C:\AutoClaw\RAGRAF\config\ragraf.yaml reindex
```
Then delete. Restore: `keep_cut.py --list` → `--restore <entry> --to <dir>`

### DSH / HARNESS wiring (measured 2026-11-03)
Wiring is the plugin `ragraf-dsh`, **not** a hand-edited profile YAML block:
```powershell
cd C:\AutoClaw\RAGRAF
.\.venv\Scripts\python.exe tools\install_dsh_plugin.py check --profile desktop   # install / remove likewise
```
- Hook config (`$DSH_HOME\ragraf\hooks.json`) and plugin layers are read **once at start-up**:
  restart the app after changing either.
- `~/.dsh/AGENTS.md` must stay under 64 KiB: the preset's `agent-instructions` budget is 65536 and
  an oversized file is dropped whole. `install_dsh_plugin.py check` reports the effective budget.
- The old `mcp-ragraf` / `hooks-shared` profile entries are obsolete — do not add them back.
  Details: `C:\AutoClaw\RAGRAF\docs\03_implementation\DSH-PLUGIN.md`.

### .gitignore (Mandatory)
**Every repository with `.ragraf/` MUST have in root `.gitignore`:**
```gitignore
.ragraf/
```

**Check:**
```powershell
git check-ignore -v .ragraf
(git ls-files -- .ragraf | Measure-Object).Count  # Expected: 0
```

If tracked: `git rm -r --cached .ragraf` (keep on disk)

---

## 5. SECRET HANDLING (vault first)

**Policy:** secrets never enter files, rules, command lines or chat. Read them from the RAGRAF
vault (`secrets show` / `secrets reveal --reason "…"`) and keep them in an environment variable for
the lifetime of one command.

### What is measured (2026-11-03)
- **Output masking works.** A credential-like value appears as `[REDACTED_SECRET]` in tool output;
  the file on disk stays byte-identical (`[IO.File]::ReadAllBytes` confirms it).
- **Write blocking did NOT reproduce.** Six forms — an account name (`password`, `db_password`)
  then `=` and a value, a `token` assignment, an `Authorization` header value, in `.md` and `.py`,
  in a hidden and in a normal directory — were written through `apply_patch` with no refusal.
  Treat the guard as **not enforced** in this build: do not rely on it and do not rephrase lines
  to satisfy it.
- **Consequence:** a secret written into a file will not be caught by anyone. The vault rule above
  is the only prevention that works.

### If a client does refuse the write
1. Read the message: it names the line and the key.
2. Comment or docs — separate the name from the value with a word, not with `=` or `:`.
3. Code — fix the source, never work around the check.
4. Report the location to the user.

## 6. GIT (HTTPS Only)

**Authentication:** Windows Credential Manager (token stored)

**Clone:**
```powershell
git clone https://github.com/<owner>/<repo>.git <path>
```

**Push:**
```powershell
$env:GIT_TERMINAL_PROMPT = '0'
git push origin <branch>
# or universal:
git push https://github.com/<owner>/<repo>.git <branch>
```

**SSH does NOT work** (tested: `Permission denied (publickey)`)

### Before Push
```powershell
git fetch $url <branch>
git rev-list --left-right --count HEAD...FETCH_HEAD
# 0 0 = up to date
# N 0 = can push
# 0 N = BEHIND, resolve first (merge or separate branch)
```

**NO `--force` without checking divergence.**

### Commit Identity (MUST Be Owner, Not Agent)
**Before commit:**
```powershell
Remove-Item Env:\GIT_AUTHOR_NAME,Env:\GIT_AUTHOR_EMAIL,`
            Env:\GIT_COMMITTER_NAME,Env:\GIT_COMMITTER_EMAIL -ErrorAction SilentlyContinue
git -c 'user.name=Mikhail Deynekin' -c 'user.email=Mikhail@Deynekin.com' commit -m '<message>'
```

**Verify:**
```powershell
git log -1 --format='%an <%ae> | %cn <%ce>'
# Expected: owner, NOT zwork
```

**Fix bad commit:**
```powershell
git commit --amend --reset-author --no-edit
git push --force-with-lease origin <branch>
```

### File Deletion (MUST Ask)
**Agent does NOT delete existing files** when publishing new structure.

**Before publish:**
```powershell
git diff --cached --diff-filter=D --name-only
```

If list not empty → ask user before deleting each file. "Structure replaces file" is NOT sufficient reason.

**Check consequences:** if file was URL endpoint (raw/releases/API), verify HTTP status before/after.

### Windows Clone Specifics
- **Executable bit:** `git config core.fileMode false` (NTFS doesn't store)
- **Line endings:** `core.autocrlf=input`, verify with `git ls-files --eol` (expected: `i/lf w/lf`)
- **Force executable:** `git update-index --chmod=+x -- <file>`

---

## 7. LINUX TEST HOST (Debian 12)

**Host:** `192.168.31.31` (alias `cbs-debian`)  
**User:** `cbs-test` (NO sudo)  
**Key:** `~/.ssh/id_debian_test` (ed25519, no passphrase)

**Connect:**
```bash
ssh -o BatchMode=yes cbs-debian 'id -un; bash --version'
```

**Transfer & Test:**
```bash
tar czf - -C /c/AutoClaw --exclude='.git' --exclude='.ragraf' Clean_BOM_Senior | \
  ssh -o BatchMode=yes cbs-debian 'rm -rf ~/cbs/Clean_BOM_Senior && mkdir -p ~/cbs && tar xzf - -C ~/cbs'

ssh -o BatchMode=yes cbs-debian 'cd ~/cbs/Clean_BOM_Senior && bash tests/sh/run-tests.sh'
```

**Environment:** Debian 12.15, bash 5.2.15, GNU coreutils 9.1, node 22.22.1, python3 3.11.2  
**Missing:** `pwsh`. `shellcheck` 0.9.0 is installed on the host (`/usr/bin/shellcheck`, measured 2026-11-03); the 0.11.0 gate runs on Windows.

**Rules:**
- NO sudo for `cbs-test`
- NO tests under `root` (admin access for setup only)
- NO touching `/var/www/*` (prod sites)

### Prod Server (Same Host)
**Root access:** `ssh -i ~/.ssh/id_debian_root root@192.168.31.31`

**Load skill:** `server-31`

**Three rules:**
1. Site config → `.includes` only (panel overwrites `.conf`)
2. Deploy → from repo (`git push` + `/usr/local/bin/ragraf-site-deploy`)
3. `root` for setup, `cbs-test` for tests

**Firewall:** ports 21/22/7777 accept a named list of networks and then `DROP` (measured 2026-11-03: 48 ACCEPT + 3 DROP). The live list is the source of truth: `iptables -L RESTRICT-FTP-SSH -n`.

### ShellCheck (Local)
**Version:** 0.11.0 (installed via winget)

**Gate (matches CI):**
```powershell
shellcheck clean-bom-senior.sh
shellcheck tests/sh/run-tests.sh scripts/check-version-consistency.sh
```

**Suppressions:** `# shellcheck disable=SC2317,SC2329,SC2015,SC2016` (dynamic function calls)

---

## 8. ENVIRONMENT REFERENCE

**Location:** `C:\AutoClaw\AMD\`

**Sections:** `01-машина`, `02-mysql`, `03-postgresql`, `04-github`, `05-autoclaw`, `06-harness`, `07-xerj`, `08-ragraf`, `09-сервер`, `10-восстановление`, `11-тесты`, `skills/server-31`

**Order:**
1. **Read relevant section BEFORE working on that domain**
2. **Run tests after agent updates:**
   ```powershell
   pwsh -NoLogo -NoProfile -NonInteractive -File C:\AutoClaw\AMD\11-тесты\Test-Environment.ps1
   ```
   (25 checks, exit code 1 = problems)
3. **Update reference with new facts** (date + verification method)
4. **Mark unverified:** "Measured" / "From docs" / "Needs clarification"

**Search in RAGRAF:**
```powershell
python C:\AutoClaw\RAGRAF\tools\ragraf.py -p C:\AutoClaw\RAGRAF\config\amd.yaml query search 'how AutoClaw hooks work'
```

### Slash commands are skills
- `/name` = a skill directory: `%USERPROFILE%\.dsh\skills\<name>\` (DSH) and `%USERPROFILE%\.pi\agent\skills\<name>\` (AutoClaw).
- `SKILL.md` is the contract; `reference/` files are read on demand, not up front.
- RAGRAF family: `ragraf-core` (operations), `ragraf-secrets` (vault), `clean-bom-crlf` (file hygiene), `server-31` (Linux host).

**Rules:**
- Don't duplicate reference in these rules (rules = workflow, reference = device)
- Don't store secrets in reference (except owner-fixed ones like MySQL)

---

## 9. REPORTING STANDARDS

### Every Task Report MUST Include:
- **Platform verification:** "Tested on Windows pwsh 7.6" or "Tested on Debian cbs-test"
- **RAGRAF usage:** revision, calls count, facts with `file:line`
- **Secret handling:** "Used from vault" / "Asked user" / "Captured as <name>"
- **BOM/CRLF:** "Cleaned via clean-bom-senior.sh" / "Exception: .bat kept CRLF"
- **Git:** commit hash, author identity verified, no deletions without approval
- **Sandbox:** "Tested in sandbox with canaries" for destructive ops

### Never Claim:
- "Works" without actual execution on target platform
- Facts without `file:line` reference (that's a guess)
- "Verified" without byte-level checks for BOM/CRLF
- "Up to date" without RAGRAF freshness check

### Secrets in Output:
- NEVER print passwords/tokens/keys
- Print: user name, database name, error code
- Use environment variables for credentials

---

## 10. ERROR HANDLING

### RAGRAF Unavailable
If `ragraf_*` tools missing → use CLI commands, state "Index unavailable, working via file reads"

### Index Stale
If `stale: true` → run `ensure`, wait for reindex, then continue

### Write Blocked (Secret Detection)
1. Read error (line + key name)
2. Rephrase comment/docs
3. Fix source code (don't bypass)
4. Report to user

### Git Push Rejected
1. Check divergence: `git rev-list --left-right --count`
2. If behind → merge or separate branch
3. NO `--force` without explicit approval

### API Uncertainty
When unsure about cmdlet/parameter:
```powershell
Get-Command <Name>
(Get-Command <Name>).Parameters.Keys
```
**Don't guess, verify.**

---

## 11. QUICK REFERENCE

### PowerShell 7.6
- **Executable:** `pwsh` (NOT `powershell.exe`)
- **Encoding:** `utf8NoBOM` (NOT `Unicode`/`ansi`)
- **Paths:** `[Environment]::GetFolderPath(...)` (NOT `$env:APPDATA`)
- **Strict mode:** `Set-StrictMode -Version Latest`

### MySQL
- **Host:** `127.0.0.1:3306`
- **User:** `root`
- **Password:** RAGRAF vault record `MySQL root @127.0.0.1:3306`, into `MYSQL_PWD` only (never into a file)

### Git
- **Protocol:** HTTPS only
- **Identity:** `Mikhail Deynekin <Mikhail@Deynekin.com>`
- **No force push** without divergence check

### Linux Test
- **Host:** `192.168.31.31`
- **User:** `cbs-test` (no sudo)
- **Key:** `~/.ssh/id_debian_test`

### BOM/CRLF
- **Tool:** `C:\AutoClaw\Clean_BOM_Senior\clean-bom-senior.sh`
- **Target:** BOM=False, CRLF=False
- **Exception:** `.bat`/`.cmd` keep CRLF

### RAGRAF
- **First:** `ensure <project_dir>`
- **SQL:** `write_check` before INSERT/UPDATE
- **Rights:** `policy_trace` before changes
- **Secrets:** search vault before asking user
