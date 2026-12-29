# Временное направление в выдаче фактов (TEMPORAL-DIRECTION)

Карточка `temporal-direction-rerank` (6/10), arXiv:2612.30091
(MemReranker-4B / date-swap). Замер: `tools/measure_temporal_direction.py`,
отчёт `.work/bench-temporal-direction-2026-12-29.json`; тест
`tests/test_temporal_direction.py` (12 проверок, CORE), без сети и модели.

## Что проверялось

Date-swap тест на слое фактов (песочница `FactStore` в памяти, живое
состояние не трогается): факт v1 @t0 заменяется фактом v2 @t1, затем
проверяются вопросы «как сейчас» (`recall`), «как было на момент t0/t1»
(`asof`), «что было раньше» (`history`/`timeline`), и подмена даты
(`asof(t1−1)` — снова прежняя версия).

## Результат (7/7, rev-2290)

| Проверка | Получено | Ожидалось |
|---|---|---|
| `recall(now)` | `['2.0']` | `['2.0']` |
| `asof(t0+1)` | `['1.0']` | `['1.0']` |
| `asof(t1+1)` | `['2.0']` | `['2.0']` |
| `asof(t1−1)` (swap) | `['1.0']` | `['1.0']` |
| `history` | `['1.0']`, `superseded_by → v2` | то же |
| `history.active_version` | `2` | `2` |
| `timeline` | `['1.0', '2.0']` | то же |

## Вывод

Направление времени в слое фактов различается: `recall` отдаёт только
актуальную версию, `asof` переключает версию по дате, `history`/`timeline`
дают обе версии и ссылку преемника. Date-swap проходит 7/7: подмена даты
переключает ответ в нужную сторону. В реранкер признак времени не
добавлялся — реранкера нет, а факты уже датированы; по умолчанию ничего не
включено, `src/` не менялся.

## Границы

- Проверка на слое фактов (песочница), не на LongMemEval и не на реранкере;
  страница-реранкер (MemReranker-4B) не в RAGRAF.

## Файлы

- `tools/measure_temporal_direction.py` (`oneoff_shipped_now` +1).
- `tests/test_temporal_direction.py` — 12 проверок, CORE.
- `.work/bench-temporal-direction-2026-12-29.json` — отчёт.
- `community/CHANGELOG.md`, `community/CHANGELOG.ru.md` — `[Unreleased]`;
  вики-заготовка `.work/wiki/102-Temporal-Direction.md`.
