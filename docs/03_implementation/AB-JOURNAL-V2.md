# Журнал A/B v2: обязательные поля и полный журнал CLI

> Идея `ab-v2-journal-complete` (10/10, Enterprise — общий код телеметрии;
> 23.12.2026). Модули: `src/ragraf/telemetry.py`, `src/ragraf/measure.py`,
> `src/ragraf/facade.py`, `src/ragraf/cli.py`; гейт `tools/ab_audit.py`;
> проверка `tests/test_ab_journal_v2.py` (66 свойств). Поверхность не
> менялась: 118 операций, 125 инструментов, 28 подкоманд, 33 возможности.

## Зачем

Замер A/B MD.Viewer.Windows (23.12.2026) показал три дефекта журнала:

- в `usage_call` не было обязательных полей A/B v2 — `query_id`, `phase`,
  `accepted`, `hits`, `exit`; фазы и номер вопроса пришлось восстанавливать
  вручную;
- non-query CLI (`ensure`, `index`, `catalog`, `usage`) не писались в журнал
  вовсе — 0 записей;
- `ragraf.calls=20` в отчёте руки B не сходился с 12 строками `usage_call`.

Без полного журнала сравнительный прогон нельзя проверить и сопоставить —
поэтому у журнала теперь есть обязательные поля, а у фикстуры из двух рук —
гейт `tools/ab_audit.py`.

## Схема журнала (`usage_call`, `usage_session`)

Догоняющая миграция (`Telemetry._ensure_schema`, `src/ragraf/telemetry.py:309`):
колонки `phase TEXT`, `query_id TEXT` добавляются в обе таблицы,
`accepted INTEGER`, `hits INTEGER`, `exit INTEGER` — в `usage_call`; индекс
`idx_usage_call_ab(phase, query_id)`. У старых строк значения NULL —
«не записывалось», а не «пусто»: журнал не требует удаления.

| поле | смысл | источник |
|---|---|---|
| `phase` | фаза опыта (A/B или имя фазы) | `--phase` query-операции → фасад; иначе `RAGRAF_PHASE` |
| `query_id` | номер вопроса | `--query-id` → фасад; иначе `RAGRAF_QUERY_ID` |
| `accepted` | эвристика слоя: 1 — результат найден (`found`) и без ошибки, иначе 0 | `Facade._record` (`src/ragraf/facade.py:1597`) |
| `hits` | число элементов выдачи: длина списка `result` или известного списка `hits`/`results`/`facts`/`items`/`families`/`pairs`/`intervals`; NULL — не применимо | `result_hits` (`src/ragraf/facade.py:728`) |
| `exit` | код возврата слоя: 0/1 операции фасада; у CLI-строки — фактический код возврата команды | `Facade._record` / `cli._record_cli_measure` |

`accepted` — именно эвристика слоя («выдача не пуста и без ошибки»), а не
вердикт агента: окончательное «принят ли факт» вне инструмента и в журнал
его слоя не пишется (различие названо и в `hit_rate_means` сводки).

## Контекст процесса A/B

`measure.context_phase()` / `measure.context_query()` (`src/ragraf/measure.py:62`)
читают `RAGRAF_PHASE` / `RAGRAF_QUERY_ID`. Параметр `--phase`/`--query-id`
query-команды сильнее окружения для строк фасада; для остальных команд
(и строк замера) действует окружение.

**Замер в A/B-режиме включается по умолчанию:** если задан `RAGRAF_PHASE`
или `RAGRAF_QUERY_ID`, а `RAGRAF_MEASURE` не задан, `measure.target()` →
`<cwd>/.work/measure.jsonl` (`src/ragraf/measure.py:81`). Каталог `.work`
исключён из корпуса, поэтому авто-журнал не двигает контрольную сумму.
Явный `RAGRAF_MEASURE=<путь>` по-прежнему сильнее умолчания.

## Все CLI-команды в журнал замера

`measure.record(...)` (`src/ragraf/measure.py:124`) получил поля `hits` и
`accepted`; пустые `phase`/`query_id` берутся из окружения. Строка JSONL:

    {ts, op, args_digest, chars, tokens, tokens_method, ms, found, stale, rev,
     exit_code, phase, query_id, hits, accepted}

`cli.main()` пишет строку на ЛЮБУЮ команду, кроме `query` (там строки пишет
фасад по операциям — вторая была бы дублем): `op` = подкоманда (`ensure`,
`index`, `catalog`, `usage`, …), `exit_code` = фактический код возврата,
`found`/`accepted` = 1 при коде 0, `hits` = NULL. Точки входа —
`_record_cli_measure` (`src/ragraf/cli.py:4618`), `_recorded_without_config`
(`src/ragraf/cli.py:4645`) для команд без конфига и `_recorded_run`
(`src/ragraf/cli.py:4653`) для команд с конфигом. Ошибка записи замера
называет себя в stderr и НЕ меняет код возврата команды.

## Полнота журнала и снимок по границе ts

- `measure.journal_completeness(rows)` (`src/ragraf/measure.py:175`) — доля
  строк с заполненными `phase`, `query_id` и `exit_code`; пустой журнал —
  None («измерить нечем»), а не 1.0.
- `Telemetry.summary()` несёт `journal_completeness` (по выборке, те же
  условия WHERE; старые строки NULL в долю не входят) и `calls_with_ab_fields`
  (`src/ragraf/telemetry.py:1050`).
- **Согласованный снимок по границе ts:** `summary(since_ts=…, until_ts=…)`
  (`src/ragraf/telemetry.py:561`) отсекает строки по `ts` (epoch,
  включительно); граница видна в `filter.since_ts`/`filter.until_ts`.
  `ab_audit.py --until-ts <epoch|ISO>` обрезает по той же границе и JSONL
  замера, и `control.sqlite` — поздняя запись не заставляет руки
  расходиться. Строка без разобранного `ts` при заданной границе в снимок
  не входит.

## Гейт `tools/ab_audit.py`

Вход — каталог фикстуры с руками (подкаталог на руку, `A/`, `B/`, …):

- `measure.jsonl` — журнал замера (обязателен);
- `summary.json` — `calls_total`, `chars_total` (и `tokens_total`, если
  назван);
- `control.sqlite` — журнал `usage_call`/`usage_session` (необязателен).

Проверки на руку:

1. 100 % строк `measure.jsonl` имеют непустые `phase` и `query_id`;
2. non-query CLI присутствуют: есть строка `op` из `ensure`/`index`/`catalog`/`usage`;
3. `journal_completeness >= 0.95`;
4. `summary.json` пересчитывается из JSONL без расхождений (`calls_total`,
   `chars_total`, `tokens_total`);
5. `control.sqlite`: в `usage_call` и `usage_session` есть колонки
   `phase`/`query_id`, в `usage_call` также `accepted`/`hits`/`exit`; 100 %
   строк `usage_call` (в снимке) имеют непустые `phase` и `query_id`.

Код возврата: 0 — все руки прошли, 1 — есть находки (печатаются), 2 —
аргументы/фикстура не годятся (нет каталога, кривая `--until-ts`).
Фикстура из одной руки — находка «нужно не меньше двух рук»; пустая — код 1.

## Замер (23.12.2026)

`tests/test_ab_journal_v2.py` — 66/66: миграция старой базы (колонки в обеих
таблицах, старая строка цела с NULL, новый `CallRecord` пишется целиком);
контекст окружения и приоритет полей записи; `journal_completeness` на
полной (1.0), смешанной (1/3) и пустой (None) выборке; `measure.record` с
`hits`/`accepted` и подстановкой окружения; авто-включение замера в
A/B-режиме; CLI end-to-end `catalog` → строка `op="catalog"` с `phase`,
`query_id`, `exit_code=0`, `accepted=1`; `summary` с `since_ts`/`until_ts`;
`ab_audit.py` — чистая фикстура (код 0), `--json`, `--until-ts` (ISO и
кривая → код 2) и приманки: строка без `phase`, нет non-query CLI,
`summary.calls_total=20`, строка `usage_call` без `query_id`, старая схема
`control.sqlite`, пустая фикстура, поздняя строка за границей снимка;
`result_hits` (список, `hits`, `families`, скаляр, None).

Прежние наборы телеметрии: `test_task_stats`, `test_telemetry_agent`,
`test_telemetry_facts`, `test_p2_features`, `test_measure`,
`test_fact_export_erase` — зелены.

## Пределы

- `accepted` — эвристика слоя, не суждение агента; `hits` считается только по
  известным спискам выдачи (словарь без списка → NULL, а не 0).
- `ab_audit.py` — гейт ФИКСТУРЫ сравнительного прогона (каталог с
  `measure.jsonl`), а не отдельная проверка доктрины; в выпуск входит через
  тест `core`. Отдельной проверки в `Invoke-ProjectDoctrine.ps1` нет.
- Окна `--since-ts`/`--until-ts` добавлены в API сводки (`Telemetry.summary`)
  и в гейт; аргументов CLI у команды `usage` они не получили (поверхность
  команд не менялась).
- Строки `usage_call`, записанные до 0.33.0, полей A/B v2 не имеют — полнота
  считается честно и на старом журнале будет ниже порога.
