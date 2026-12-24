# retrieval_facts vs diagnostic_items, span_ratio, компактный repo_map, p95

> Идея `fact-count-vs-span-ratio` (6/10; 24.12.2026). Модули:
> `src/ragraf/telemetry.py`, `src/ragraf/feedback.py`, `src/ragraf/analytics.py`,
> `src/ragraf/cli.py`, `src/ragraf/facade.py` (`op_repo_map`). Проверка —
> `tests/test_fact_count_vs_span.py` (28 свойств).

## Зачем

Замер A/B MD.Viewer.Windows: `index_status` отдавал 29 `fact_count` дважды,
`task_stats` — 8/10/10 фактов без span; всего 183 «факта» и 43 span (23,5 %),
а `hit_rate` 74,2 % считался как `fact_count > 0` и рос от диагностических
операций. `repo_map` давал 65 фактов / 11 span (16,9 %). p95 для 31 вызова в
отчёте — 1180.777, тогда как nearest-rank даёт 7033.479.

## Что теперь

* **`DIAGNOSTIC_OPS`** (`telemetry.py`): index_status, task_stats, usage,
  freshness, catalog, gate, quality_*, bench_run, preflight, drift_report/ack,
  contract_pin_*, communities, answer_rubric, ... Их `fact_count` — пункты
  ОТЧЁТА о самом RAGRAF, а не найденные факты.
* `Telemetry.summary` отдаёт раздельно: `retrieval_calls`, `diagnostic_calls`,
  `retrieval_facts`, `retrieval_facts_with_span`, `diagnostic_items`,
  `span_ratio` (retrieval_with_span / retrieval_facts) + `span_ratio_means`.
  `hit_rate` = retrieval-вызовы с `facts_with_span > 0` / `retrieval_calls`
  (`hit_rate_means` говорит это прямо); старое «хоть какой факт» —
  `calls_with_any_fact`; диагностика не меняет ни `hit_rate`, ни `span_ratio`.
* `feedback.collect`/`render` и `analytics.export_payload` несут
  `retrieval_facts`, `retrieval_facts_with_span`, `diagnostic_items`,
  `span_ratio`, `hit_rate_means`. CLI `usage` печатает retrieval_facts и
  diagnostic_items отдельными строками.
* **p95** — `percentile_nearest_rank(values, q) = sorted[ceil(q*n) - 1]`
  (реальное наблюдение, без интерполяции). `summary.p95_ms`, `median_ms`,
  `max_ms`, `p95_ms_method`.
* **`repo_map detail="compact"`** — только `path`/`line`/`symbols` (без `top`
  и `top_centrality`), каждый факт со ссылкой; `detail` принимает
  `normal|deep|compact` (CLI, MCP-схема, OP_CHOICES). `normal`/`deep`
  по-прежнему несут `top` с `path` у каждого символа.
