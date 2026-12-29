# Граф связей между фактами: about, supersedes, fact_neighbors

> Карточка `fact-edge-graph` (5/10, 2026-12-11, автор AutoClaw 2).
> Код: `src/ragraf/facts.py`, `src/ragraf/facade.py`, `src/ragraf/cli.py`,
> `src/ragraf/mcp_server.py`, `src/ragraf/edition_baseline.json`; проверка:
> `tests/test_fact_edge_graph.py` (26 свойств). Возможность `memory-facts`
> (pro), 15→16 операций.

## Модель

Таблица `fact_edge(edge_id, scope_id, src_fact_id, dst_fact_id, kind,
provenance, created_at)` с закрытым словарём `EDGE_KINDS = about |
contradicts | supports | supersedes`. В этой карточке автоматически создаются
только два вида:

- `about` — факты одного субъекта в одной области (`scope_id + namespace +
  subject`). При записи нового факта ребро создаётся `new -> old` с
  провенансом `same_subject`; при миграции старых пар — `backfill:same_subject`.
  Ребро одно на пару, `fact_neighbors` обходит его в обе стороны и показывает
  `direction` (`out`/`in`).
- `supersedes` — новое значение замещает прежнее (`fact_replace` и
  `fact_supersede`): узел `fact_id:vN` ссылается на `fact_id:v(N-1)` с
  провенансом `fact_replace`; `fact_observe` пишет `fact_observe`; старые
  цепочки из `fact_history.superseded_by` поднимаются миграцией
  (`backfill:history`). Узлы версий адресуются строкой `fact_id:vN`, корень
  без версии разрешается в текущую версию.

`contradicts` и `supports` остаются в закрытом словаре, но автоматически не
генерируются: для них нет измеренного правила без LLM (карточка ограничила
работу `about` и `supersedes`).

## Область и видимость

- `scope_id` есть у каждого ребра; `_add_edge` проверяет область обоих
  концов и отказывает `scope_violation`, если ребро пересекало бы границу.
  `fact_neighbors` читает только рёбра своей области; чужая область требует
  `scope_id` + `cross_scope` и пишется в аудит, как остальные операции памяти.
- Удалённые (`is_deleted=1`), `rejected` и `pending` (без
  `include_pending=True`) узлы **не отдаются**; их число названо в
  `hidden: {deleted, rejected, pending}`. Корень из скрытого состояния —
  отказ `fact_gone`.
- Повторный обход не дублирует узлы/рёбра; порядок BFS детерминирован.

## Операция

`fact_neighbors(fact_id, depth=1, include_pending=False, scope_id="",
cross_scope="")` (CLI `--fact-id`, `--depth`, `--include-pending`,
`--scope-id`, `--cross-scope`; MCP `ragraf_fact_neighbors`):

- `depth` — целое 1..`MAX_EDGE_DEPTH = 3`; выход за предел — `bad_depth`
  (глубина ограничена тремя шагами, чтобы обход не разрастался);
- ответ: `nodes` (`node_id`, `fact_id`, `version`, `scope_id`, `namespace`,
  `subject`, `predicate`, `value`, `confidence`, `review_state`, `deleted`,
  `source`, `action`), `edges` (`src_fact_id`, `dst_fact_id`, `kind`,
  `provenance`, `direction`, `from_node`, `to_node`), `root`, `depth`,
  `total_nodes`, `total_edges`, `hidden`.

Операция объявлена в `memory-facts.operations`, CLI, MCP и поверхности.

## Проверки

`tests/test_fact_edge_graph.py` — 26/26: `about` на общий subject; соседи и
направление; глубина 1..3 и `bad_depth`; `supersedes` v2→v1 после замены с
провенансом; адресация `fact_id:vN`; отсутствие рёбер между областями;
`scope_violation`/cross-scope; скрытые pending/rejected/deleted и счётчики
`hidden`; объявления CLI/MCP/baseline. Смежные: `test_fact_scope` 27/27,
`test_facts` 37/37, `test_fact_temporal` 31/31.

## Риски и границы

- `contradicts`/`supports` не заполняются: нужны правила выявления или
  внешний генератор; закрытый словарь и CHECK-ограничение уже готовы.
- `about` связывает только одинаковый `namespace + subject`; близкие по
  смыслу субъекты («сервис» и «сервис API») без модели не связываются.
- Старые версии читаются из `fact_history`; после физического стирания
  (`fact_erase`) история и рёбра `fact_edge` (включая ссылки версий `:vN`)
  удаляются вместе с фактом — число снятых рёбер в `edges_removed`
  (revocation-residue-facts, `FACT-REVOCATION.md`). На мягком `forget` и
  `reject` рёбра остаются в таблице и скрываются `neighbors`
  (`hidden.deleted/rejected`).
