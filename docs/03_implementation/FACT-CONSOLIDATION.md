# Консолидация фактов: приём готовых выводов в `pending` (fact-consolidation)

Карточка `fact-consolidation` (4/10, planned rev 3). Реализовано 28.12.2026:
операция `fact_consolidate` принимает выводы-кандидаты **извне**, проверяет
ограничения и пишет их только в `pending`. Модель внутри ядра не вызывается —
это снимает противоречие постановки («предлагает выводы» против §9: RAGRAF не
рантайм приложений): генератор выводов — внешний, ядро отвечает за проверку и
хранение кандидатов.

## Операция

`fact_consolidate(candidates, dry_run=true, max_outputs=3,
confirm_derived_depth=false, scope_id, cross_scope)` — возможность
`memory-facts` (pro, важность 4/10; `edition_baseline.json` — 20 операций).

`candidates` — JSON-список (или список) объектов:
`{subject, predicate, value, because_of: [fact_id, ...], namespace?,
confidence?, derived_depth?, importance?, tags?, reason?}`.

Возвращает `{scope_id, dry_run, max_outputs, confirm_derived_depth, candidates:
[{index, status: proposed|created|rejected, code, reason, because_of,
derived_depth, fact_id?, review_state?, confidence?, ...}], created, proposed,
rejected, rejected_reasons, step: dry_run|pending, source: "fact"}`.

### Ограничения (проверяются до записи)

| Правило | Код отказа |
|---|---|
| непустой список кандидатов; JSON разбирается | `candidates_required`, `bad_candidates` |
| не больше `MAX_CONSOLIDATION_OUTPUTS = 3` выводов за прогон (и `max_outputs` 1..3) | `too_many_candidates`, `bad_limit` |
| `because_of` непустой, без повторов | `because_of_required`, `duplicate_basis` |
| каждое основание существует в той же области, не удалено, не rejected/pending | `basis_not_found`, `basis_not_active` |
| запрет самоподтверждения: ссылка на свой `id`/`fact_id` или ключ вывода совпал с ключом основания | `self_confirmation` |
| два кандидата на один ключ в прогоне; ключ уже занят активным фактом | `duplicate_candidate`, `fact_exists` |
| `derived_depth > 1` (или основание само derived / вывод консолидации) — только с `confirm_derived_depth=true` | `derived_depth_confirmation_required` |
| `derived` не увереннее 0.7 | `confidence_too_high` |
| `dry_run=true` (умолчание) — только предложение, ничего не пишется | — |
| запись — только `review_state="pending"`, `source_kind="derived"`, `confidence <= 0.7` | — |

### Хранение и отзыв вместе с основанием

- Таблица `fact_consolidation(derived_fact_id, scope_id, derived_depth,
  created_at)` и `fact_basis(derived_fact_id, base_fact_id, scope_id)` (DDL в
  `facts.py`, содаётся `_ensure_schema`).
- `_revoke_dependents(base_ids, scope, moment, reason, skip, dead_bases)`
  вызывается при `fact_forget`, `fact_reject` (`_decide_review`) и `fact_erase`:
  вывод переводится в `rejected` с причиной в `fact_history` («основание
  отозвано (...): причина») и попадает в `revoked_dependents` ТОЛЬКО когда у
  него не осталось живого основания (revocation-residue-facts, 29.12.2026:
  живое основание — факт существует, не удалён, `review_state='active'`, не в
  отзываемых). Вывод с живым основанием остаётся активным и назван в
  `kept_dependents` с `remaining_bases`; строки `fact_basis` на неживые
  основания удаляются (`basis_removed`). `fact_erase` также стирает
  `fact_edge` стёртых фактов (`edges_removed`) и строки
  `fact_basis`/`fact_consolidation` стёртых выводов; `dead_bases=set(ids)` —
  стираемые основания не считаются живыми. Замер обоих классов ошибок отзыва —
  `docs/03_implementation/FACT-REVOCATION.md`.
- `dry_run=true` по умолчанию: расписание и внешний генератор решают, когда
  звать с `dry_run=false`; интерактивный ответ операцию не запускает.

## Проводка

- `src/ragraf/facts.py`: `FactStore.consolidate`, `_revoke_dependents`,
  `MAX_CONSOLIDATION_OUTPUTS`, DDL `fact_consolidation`/`fact_basis`.
- `src/ragraf/facade.py`: `op_fact_consolidate` (гейт `memory-facts`).
- `src/ragraf/cli.py`: `query fact_consolidate --candidates '...'`
  (`--max-outputs`, `--confirm-derived-depth`, `--apply` для записи; без
  `--apply` — dry_run).
- `src/ragraf/mcp_server.py`: `ragraf_fact_consolidate` (TOOLS, `_TOOL_META`,
  `_handlers`).
- `src/ragraf/edition_baseline.json`: `memory-facts.operations` +=
  `fact_consolidate` (19 → 20).
- Проверка: `tests/test_fact_consolidation.py` — 32 свойства, CORE
  (`tools/check_all.py`): dry_run, запись в pending/derived, recall
  скрывает/показывает, `fact_basis`/`fact_consolidation`, отказы
  (`because_of_required`, `basis_not_found`, `self_confirmation`,
  `duplicate_basis`, `confidence_too_high`, `too_many_candidates`,
  `bad_limit`, `duplicate_candidate`, `fact_exists`, `basis_not_active`),
  `derived_depth > 1` и подтверждение, отзыв через forget/reject/erase.

## Границы

- Модель внутри ядра не вызывается — только приём готовых кандидатов; «1–3
  вывода» задаёт внешний генератор, ядро ограничивает число и проверяет.
- Период/выборка «активных фактов за период» — задача внешнего генератора
  (он получает факты через `fact_recall`); операция проверяет лишь переданные
  `because_of`.
- `derived_depth` вычисляется по основаниям (derived/консолидация → 2) и по
  явному полю кандидата; глубина > 1 не запрещена, а требует подтверждения.
- Документ: этот файл; вики: `.work/wiki/92-Fact-Consolidation.md`;
  CHANGELOG en+ru.
