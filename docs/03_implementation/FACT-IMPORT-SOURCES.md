# Импорт внешних источников в факты-кандидаты

> Карточка `fact-import-sources` (14j, 5/10, 2026-12-11, автор AutoClaw 2).
> Код: `src/ragraf/facts.py`, `src/ragraf/facade.py`, `src/ragraf/cli.py`,
> `src/ragraf/mcp_server.py`, `src/ragraf/edition_baseline.json`; проверка:
> `tests/test_fact_import_sources.py` (21 свойство). Возможность `memory-facts`
> (pro), 16→19 операций.

## Реестр и адаптеры

Таблицы `fact_import_source` (`source_id, scope_id, kind, locator,
imported_at, message_count, consent_ref, status, imported_count,
duplicate_count, skipped_count, last_error`) и `fact_import_message`
(`scope_id, sha256, source_id, message_id, fact_id, status, imported_at`).

Виды `SOURCE_ADAPTER_KINDS = file | mbox | imap | chat-export`:

- `file` — каждая непустая строка файла = сообщение (`message_id = L<n>`);
- `mbox` — письма `mailbox.mbox`: `Message-ID`, `From`, `Date`, текст
  `text/plain`;
- `chat-export` — JSON-массив/объект с `messages` или JSONL;
- `imap` — только регистрация и описание границы: импорт отказывает
  `source_unavailable` (сети адаптер не читает).

`source_add(kind, locator, consent_ref="", scope_id="", cross_scope="")`
идемпотентен по `scope_id+kind+locator`. `source_import(source_id, limit=0)`
создаёт кандидатов, `source_status(source_id="")` отдаёт состояние источника
(или список источников области).

## Правила кандидата

- Без LLM «утверждение» — первая непустая строка сообщения (не цитата `>`),
  сжатая до 500 знаков (`_extract_claim`). Полный текст сообщения в факт не
  переносится; сырьё остаётся в источнике по `source_ref`.
- Кандидат: `namespace="import"`, `subject="source:<id>"`,
  `predicate="message:<id>"`, `value=<утверждение>`, `confidence=0.7`,
  `source_kind="stated"`, `source_ref="<source_id>#<message_id>"`,
  `stated_at` из сообщения, `author` из `From`, `review_state="pending"`.
- Дедупликация: `sha256(kind + message_id + нормализованный текст)`
  (`fact_import_message`), повторный импорт увеличивает `duplicates`.
- Секреты отсекаются `_scan_secrets` до записи; сообщение учитывается в
  `skipped` и не попадает в факт. Пустое утверждение — тоже `skipped`.
- Область: источник и кандидаты принадлежат `scope_id`; чужой источник без
  `cross_scope` — `scope_violation`, cross-scope пишется в аудит.

## Проверки

`tests/test_fact_import_sources.py` — 21/21: `source_add` и идемпотентность;
`imap` → `source_unavailable`; file: 3 кандидата, pending, `source_kind=stated`,
`source_ref=id#message`, секрет не попал, значение ≤500; `source_status`
счётчики; повторный импорт дедуплицирует; граница области; mbox
(`Message-ID`, автор, утверждение); chat-export; объявления CLI/MCP/baseline.
Смежные: `test_fact_scope` 27/27, `test_fact_quarantine` 12/12,
`test_facts` 37/37.

## Риски и границы

- Извлечение утверждения — детерминированная первая строка; сложные письма
  требуют будущего экстрактора/LLM (вне этой карточки).
- `imap` не реализован по сети; адаптер назван границей.
- `consent_ref` хранится как ссылка на основание; проверка согласия — вне
  карточки.
