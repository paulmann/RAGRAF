# Счётчики ревизии: один источник и одни определения

> Идея `revision-counters-single-source` (7/10; 24.12.2026). Модули:
> `src/ragraf/indexer.py` (`_write_coverage`, `report.*`,
> `revision_counter_check`), `src/ragraf/facade.py` (`index_status`),
> `src/ragraf/cli.py` (`check`, `status`). Проверка —
> `tests/test_revision_counters.py` (16 свойств).

## Зачем

Замер A/B MD.Viewer.Windows: отчёт/журнал индексатора rev-0001 давал
`nodes=2242, edges=13304`, а `rev_history` той же ревизии — `2906/13116`;
snapshot rev-0005 имел `coverage.edges_stated+derived=14947` против
`edge_kinds.total=14802` (`stated+derived=8699+6103=14802`).

Причины две: отчёт брал длину списков строк прогона (строки схлопываются по
ключу `node_id`, а резолверы и перенос CPG добавляют рёбра ПОСЛЕ загрузки), а
`_write_coverage` считал `edges_stated/derived` по тем же спискам, а не по
таблице.

## Что теперь

* **Источник истины — таблицы `graph.sqlite`** (`file`, `node`, `edge`):
  `COUNT(DISTINCT path)`, `COUNT(*)`, `COUNT(*) … provenance`.
* `report.files/nodes/edges` = `actual_files/unique_nodes/actual_edges` —
  те же числа, что пишет `seal_rev` в `rev_history` (журнал и история
  совпадают).
* `coverage.symbols = COUNT(*) node`, `coverage.edges = COUNT(*) edge`,
  `coverage.edges_stated/derived = COUNT(*) by provenance` — один источник с
  `edge_kinds` (тот же запрос по таблице). Примечания к метрикам называют
  источник.
* `indexer.revision_counter_check(graph_conn, control_conn, rev_id)` сверяет:
  `coverage.edges_stated + edges_derived == coverage.edges`,
  `coverage.edges == edge_kinds.total == COUNT(*) edge`,
  `coverage.symbols == COUNT(*) node`, и `rev_history.files/nodes/edges` ==
  табличные counts (state=ready). Возвращает `ok`, `problems`, `figures`,
  `coverage`, `rev_history`, `sources`.
* **`index_status`** отдаёт `result.counter_check` (версия снимка 7); при
  расхождении добавляет предупреждение в `limits` и в `quality.problems`
  (`healthy=false`); CLI `status` печатает «счётчики: сходятся…» или
  «ВНИМАНИЕ: счётчики ревизии расходятся: …».
* **CLI `check`** после строк свежести печатает «счётчики ревизии: файлов N,
  узлов N, рёбер N (stated N, derived N) — совпадают с coverage, edge_kinds и
  rev_history» либо предупреждение с проблемами.
