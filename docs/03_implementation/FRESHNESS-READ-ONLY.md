# freshness — чтение по умолчанию; переиндексация только явным флагом

> Идея `freshness-read-only` (7/10; 24.12.2026). Модули:
> `src/ragraf/facade.py` (`op_freshness`), `src/ragraf/cli.py` (`--reindex`).
> Проверка — `tests/test_freshness_read_only.py` (25 свойств).

## Зачем

Замер A/B MD.Viewer.Windows (23.12.2026): `freshness --force` внутри вызова
переиндексировал корпус за 11,84 с и 7,03 с и менял ревизию
(rev-0004→rev-0005→rev-0006), а аудит R3 требует `rev_before == rev_after` у
диагностического вызова. Причина была в умолчании `op_freshness(...,
auto_reindex=True)`: CLI звал операцию без флага, и при расхождении сторожа
запускалась пересборка.

## Как теперь

* `op_freshness(force=False, auto_reindex=False, reindex=False)` — по
  умолчанию ТОЛЬКО ЧТЕНИЕ: `watch.check(auto_reindex=False)`; при расхождении
  ответ несёт `stale=true`, `stale_reason`, `recommendation` («запустите
  `ensure` / `reindex` (или `freshness --reindex`)») и `read_only=true`,
  индекс и `rev_history` не меняются.
* Явный флаг: CLI `query freshness --reindex` (можно вместе с `--force`)
  вызывает `op_freshness(..., reindex=True)` → `watch.check(auto_reindex=True)`.
  В ответе: `reindexed`, `reindex_seconds`, `rev_before`, `rev_after`,
  `rev_change`, `read_only=false`.
* A/B-режим (`RAGRAF_PHASE`/`RAGRAF_QUERY_ID` или `RAGRAF_MEASURE`): явная
  переиндексация дополнительно пишет событие `freshness_reindex` в
  `measure.jsonl` (`phase`, `query_id`, `rev` = новая ревизия, `ms`,
  `args_digest`). Неявной переиндексации из `freshness` больше нет вовсе.
* Отдельные команды `index`/`reindex`/`ensure` по-прежнему пересобирают
  корпус — это их работа, а не диагностического чтения.

## Проверка

`tests/test_freshness_read_only.py`: подпись умолчания `False`; без флага —
`stale`, `read_only`, ревизия и `rev_history` те же, < 1 с, есть причина и
рекомендация; с `reindex=True` — `rev_change`, `reindex_seconds` и +1 ревизия;
то же через CLI без флага и с `--force --reindex`; событие `freshness_reindex`
в `measure.jsonl` с `phase`/`query_id`/`rev`.
