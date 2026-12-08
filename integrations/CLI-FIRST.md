# CLI first, MCP second: a ready instruction block

Two channels answer the same questions at very different prices. Hand the block
below to the agent as a standing instruction and it picks the cheaper channel
without being asked every time.

Measured on one corpus (`rev-1755`), `tiktoken o200k_base`:

| What | Tokens |
|---|---|
| `tools/list` of the 102 MCP tools | 44 148 |
| CLI `query symbol --name corpus_hash` | 136 |
| CLI `query search "versiya" --limit 5` | 496 |
| MCP `search`, same arguments (earlier run) | 4 245 |

The MCP answer is expensive twice: the tool list is paid on every request, and the
answer carries the same JSON three times (text block, a string inside `content`,
`structuredContent`). The CLI prints one compact answer and reads the sources on
disk.

## Where to put the block

| Client | Place |
|---|---|
| Reads project instruction files | `AGENTS.md` in the project root (also read by many clients: `CONTEXT.md`, `CLAUDE.md`) |
| Has global instructions | the client's config directory, e.g. `~/.config/<client>/AGENTS.md` |
| Has an `instructions` array in its config | list the path of this file there |
| Has neither | paste the block as the first message of the session |

Per-client places are named in each subdirectory of this folder and in
[`index.json`](index.json).

## The block (English)

```text
# Using RAGRAF: CLI first, MCP second

You have two ways to query RAGRAF: the ragraf_* tools (MCP) and the command line.
The 102 MCP tool descriptions cost about 44 000 tokens of context. One precise
question through the CLI costs 130-500 tokens. The CLI is the default channel.

Command:
  <python> <repo>/tools/ragraf.py -p "<corpus config>" query <operation> ...

Rules:
- Always pass -p <config>. Without it the corpus is chosen from the working
  directory, and one project fact gets reported as another project fact.
- Before any code work run: ensure <project dir>. Trust the index only if
  query freshness says it is current.
- An empty result is exit code 0 with found=False. It is not an error.
- Exit code 3 means the operation is impossible right now (for example slice
  without the code property graph). Read the printed reason; do not retry blindly.
- Use --json only when you need to parse envelope fields. For a readable answer
  leave it off.
- A fact without path:line is a guess. A number taken from a document is a guess
  until it is checked against the code.
- Do not read or edit <project>/.ragraf: it is index data, not source.
- Secrets come from the vault (secrets reveal --reason "..."). Never print them.

Task -> command:
  where it is defined    query symbol --name <name>
  find text or file      query search "<text>" --limit 5
  literal occurrence     query grep "<pattern>" --limit 20
  who calls, what breaks query callers --name <name>, query impact --name <name>
  schema, live database  query schema, query db_schema
  before INSERT/UPDATE   query write_check <table> --columns "a,b"
  permissions            query policy_trace <function>
  dead code, duplicates  dead_code, duplicates, entrypoints
  which corpus answers   query context
  list corpora           catalog

When the MCP tools win:
- a chain of 5 or more operations in one session (context, use_project, then calls);
- you need envelope fields as data: index_rev, capability, drift, provenance,
  stale_warnings;
- the shell is unavailable or its use is denied by policy.

Close the session with a report line: how many index calls, how many facts with
path:line, which checks ran and which could not run.
```

## The block (Russian)

```text
# RAGRAF: сначала CLI, MCP — вторым

Доступ к RAGRAF у тебя два: инструменты ragraf_* (MCP) и командная строка.
Описания 102 MCP-инструментов занимают около 44 000 токенов контекста. Один
точный вопрос через CLI стоит 130-500 токенов. Канал по умолчанию — CLI.

Команда:
  <python> <repo>/tools/ragraf.py -p "<конфиг корпуса>" query <операция> ...

Правила:
- `-p <конфиг>` в КАЖДОМ вызове. Без него корпус выбирается по рабочему
  каталогу, и факт одного проекта выдаётся за факт другого.
- Перед задачей по коду: `ensure <каталог проекта>`. Индексу доверять только
  после `query freshness`.
- Пустой результат — код 0 и found=False. Это не ошибка.
- Код 3 — операция невозможна сейчас (например slice без графа свойств кода).
  Читай напечатанную причину, не повторяй слепо.
- `--json` — только когда нужно разобрать поля конверта. Для чтения человеком
  не нужен.
- Факт без ссылки `файл:строка` — догадка. Число из документа — догадка, пока
  не сверено с кодом.
- Не читать и не править `<проект>/.ragraf`: это данные индекса, а не исходники.
- Секреты — из хранилища (`secrets reveal --reason "..."`). Не печатать их.

Что чем делать:
  где определено        query symbol --name <имя>
  найти текст или файл  query search "<текст>" --limit 5
  точное вхождение      query grep "<шаблон>" --limit 20
  кто вызывает, что затронет  query callers --name <имя>, query impact --name <имя>
  схема, живая база     query schema, query db_schema
  перед INSERT/UPDATE   query write_check <таблица> --columns "a,b"
  права и доступ        query policy_trace <функция>
  мёртвый код, дубли    dead_code, duplicates, entrypoints
  какой корпус отвечает query context
  перечень корпусов     catalog

Когда брать MCP:
- поток из 5 и более операций за одну сессию (context, use_project, затем вызовы);
- нужны поля конверта как данные: index_rev, capability, drift, provenance,
  stale_warnings;
- терминал недоступен или команда запрещена политикой.

В конце — строка отчёта: сколько обращений к индексу, сколько фактов со ссылкой
`файл:строка`, какие проверки запускались и какие не удалось.
```

## What the block does not fix

- It changes how the agent queries, not what the index knows: `ensure` is still
  required before the first fact of a session.
- CLI calls are attributed to whoever the shell reports — `ragraf-cli` by default.
  To attribute them to your client, export `RAGRAF_AGENT` and `RAGRAF_AGENT_KIND`
  in the same shell, or prefix each command with them.
- The CLI needs permission to run commands. If the client asks for confirmation on
  every shell call, narrow the rule to the RAGRAF commands instead of turning the
  check off.
- Numbers in the table are a measurement of one corpus revision, not a constant:
  a wide `search` over a large corpus costs more. The ratio is what matters, and
  it is measured again by `tools/measure_answer_cost.py`.
