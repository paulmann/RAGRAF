# Память фактов: append-only, superseded и счёт N наблюдений

Идея `memory-append-only-superseded-n` (7/10, очередь идей 14j, 11.12.2026).
Правило, переписанное трижды с флипом между верным и неверным, лечится
append-only + superseded: не переписывать на месте, каждая правка — новая
ревизия, спор становится видимым. Сверхобобщённый урок — это
stated-vs-derived: правило из одного прогона обязано нести **N** и храниться
как «одно наблюдение»; **N=1 — гипотеза, не закон**; ревизия и N обязаны
пережить уплотнение контекста (историю).

В RAGRAF (память фактов, возможность `memory-facts`, Pro) append-only и
superseded уже были: `fact_history`, `fact_replace`/`fact_supersede` с
`superseded_by`, версии. Не хватало счёта N — числа независимых наблюдений
утверждения. Он добавлен.

## Что добавлено

- Колонка `observations INTEGER NOT NULL DEFAULT 1` в `fact` и `fact_history`
  (`src/ragraf/facts.py`, догоняющая ALTER-миграция — старые факты получают
  N=1, старые строки не переписываются).
- Append-only журнал наблюдений `fact_observation(obs_id, fact_id, version,
  observation, source_kind, source_ref, stated_at, author, note, observed_at)` —
  строка на каждое наблюдение с его провенансом; только INSERT (строки не
  правятся; удаляет их лишь полное стирание факта `fact_erase`). Миграция
  дописывает старому факту первым наблюдением из его провенанса.
- Операция **`fact_observe`** (`FactStore.observe`, `Facade.op_fact_observe`,
  CLI `query fact_observe --fact-id …`, MCP `ragraf_fact_observe`):
  - подтверждает **активное** утверждение: значение то же, версия v → v+1,
    N → N+1; в транзакции прежняя версия уходит в `fact_history` со своим N
    (action=`observed`, `superseded_by=f"{id}:v{v+1}"`), новое наблюдение
    пишется строкой в `fact_observation`, провенанс активной строки —
    последнего наблюдения, `updated_at` — момент наблюдения;
  - провенанс наблюдения проверяется теми же правилами вида источника
    (`_check_provenance`): `stated`/`document` требуют `source_ref`, `system`
    — только служебный namespace, пустой вид → `legacy` с названным
    предупреждением; правила достоверности (`derived` не выше 0.7, `>= 0.8`
    требует stated/document) относятся к утверждению и наблюдением не
    меняются;
  - `expected_version` — предусловие (CAS, как у `fact_replace`): факт
    изменился после чтения → `version_conflict` с текущей версией; версия, N
    и журнал не меняются;
  - срок жизни (TTL) наблюдение **не продлевает** и истёкший факт не
    воскрешает (N растёт, `expires_at` тот же, `expired` остаётся true);
  - значение наблюдением не меняется: смена значения — `fact_replace` /
    `fact_supersede`, и новое утверждение начинается с N=1 (прежние версии в
    истории несут свои N).
- Вид утверждения по N — `observation_strength(n)`:
  `observations` (N), `strength` = `single_observation` при N=1 (иначе
  `multiple_observations`), `observation_note` = «одно наблюдение (N=1 —
  гипотеза, не закон)» / «подтверждено наблюдениями: N». Поля приходят в
  `fact_store`, `fact_observe`, `fact_replace`, `fact_supersede`, в
  `fact_recall`, `fact_asof`, `fact_timeline` (у каждого факта/версии) и в
  `fact_history` (у каждой версии — её N; плюс `observations` активной
  версии, `observation_rows` — число строк журнала).
- `fact_export` отдаёт `observation_log` (строки журнала) и
  `total_observations`; `fact_erase` удаляет строки журнала вместе с фактом.

## Границы и честность

- N — число подтверждений утверждения, а не «достоверность»: `confidence`
  остаётся своей, `derived` с N=1 — гипотеза одного наблюдения
  (`strength=single_observation`), с N≥2 — подтверждённое наблюдениями.
- Наблюдение не меняет значение и не разрешает противоречие: для нового
  значения нужна замена с причиной (правила `fact-supersession` прежние).
- Журнал наблюдений хранит провенанс наблюдения (вид, ссылка, автор, время),
  но не значение факта — значение уже в `fact`, секреты в журнал не дублируются.
- Append-only обеспечивается кодом (как и у `fact_history`): методов правки и
  удаления строк нет; `erase` — осознанное стирание по праву на забвение.
- N старого факта после миграции — 1 (одно наблюдение): раньше счётчика не
  было, и вешать на него больше было бы вымыслом.

## Издание и поверхность

`memory-facts` — возможность Pro; `fact_observe` входит в неё (гейт
`_feature_module(..., "facts", "memory-facts")`): на Community — `EditionRefusal`
с названием возможности, как у остальных операций памяти. Новая операция и
инструмент: 120 операций фасада, 127 инструментов MCP, 28 подкоманд, 34
возможности; отпечаток поверхности `67323cb169ae` (`surface_gen --write`).
Пины контрактов `fact_observe` и `ragraf_fact_observe` подтверждены владельцем
(`contract_pin_approve --all-ops` и отдельно `--contract-kind tool`).

## Проверки

`tests/test_fact_observations.py` — 49 свойств (в группе core): N=1 у нового
факта и «одно наблюдение — гипотеза»; наблюдение → v2/N2 и история со своим N
и `superseded_by`; повторное наблюдение → N3; append-only (строки истории не
переписаны, их число растёт); CAS → `version_conflict` без изменений; замена
сбрасывает N в 1, история хранит N каждой версии (1, 2, 3), наблюдение после
замены подтверждает новое значение; отказы `fact_not_found`, `fact_gone`,
`provenance_required`, `legacy` с предупреждением; `derived` N=1 гипотеза →
N=2 подтверждено; `recall`/`history`/`export` несут N, `erase` чистит журнал;
TTL не продлевается; миграция старой базы (колонки, N=1, первое наблюдение из
провенанса); фасад на временном корпусе (`fact_store` → `fact_observe` →
`fact_recall`/`fact_history`), отказ `fact_not_found` — `found=false` с кодом,
Community — `EditionRefusal`; CLI `query fact_observe` (версия 3, N=3) и схема
MCP `ragraf_fact_observe`. Прежние наборы слоя фактов: `test_facts` 37/0,
`test_fact_supersession` 40/0, `test_fact_provenance` 21/0, `test_fact_temporal`
31/0, `test_fact_export_erase` 37/0, `test_fact_ttl_classes` 19/0,
`test_fact_cas` 23/0, `test_fact_recall_ranking` 41/0.
