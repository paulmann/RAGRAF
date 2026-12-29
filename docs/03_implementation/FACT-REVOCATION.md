# Отзыв фактов: живые основания и остаток после стирания (revocation-residue-facts)

Карточка `revocation-residue-facts` (7/10, Pro `memory-facts`, planned
29.12.2026). Идея: после отзыва источника (`fact_forget`, `fact_reject`,
`fact_erase`) измерены два класса ошибок — **over-retention** (выведенное
остаётся) и **over-redaction** (пропадает подтверждённое другим источником) —
и закрыты отзывом по живому основанию.

## Замер до/после

Песочница в памяти (`tools/measure_fact_revocation.py`), слой фактов с
консолидацией (`fact_basis`) и рёбрами (`fact_edge`):

| Класс | До (29.12.2026, до правки) | После |
|---|---:|---:|
| over-redaction: вывод с основаниями [b1, b2] после `forget(b1)` при живом b2 | **1** (rejected) | **0** (active, в `kept_dependents`) |
| over-retention: рёбер `fact_edge` (вкл. `:vN`) на стёртый `fact_erase` факт | **5** | **0** (`edges_removed`) |
| строки `fact_basis` на отозванное/стёртое основание | оставались (forget) | удалены (`basis_removed`) |
| активных выводов стёртого основания | 0 | 0 |
| история и наблюдения стёртого | 0 | 0 (как прежде) |
| стирание вывода: живых оснований осталось | 2 | 2 (не тронуты) |

Команда замера: `python tools/measure_fact_revocation.py` (код 0 при нулевых
классах, `--json`/`--out`).

## Правило

`_revoke_dependents(base_ids, scope, moment, reason, skip=None, dead_bases=None)`
(`src/ragraf/facts.py`) при отзыве основания:

1. Строки `fact_basis` на неживые основания удаляются всегда (`basis_removed`).
2. Вывод (active или pending) **не** отзывается, если у него осталось **живое**
   основание — факт существует, `is_deleted=0`, `review_state='active'` и не
   входит в отзываемые (`base_ids`/`dead_bases`/`skip`). Такой вывод назван в
   `kept_dependents`: `[{fact_id, remaining_bases}]`.
3. Вывод без живых оснований переводится в `rejected` с записью истории
   «основание отозвано ({base}): {reason}» (скрыт из recall) и назван в
   `revoked_dependents`; уже rejected — не дублируется.
4. `fact_erase` передаёт `dead_bases=set(ids)` (строки ещё в `fact` до
   удаления) и стирает `fact_edge`, ссылающиеся на стёртые факты и их версии
   `:vN` (`edges_removed`), вместе с историей, наблюдениями, `fact_basis` и
   `fact_consolidation` — стирание физическое, производные не «прячутся».

Ответы `fact_forget`, `fact_reject`/`fact_approve` (reject), `fact_erase`
получают поля `kept_dependents`, `basis_removed`; `fact_erase` — `edges_removed`.
Поля ответа — не новая операция: поверхность (операции/инструменты/подкоманды)
не меняется.

## Границы

- Отзыв по основанию касается выводов консолидации (`fact_basis`); `fact_edge`
  на `reject`/`forget` остаются в таблице и скрываются `fact_neighbors`
  (`hidden.deleted/rejected`) — мягкое удаление оставляет надгробие, история
  `forget` append-only (граница, а не недоделка).
- Стирание `fact_erase` удаляет рёбра только своей области (`scope_id`);
  `:vN`-ссылки — по префиксу `id:v%` (id `:` не содержат).
- Основание в `pending` живым не считается (как и консолидация требует
  `basis_not_active`); битая строка `fact_basis` без факта — не живая.
- Вывод, скрытый `rejected`, остаётся строкой `fact` и `fact_consolidation`
  (метаданные вывода); его `fact_basis` пуст.

## Проводка и проверки

- Код: `src/ragraf/facts.py` — `_revoke_dependents`, `forget`, `_decide_review`,
  `erase`.
- Замер: `tools/measure_fact_revocation.py` (`oneoff_shipped_now` 378 → 379).
- Тесты: `tests/test_fact_revocation.py` — 35 свойств, CORE (`tools/check_all.py`):
  over-redaction, последнее основание, over-retention стирания (рёбра, `:v1`,
  история, `fact_basis`), стирание вывода при живых основаниях, область beta
  против alpha, pending-вывод, числа замера. `tests/test_fact_consolidation.py`
  §5 обновлён: двухосновный вывод живёт при одном живом основании (было — это
  и есть over-redaction), отзывается по последнему; 37/37.
- Смежные: `test_fact_edge_graph.py` 26/26, `test_fact_scope.py` 27/27,
  `test_fact_quarantine.py` 12/12, `test_facts.py`, `test_fact_temporal.py`
  31/31, `test_fact_observations.py` 49/49, `test_fact_import_sources.py` 21/21,
  `test_fact_cas.py` 23/23.
- Документы: `FACT-CONSOLIDATION.md` (§ отзыв), `FACT-EDGE-GRAPH.md` (рёбра
  стираются при `fact_erase`), `community/CHANGELOG.md` [Unreleased].
