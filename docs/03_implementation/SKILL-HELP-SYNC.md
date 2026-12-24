# Навык, справка и телеметрия — по фактическому CLI

Идея 14j `skill-help-telemetry-sync` (замер A/B MD.Viewer.Windows, 23.12.2026,
R13). До правки навык `ragraf-core` и его справочники описывали CLI и семантику
телеметрии иначе, чем они работают:

- пример `ensure <каталог проекта>` в навыке падал с `ConfigError` (2 раза в
  прогоне B) — лечение в `ensure-dir-config-error` (24.12.2026), теперь
  каталог принимается, конфиг ищется в реестре и каталоге конфигов, битая
  запись чинится;
- `freshness` в `reference/operations.md` был описан как «расхождение сумм,
  при необходимости реиндексация» — после `freshness-read-only` он по
  умолчанию ТОЛЬКО ЧИТАЕТ (`read_only=true`, `stale_reason`, `recommendation`)
  и индекс не меняет; пересборка — явным `freshness --reindex` либо
  `ensure`/`reindex`;
- `repo_map.detail` перечислял только `normal`, `deep` — добавлен `compact`
  (`csharp-partial-ambiguous-edges`, 24.12.2026);
- в отчёте B `replacing_chars` был подан как оценка, а `est_lines_not_read=517`
  читался как измерение; после `replaces-chars-vs-replacing` два имени:
  `replacing_output_chars` (факт вывода заменяющих вызовов,
  `SUM(result_chars) WHERE replaces=1`) и `replaces_candidates_chars` (кандидаты,
  `SUM(replaces_chars)` — НЕ факт экономии), а `est_lines_not_read` помечен
  ОЦЕНКОЙ (`replacing_output_chars / 45`);
- `RAGRAF_MEASURE` (src/ragraf/measure.py) включает журнал замера вручную; в
  A/B-режиме (`RAGRAF_PHASE`/`RAGRAF_QUERY_ID`) журнал пишется сам, и навык
  это называет;
- `usage --agent` рядом с `--agent-id/--agent-name/--agent-body` из
  `skill_export` был неочевиден: справка теперь называет пример
  `usage --agent AutoClaw`, есть алиас `--agent-name` (идея
  `usage-agent-filter-flag`).

## Что изменено

| Файл | Что |
|---|---|
| `docs/skills/ragraf-core/SKILL.md` | `ensure <каталог проекта>` без ConfigError; `freshness` только чтение и `--reindex`; `RAGRAF_MEASURE` в A/B; заменяющие поля и оценка строк; `usage --agent` (алиас `--agent-name`) |
| `docs/skills/ragraf-core/reference/operations.md` | строка `freshness` — только чтение + рекомендация + `--reindex`; `repo_map.detail` (`normal`, `deep`, `compact`); строка `usage` — retrieval/diagnostic, replacing-поля, p95 nearest-rank, фильтр `--agent` |
| `plugin-cli/skills/ragraf-cli/SKILL.md`, `harness/…/SKILL.md` | те же факты про `freshness` (объявленные варианты пересобраны вместе с источником) |
| `src/ragraf/cli.py` | `usage`: алиас `--agent-name`, `--json` (только отфильтрованные строки), явная ошибка кодом 2 при неизвестном имени с перечислением известных и подсказкой; имя без учёта регистра находит настоящего агента |
| `tests/test_skill_help_sync.py` | 26 свойств: grep-инвариант навыка и справки против кода, живой `ensure <каталог>` без ConfigError |
| `tests/test_usage_agent_filter.py` | 14 свойств: справка с примером и алиасом, `usage --agent AutoClaw --json` — только его строки, алиас и регистр, неизвестное имя — код 2 и подсказка, а не нули |

Копии навыка синхронизированы `tools/sync_skill_variants.py`; пары `declared`
в `docs/skills/ragraf-core/VARIANTS.json` пересобраны вместе с источником;
`tools/check_skill_variants.py` — 36 осмотрено, 0 находок.

## Тесты

- `tests/test_skill_help_sync.py` — 26/26.
- `tests/test_usage_agent_filter.py` — 14/14.
- `tests/test_skill_numbers.py`, `tools/check_skill_variants.py` — зелёные.

Оба новых набора внесены в список CORE `tools/check_all.py`.

## Границы

- Ошибка неизвестного имени действует для CLI `usage`; MCP-инструмент
  `ragraf_usage` фильтр получает параметром `agent` и нули на чужом имени
  сохраняет (там нет интерактивного исправления).
- Журнал замера вручную по-прежнему требует `RAGRAF_MEASURE`; авто-включение
  только при `RAGRAF_PHASE`/`RAGRAF_QUERY_ID`, и это названо в навыке.
