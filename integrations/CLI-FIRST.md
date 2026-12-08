# CLI first: the opening ritual and the source order

A prompt that only compares prices does not change behaviour. Review from a live
client (MultiTool, 09.12.2026) named the gap exactly: nothing in version 1 forced
a first action, nothing said where the corpus config comes from, and nothing
forbade going straight to `grep` and `read` — so an agent could follow every line
and still never ask RAGRAF. This version states the ritual, the source priority
and the closed list of cases where reading files is allowed.

One correction to version 1. The 44 148-token figure is the price of the tool
list that a client pays **when the MCP server is connected**; a prompt cannot
remove it — only not connecting the server does. CLI-first saves the cost of
answers, not the cost of the tool list. If you want both, do not register the
server and let the agent use the CLI.

## Where to put the block

| Client | Place |
|---|---|
| Reads project instruction files | `AGENTS.md` in the project root (many clients also read `CONTEXT.md`, `CLAUDE.md`) |
| Has global instructions | the client's config directory, e.g. `~/.config/<client>/AGENTS.md` |
| Has an `instructions` array in its config | list the path of this file there |
| Has neither | the block has to live in the system prompt of the session; pasting it into a chat dies with the chat |

A block pasted into a message works until the session ends. The point of the file
is that the next session starts with the same rules.

## The block (English)

```text
# RAGRAF: the first tool in any chat

Access: the CLI (default) and the MCP tools ragraf_*.
  <python> <repo>/tools/ragraf.py -p "<corpus config>" query <operation> ...

## Before your first substantive answer
1. Corpus unknown -> `catalog` lists developments with their config paths.
   Over MCP only: `ragraf_context`, then `ragraf_use_project`.
2. `ensure <project dir>` — bring the index up to the code.
3. `freshness --force` — if the code moved, say so, do not stay silent.
No corpus and no index for this project -> say "no corpus, facts come from
reading files" and offer `ensure <dir>`. Slipping into file reads is a violation.
`-p` goes into every call. `--json` only when you must parse envelope fields.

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
RAGRAF: N calls · M facts with path:line · file reads: K (reason for each) ·
checks: ensure/freshness/... · not verified: ...
```

## The block (Russian)

```text
# RAGRAF: первый инструмент в любом чате

Доступ: CLI (по умолчанию) и инструменты MCP ragraf_*.
  <python> <repo>/tools/ragraf.py -p "<конфиг корпуса>" query <операция> ...

## До первого ответа по существу
1. Корпус неизвестен → `catalog` печатает разработки и пути их конфигов.
   Только через MCP: `ragraf_context`, затем `ragraf_use_project`.
2. `ensure <каталог проекта>` — привести индекс к коду.
3. `freshness --force` — код ушёл вперёд? сказать прямо, а не молчать.
Корпуса и индекса для проекта нет → сказать «корпуса нет, факты из чтения
файлов» и предложить `ensure <каталог>`. Молча уйти в файлы — нарушение.
`-p` — в каждом вызове. `--json` — только когда нужно разобрать поля конверта.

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
RAGRAF: N обращений · M фактов со ссылкой файл:строка · чтений файлов: K
(причина каждого) · проверки: ensure/freshness/… · не проверено: …
```

## Does it actually work

One check, visible in the first answer to any code question: it names the corpus
and the index revision (`rev-NNNN`), or it says plainly that there is no corpus.
An answer that jumps to file reads without naming either means the block is not
in effect — not that RAGRAF had nothing to say.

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
