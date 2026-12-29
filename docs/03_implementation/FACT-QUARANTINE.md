# Карантин записи фактов: pending, approve, reject

> Карточка `fact-quarantine` (14j, 6/10, 2026-12-11, автор AutoClaw 2).
> Код: `src/ragraf/facts.py`, `src/ragraf/facade.py`, `src/ragraf/cli.py`,
> `src/ragraf/mcp_server.py`, `src/ragraf/edition_baseline.json`,
> `src/ragraf/telemetry.py`; проверка: `tests/test_fact_quarantine.py`
> (12 свойств). Возможность `memory-facts` (pro), 12→14 операций.

## Правило

У факта появилось поле `review_state`: `pending | active | rejected`.
Карантин не блокирует запись: кандидат сохраняется, но не влияет на ответы
`fact_recall` до подтверждения.

- `source_kind=stated` или `document` **с непустым `source_ref`** → `active`;
- `derived`/`inferred` и прочие явные виды без источника (`system` без
  `source_ref`) → `pending`;
- **legacy-вызов без `source_kind`** (нормализуется в `legacy`) остаётся
  `active` ради совместимости существующих тестов и прежних вызовов; это
  названное исключение, а не общее правило для записей без источника;
- `stated`/`document` без `source_ref` отвергаются провенансом до записи;
- **старые строки при миграции получают `active`** — обратная совместимость:
  карантин начинает действовать для новых записей, существующие факты не
  исчезают из recall. Альтернатива «все старые в pending» сломала бы
  существующие тесты и поведение владельца;
- `fact_replace`/`fact_observe`/`fact_supersede` **не подтверждают**
  кандидата автоматически: `review_state` сохраняется (active остаётся
  active, pending остаётся pending). Подтверждение — только явный
  `fact_approve`; наблюдение N не является проверкой истинности;
- `rejected` скрыт из recall всегда (даже с `include_pending`) и не держит
  уникальный ключ: частичный уникальный индекс заменён на
  `WHERE is_deleted = 0 AND review_state != 'rejected'`, поэтому после
  отклонения можно записать новый факт на тот же ключ.

## Recall

`fact_recall` получил `include_pending: bool = False` (CLI
`--include-pending`, MCP `include_pending`). Без него возвращаются только
`active` (и не `rejected`), а в ответе появляется `pending_hidden` — по
образцу `expired_hidden`. Ключ `pending_hidden` добавляется только когда он
ненулевой, чтобы формат ответа без pending оставался прежним (совместимость
`test_fact_recall_ranking`). С `include_pending=True` кандидаты видны,
`pending_hidden=0`. `as_of`-срез также фильтрует `pending`/`rejected` по тому
же правилу.

## Операции

- `fact_approve(fact_id)` → `active`; возвращает `previous_review_state`,
  `review_state`, `history_action="approved"`, `decided_at`;
- `fact_reject(fact_id, reason)` → `rejected`; пустая причина — отказ
  `reason_required`; решение и причина пишутся в `fact_history`
  (`action="approved"|"rejected"`, `reason`, `superseded_at`);
- неизвестный id — `fact_not_found`, удалённый — `fact_gone`;
- `fact_history` показывает решения как записи истории с action; активная
  версия и её `review_state` доступны через recall/export (export отдаёт все
  колонки `fact`, включая `review_state`; `timeline`/`asof` — как принято,
  `review_state` добавлен в `asof`-записи).

Обе операции объявлены в `memory-facts.operations`, доступны в CLI
(`fact_approve`, `fact_reject`), MCP (`ragraf_fact_approve`,
`ragraf_fact_reject`) и на поверхности. `review_state` и `scope_id` убраны
из `telemetry.not_recorded`: оба поля есть в модели (карточка
`fact-scope-isolation` добавила `scope_id`).

## Проверки

`tests/test_fact_quarantine.py` — 12/12: active для stated/document с
источником, pending для derived и явных видов без источника, legacy-вызов без
`source_kind` остаётся active, recall скрывает pending и считает
`pending_hidden`, `include_pending` показывает кандидатов, approve переводит
в active и пишет историю, reject требует причину, rejected не отдаётся и не
блокирует ключ. Смежные: `test_fact_provenance` 21/21,
`test_fact_recall_ranking` 41/41, `test_fact_temporal` 31/31.

Замер `factbench` вызывает `recall(include_pending=True)` в двух местах
(`fact_recall` и `fact_related`): bench меряет ранжирование и полноту выдачи на
подготовленных фактах, а не карантин; без `include_pending` derived-кандидаты
скрывались бы и базовая линия замера падала бы. Это свойство замера, а не
ослабление правила recall: в рабочем вызове pending по-прежнему скрыт.

## Риски и границы

- Старые строки `active` — осознанное исключение; если владелец захочет
  перевести legacy в pending, нужна отдельная миграция с `include_pending`
  по умолчанию или ручным подтверждением.
- `contract_pin`/surface/пины и полный набор гейтов требуют пересборки
  поверхности после добавления двух операций (см. handoff).
- `scope` не реализован — отдельная карточка.
