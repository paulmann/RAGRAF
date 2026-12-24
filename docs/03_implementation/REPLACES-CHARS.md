# replaces_candidates_chars и replacing_output_chars: два разных числа

> Идея `replaces-chars-vs-replacing` (7/10; 24.12.2026). Модули:
> `src/ragraf/telemetry.py` (`summary`), `src/ragraf/feedback.py`
> (`collect`, `render`), `src/ragraf/analytics.py` (`export_payload`),
> `src/ragraf/cli.py` (`usage`). Проверка — `tests/test_replaces_chars_names.py`
> (24 свойства).

## Зачем

Замер A/B MD.Viewer.Windows: `sum(replaces_chars)=1 324 497` (сырые кандидаты
вызовов) стояла рядом с replacing-оценкой `23 271` (сумма `result_chars` 17
вызовов с `replaces=1`) — различие в 57 раз, и одно число читалось как
измеренная экономия. «517 строк» было производной 23271/45, а не измеренными
строками (фактические fallback-чтения — 14 файлов / 232 765 символов).

## Что теперь

* `replaces_candidates_chars` = `SUM(replaces_chars)` — кандидаты, которые
  могли бы заменить чтение; это **НЕ** факт экономии.
* `replacing_output_chars` = `SUM(result_chars) WHERE replaces = 1` — факт
  вывода заменяющих вызовов (измерение по журналу).
* Рядом — формулы (`*_formula`), `field_aliases` (старое
  `result_chars_replacing_reading` = `replacing_output_chars`), `baselines`
  (`chars_per_token=4`, `chars_per_line=45`, источник `bench_corpus.py`) и
  `assumptions` (список формул).
* `est_lines_not_read` остаётся, но помечен: `est_lines_not_read_means`
  начинается «ОЦЕНКА (не измерение): replacing_output_chars / 45…»,
  `est_lines_not_read_label="оценка"`. В `feedback.render` строка про строки
  всегда несёт «ОЦЕНКА … это не измерение», строка кандидатов — «НЕ факт
  экономии». В CLI `usage` печатаются оба числа с формулами, причёски
  `by_kind`/`by_task` подписаны «(оценка)».
* `analytics.export_payload` переносит `replacing_output_chars`,
  `replaces_candidates_chars`, `estimated_lines_not_read_is_estimate=true`,
  `assumptions`, `baselines`.
