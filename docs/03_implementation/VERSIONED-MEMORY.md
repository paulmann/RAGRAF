# Версионированная память: старый идентификатор → преемник (VERSIONED-MEMORY)

Карточка `versioned-memory-superseded` (6/10), arXiv:2612.30884.
Замер: `tools/measure_versioned_memory.py`, отчёт
`.work/bench-versioned-memory-2026-12-29.json`; тест
`tests/test_versioned_memory.py` (11 проверок, CORE).

## Что проверялось

Песочница слоя фактов (`FactStore`, в памяти): факт `account:42 plan=free`
@t0 заменён на `plan=pro` @t1. Проверяется сценарий «старый идентификатор»:
старый `fact_id` поднимает текущую версию, в ответе есть ссылка на
преемника (`superseded_by → v2`), старая версия остаётся доступной на t0,
`recall` по предмету отдаёт только текущую запись, ребро `supersedes`
связывает версии.

## Результат (rev-2290, 6/6)

| Проверка | Получено | Ожидалось |
|---|---|---|
| `old_id_raises_current` | `pro` | `pro` |
| `predecessor_link` | `…:v2` | `v2` |
| `active_version` | `2` | `2` |
| `old_version_still_accessible` | `free` | `free` |
| `recall_current_only` | `['pro']` | `['pro']` |
| `supersede_edge` | `['supersedes']` | `supersedes` |

## Вывод

Сценарий «старый идентификатор» работает: старый факт поднимает текущую
версию и ссылку на преемника, старая версия остаётся доступной на t0,
`recall` не отдаёт устаревшее. По умолчанию ничего не включено, `src/` не
менялся. (В статье A/B — 11.4% → 2.3% устаревших ответов; здесь проверен
механизм, не A/B-эксперимент.)

## Файлы

- `tools/measure_versioned_memory.py` (`oneoff_shipped_now` +1).
- `tests/test_versioned_memory.py` — 11 проверок, CORE.
- `.work/bench-versioned-memory-2026-12-29.json` — отчёт.
- `community/CHANGELOG.md`, `community/CHANGELOG.ru.md` — `[Unreleased]`;
  вики-заготовка `.work/wiki/103-Versioned-Memory.md`.
