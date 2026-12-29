# Аудит отказа: запрещённое имя в model-visible тексте (denied-name-audit)

> Карточка `denied-name-reached-prompt-audit` (14j, важность 7/10, Reddit /
> Temporary_Papaya1058; комментарий `ragraf-dsh` от 26.12.2026 — arXiv
> 2612.37218, 2608.24977, 2607.00422, 2607.14811). Сделано 28.12.2026:
> `src/ragraf/deniedaudit.py`, поля журнала в `src/ragraf/telemetry.py` и
> `src/ragraf/facade.py`, тест `tests/test_denied_name_audit.py` (24 проверки).

## Что просила карточка

Для каждого отказа по области видимости логировать два поля: (1)
унифицированный результат отказа, не раскрывающий существование объекта; (2)
попало ли имя запрещённого объекта в model-visible текст — схему, few-shot
примеры, сам вопрос. Два поля вместе показывают, где утечка: в пайплайне или
в самом вопросе пользователя (он может сам набрать имя запрещённой таблицы).

## Что есть в коде сейчас и граница

В модели фактов RAGRAF поля `scope` ещё нет (`telemetry.memory_summary()`
честно перечисляет `not_recorded: ["review_state", "scope"]`; идеи
`fact-scope-isolation` и `fact-quarantine` — planned). Поэтому новая система
прав не выдумывалась: поле добавлено к **существующему слою отказа** — конверту
`refused` и записи отказа в журнале вызовов `usage_call` (рядом с уже
существующим `mem_refused_code` из `memory_fields`).

Охваченные отказы: `refused.code` (факты), `refused.scope` → `scope_denied`
(точка, куда ляжет будущая область), издание
(`requires_edition`/`edition`) → `edition_denied`, отсутствие закрытого
модуля (`feature`/`module`) → `feature_unavailable`, текст
`FactError: <code>:` → код факта, прочий `refused` → `fact_refused`.

## Что добавлено

- **`src/ragraf/deniedaudit.py`** — чистые функции без прав и без чтения
  секретов:
  - `unified_refusal_code(data, error)` — единый машинный код отказа:
    приоритет `refused.code`, затем `scope_denied` / `edition_denied` /
    `feature_unavailable`, затем `FactError` из текста, затем `fact_refused`;
    пустая строка — «не отказ»;
  - `forbidden_names(refused, error, extra_names)` — имена запрещённых
    объектов только из `refused.scope/feature/operation` и
    `FeatureUnavailable:/EditionRefusal:`; свободный текст причины и значения
    не берутся;
  - `name_in_model_text(denied_names, surfaces)` — регистронезависимый поиск
    по карте мест (`question`, `prompt`, `schema`, `examples`, `error`);
    возвращает `reached`, список мест, `matched_names` и число совпадений;
  - `analyze_refusal(...)` — два поля вместе:
    `refusal_code` и `refused_name_in_prompt` = 1/0, если имена объектов
    известны, иначе `None` («не измерялось», а не 0).
- **`telemetry.py`** — поле `CallRecord.refused_name_in_prompt: int | None`;
  догоняющая миграция `ALTER TABLE usage_call ADD COLUMN refused_name_in_prompt
  INTEGER` в `try/except` (как `served_context`, `input_source`,
  `mem_refused_code`); колонка в `INSERT`; старые строки остаются `NULL`.
- **`facade.py`** — в `Facade._record` после существующего `memory_fields`
  вызывается `deniedaudit.analyze_refusal`:
  - `question` = первичный аргумент вызова (сам вопрос/запрос, до
    хеширования в журнал);
  - `prompt` = `served_context` (след контекста, попавшего в промпт ответа);
  - `schema_text=""`, `examples_text=""` — схема и few-shot примеры на этом
    слое не собираются (названная граница; когда появится слой промпта со
    схемой, передаётся в те же поля);
  - если `memory_fields` не дал код, а `analyze_refusal` дал — код пишется в
    `mem_refused_code` (теперь отказ по изданию/возможности тоже имеет
    машинный код);
  - сами имена и свободный текст в журнал не пишутся — только код и 0/1/NULL.

## Поведение (примеры из теста)

| Ситуация | `mem_refused_code` | `refused_name_in_prompt` | `surfaces` |
|---|---|---|---|
| отказ `scope=secret_table`, имя в вопросе «что в secret_table?» | `scope_denied` | 1 | `["question"]` |
| отказ `scope=secret_table`, имя в промпте | `scope_denied` | 1 | `["prompt"]` |
| отказ есть, имени в тексте нет | `scope_denied` | 0 | `[]` |
| не отказ | `None` | `None` | — |
| отказ без имени объекта | `edition_denied` | `None` | — |

Два поля вместе различают «имя набрал пользователь» (`question`) и «имя
пришло из пайплайна/промпта» (`prompt`) — ровно то, что просит карточка.
Миграция проверена на старой таблице `usage_call` без колонки: старая строка
получает `NULL`, новая — записанное значение.

## Риски и что не проверено

- Слой не покрывает схему инструментов MCP и few-shot примеры: в текущем
  коде нет единого объекта «model-visible схема» рядом с `Facade._record`;
  когда появится — передать в `analyze_refusal(schema_text=..., examples_text=...)`.
- `scope` фактов ещё не реализован; поле `refused.scope` уже читается, так что
  при добавлении области видимости (`fact-scope-isolation`) запись отказа
  заработает без второй миграции.
- Слой не меняет тексты ответов и не добавляет новых прав; это только аудит.
- Значения и имена в журнал не попадают: проверяются тестом по сырым строкам
  (в `usage_call` только код и число).

## Файлы

- `src/ragraf/deniedaudit.py` — чистые функции аудита;
- `src/ragraf/telemetry.py` — поле, миграция, запись;
- `src/ragraf/facade.py` — расчёт двух полей в `_record`;
- `tests/test_denied_name_audit.py` — 24 проверки (коды, имена, места,
  миграция старой базы);
- CHANGELOG en+ru, заготовка вики 75.
