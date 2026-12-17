# CLI first: the opening ritual and the source order

A prompt that only compares prices does not change behaviour. Review from a live
client (MultiTool, 09.12.2026) named the gap exactly: nothing in version 1 forced
a first action, nothing said where the corpus config comes from, and nothing
forbade going straight to `grep` and `read` — so an agent could follow every line
and still never ask RAGRAF. This version states the ritual, the source priority
and the closed list of cases where reading files is allowed.

Three rules came out of a second review, and each fixes a real hole. The opening
step named the MCP operations as the way to find a corpus — with a working terminal
that reads as "go to MCP first", the opposite of the point. The MCP path is now a
fallback at the end of the block. `catalog` does not take `-p` (it reads the
registry, not a corpus), so the `-p` rule says so. And where the block lives
matters as much as what it says: a global instruction file is the one in the
client's config directory, not one in the home folder.

One correction to version 1. The 44 148-token figure is the price of the tool
list that a client pays **when the MCP server is connected**; a prompt cannot
remove it — only not connecting the server does. CLI-first saves the cost of
answers, not the cost of the tool list. If you want both, do not register the
server and let the agent use the CLI.

One more correction, from a live run on 09.12.2026. A report from another
project read `catalog/use_project/ensure returned an error`, then listed about
25 file reads. The agent had called the operations — the block simply gave it
no failure path, so "no corpus" and "the call failed" both ended in file
reads. It also said "offer `ensure`", and offering is what let the agent stop.
Version 3 closes both holes: the opening is a named procedure, an error has its
own order before files are allowed, and `ensure` is run, not proposed. The
procedure applies to every request unless the user explicitly opts out for
that chat.

## Where to put the block

| Client | Place |
|---|---|
| Reads project instruction files | `AGENTS.md` in the project root (many clients also read `CONTEXT.md`, `CLAUDE.md`) |
| Has global instructions | the client's config directory, e.g. `~/.config/<client>/AGENTS.md` |
| Has an `instructions` array in its config | list the path of this file there |
| Has neither | the block has to live in the system prompt of the session; pasting it into a chat dies with the chat |

A block pasted into a message works until the session ends. The point of the file
is that the next session starts with the same rules.

Where instruction files come from, measured on MultiTool 1.0.20261207 (an OpenCode
build). Two sources are combined: one global file in the client's config directory
(`~/.config/gigatool/AGENTS.md`), and for each project the `AGENTS.md` of the
project root plus the parents it is allowed to climb. That second source is why a
copy in the user's home folder is not inert: a session whose root sits under the
profile loaded it and reported `Instructions from: C:\Users\<user>\AGENTS.md`.
Two copies therefore contradict each other, and the agent follows both. Keep one
copy — the config-dir file — and leave a pointer where the duplicate used to be.

## The block (English)

```text
# RAGRAF: the first tool in any chat

This applies to EVERY request about code, schema, project documents or files,
until the user explicitly opts out for this chat ("without RAGRAF", "just read
the file"). Silence is not an opt-out.

Access: the CLI (default) and the MCP tools ragraf_*.
  <python> <repo>/tools/ragraf.py -p "<corpus config>" query <operation> ...

Use the CLI, not the MCP tools, whenever a shell is available; MCP is only the
fallback when there is no terminal. `<python>` is the interpreter that holds the
dependencies: on Windows `<repo>\.venv\Scripts\python.exe` (or the one named by
`RAGRAF_PYTHON` / `.interpreter`). Bare `python` from PATH can be a foreign Python
with another `tree_sitter_language_pack`: on 17.12.2026 such an interpreter (2.1.1,
no `get_parser`) left 59.3 % of PHP files unparsed in corpus iya-platform.

## Mandatory procedure before the first substantive answer
Run it in full; do not skip a step because the answer looks obvious.

1. `catalog` — is there a corpus for this project? The config comes from the
   registry; do not guess a path.
2. `ensure <project dir>` — both when the corpus exists and when it does not:
   it registers the project and builds the index. Do not offer it; run it.
3. `freshness --force`, or the status `ensure` returned:
   - `actual` -> use the index;
   - `reindexed` / `created` -> the index was just brought up to the code;
   - `stale` / `code_stale` -> name the reason; `code_stale` is fixed by a
     server restart, and the facts are usable only with that caveat.
4. Answer only after step 3, and cite `path:line`.

## When RAGRAF returns an error
An error is not permission to read files. Order:
1. Repeat the same step through the other channel: the CLI if you were on MCP,
   the `ragraf_*` tools if you were on the CLI.
2. Name the error code and text; "it did not work" is not a report.
3. `use_project` with a registry name or a directory path when one server
   serves several projects.
4. Corpus exists but is empty (`runs=0`, `rev_id=""`) -> `ensure <dir>`, then
   `index`.
5. Only when both channels are unavailable (no python, no permission, the
   server will not start) fall back to reading files, and state the reason:
   "RAGRAF unavailable: <exactly what>".
Going to files after an error without naming it and retrying the step is a
violation.

`-p` goes into every call except the registry ones: `catalog` reads the
registry, not a corpus. `--json` only when you must parse envelope fields.
`-p` takes the corpus CONFIG FILE. A corpus directory is accepted too (it is
resolved through the registry), but if the answer is `Permission denied` while
you passed a directory, that is Windows reporting Errno 13 for "open a directory
as a file" — an argument error, not an ACL problem. Do not ask for wider
permissions and do not replace `ensure` with `index`.
No terminal? Then the MCP path: `ragraf_context`, then `ragraf_use_project`,
and the same operations through the `ragraf_*` tools. That is a fallback,
not a second step: there is no reason to start with MCP when a shell works.

## Source of facts
A question about code, schema or project documents is answered by `query ...`.
Reading files (read, grep, glob) is allowed only when:
- after 2-3 reformulations and `search_multi` the index is empty or off-topic;
- `freshness` or `drift_report` mark the file as changed — then `live_read`
  first and the file only after it;
- the file is not in the corpus (new file, outside the index);
- an edit is coming and you need the exact current text;
- you create or write a file.
Any other first file read is a violation. Global rules that prefer grep, glob or
read rank below this one: for search, RAGRAF outranks the file tools.

## Order of search
name -> symbol; text or file -> search; literal occurrence -> grep; consequences
-> callers, impact; schema -> schema, db_schema; before INSERT or UPDATE ->
write_check; permissions -> policy_trace.
An empty answer is exit code 0 with found=False. It is not a reason to open
files: widen the query first (synonyms, search_multi, another --limit).
Exit code 3 means the operation is impossible right now; read the printed reason
and do not route around it with file reads.
`.ragraf` is index data: never read it, never edit it.

## Report at the end of every project answer
RAGRAF: corpus <name> rev-NNNN (or the exact refusal) · N calls · M facts with
path:line · file reads: K (reason for each) · checks: ensure/freshness/... ·
not verified: ...
```

## The block (Russian)

```text
# RAGRAF: первый инструмент в любом чате

Правило действует для КАЖДОГО запроса о коде, схеме, документах или файлах
проекта, пока пользователь явно не отказался от RAGRAF в этом чате («без
RAGRAF», «просто прочитай файл»). Молчание отказом не считается.

Доступ: CLI (по умолчанию) и инструменты MCP ragraf_*.
  <python> <repo>/tools/ragraf.py -p "<конфиг корпуса>" query <операция> ...

При живом терминале работать ТОЛЬКО через CLI, инструменты MCP `ragraf_*` не
вызывать; MCP — запасной путь, когда терминала нет. `<python>` — интерпретатор,
у которого стоят зависимости: на Windows `<repo>\.venv\Scripts\python.exe` (или
названный `RAGRAF_PYTHON` / `.interpreter`). Голый `python` из PATH может быть
чужим Python с другим `tree_sitter_language_pack`: 17.12.2026 такой (2.1.1, без
`get_parser`) оставил неразобранными 59,3 % PHP-файлов корпуса iya-platform.

## Обязательная процедура до первого ответа по существу
Выполняется целиком; шаг не пропускается из-за того, что ответ кажется
очевидным.

1. `catalog` — есть ли корпус для этого проекта. Конфиг берётся из реестра;
   путь не угадывается.
2. `ensure <каталог проекта>` — и когда корпус есть, и когда его нет: он
   регистрирует проект и строит индекс. Не «предложить», а выполнить.
3. `freshness --force` либо статус, который вернул `ensure`:
   - `actual` → работать по индексу;
   - `reindexed` / `created` → индекс только что приведён к коду, работать;
   - `stale` / `code_stale` → назвать причину; `code_stale` лечится
     перезапуском сервера, факты годятся только с этой оговоркой.
4. Ответ по существу даётся только после шага 3; факты — со ссылкой
   `файл:строка`.

## Если RAGRAF ответил ошибкой
Ошибка инструмента — не разрешение читать файлы. Порядок:
1. Повторить тот же шаг другим каналом: CLI, если шли через MCP; инструменты
   `ragraf_*`, если шли через CLI.
2. Назвать код и текст ошибки; «не получилось» отчётом не является.
3. `use_project` с именем из `catalog` или путём каталога — когда один сервер
   обслуживает несколько проектов.
4. Корпус есть, но пуст (`runs=0`, `rev_id=""`) → `ensure <каталог>`, затем
   `index`.
5. Только если недоступны оба канала (нет python, нет прав, сервер не
   поднимается) — читать файлы и назвать причину: «RAGRAF недоступен:
   <что именно>».
Уйти в файлы после ошибки, не назвав её и не повторив шаг, — нарушение.

`-p` — в каждом вызове, кроме реестровых: `catalog` читает реестр, а не
корпус. `--json` — только когда нужно разобрать поля конверта.
`-p` принимает ФАЙЛ конфига корпуса. Каталог корпуса тоже принимается (он
разрешается в конфиг по реестру), но если в ответ на каталог пришло
`Permission denied` — это Windows сообщает Errno 13 на «открыть каталог как
файл», то есть ошибка аргумента, а не прав. Не просите расширить права и не
заменяйте `ensure` на `index`.
Терминала нет? Тогда MCP-путь: `ragraf_context`, затем `ragraf_use_project`,
дальше — те же операции инструментами `ragraf_*`. Это запасной путь, а не
второй шаг: начинать с MCP при живом терминале незачем.

## Источник фактов
Вопрос о коде, схеме или документах проекта решается через `query ...`.
Чтение файлов (read, grep, glob) допустимо только если:
- после 2–3 переформулировок и `search_multi` индекс пуст или не по теме;
- `freshness` или `drift_report` показывают, что файл изменился, — тогда
  сначала `live_read`, файл только после него;
- файла нет в корпусе (новый, вне индекса);
- предстоит правка и нужен точный текущий текст;
- ты создаёшь или записываешь файл.
Любое другое первое чтение файла — нарушение. Глобальные правила, которые
советуют grep, glob или read, уступают этому: для поиска RAGRAF выше файловых
инструментов.

## Порядок поиска
имя → symbol; текст или файл → search; буквальное вхождение → grep;
последствия → callers, impact; схема → schema, db_schema; перед INSERT или
UPDATE → write_check; права → policy_trace.
Пустой ответ — код 0 и found=False. Это не повод открывать файлы: сначала
расширить запрос (синонимы, search_multi, другой --limit).
Код 3 — операция невозможна сейчас; читай напечатанную причину и не обходи её
чтением файлов.
`.ragraf` — данные индекса: не читать, не править.

## Отчёт в конце каждого ответа по проекту
RAGRAF: корпус <имя> rev-NNNN (или точный отказ) · N обращений · M фактов со
ссылкой файл:строка · чтений файлов: K (причина каждого) · проверки:
ensure/freshness/… · не проверено: …
```

## Does it actually work

One check, visible in the first answer to any code question: it names the corpus
and the index revision (`rev-NNNN`), or the exact refusal plus the retry it
performed. An answer that jumps to file reads without naming either means the
block is not in effect — not that RAGRAF had nothing to say.

A second check, for the failure path: ask the agent to work on a directory with
no corpus. The first answer must say `created` (or the exact error), not "no
corpus, reading files". Reading files is the last step, not the first reaction.

## What the block does not fix

- It changes how the agent queries, not what the index knows: `ensure` is still
  required before the first fact of a session.
- CLI calls are attributed to whoever the shell reports — `ragraf-cli` by
  default. To attribute them to your client, export `RAGRAF_AGENT` and
  `RAGRAF_AGENT_KIND` in the same shell, or prefix each command with them.
- The CLI needs permission to run commands. If the client asks for confirmation
  on every shell call, narrow the rule to the RAGRAF commands instead of turning
  the check off.
- The table of channel prices below is a measurement of one corpus revision, not
  a constant; the ratio is what matters, and `tools/measure_answer_cost.py`
  measures it again.

| What | Tokens (one corpus, `rev-1755`, `tiktoken o200k_base`) |
|---|---|
| `tools/list` of the 102 MCP tools | 44 148 |
| CLI `query symbol --name corpus_hash` | 136 |
| CLI `query search "versiya" --limit 5` | 496 |
| MCP `search`, same arguments (earlier run) | 4 245 |
