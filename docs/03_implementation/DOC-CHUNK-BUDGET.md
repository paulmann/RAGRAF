# Бюджет документного чанка против vector_partial (1200 → 950 → 800)

Идея `doc-chunk-vector-budget`, важность 8/10. Модуль `src/ragraf/docbudget.py`;
инструмент `tools/measure_doc_chunk_budget.py`; проверка
`tests/test_doc_chunk_budget.py` (14 свойств); замер
`.work/bench-doc-chunk-vector-budget-2026-12-27.json`.

## Вопрос

`docchunk.BUDGETS` держит у видов узлов максимум 1200 «токенов» (~5040 символов
при `CHARS_PER_TOKEN=4.2`), а предел входа эмбеддера — 4000 символов
(`EMBED_MAX_CHARS`): чанк длиннее уходит в модель обрезанным (`vector_partial`).
Сравниваются общие максимумы 1200 / 950 / 800.

## Замер 27.12.2026 (активная ревизия rev-2193)

Живой индекс (`document_chunk`): **5936 чанков, `vector_partial` 9 (0.15 %)**,
суммарно 4 089 955 символов. Все 9 partial: `record` (2) и `section` (7),
например `docs/skills/ragraf-core/VARIANTS.json` (8248 и 6999 символов),
`community/EULA.md` и его копии `plugin/`, `plugin-cli/` (5896), разделы
`EDITIONS-PRO.md` (5169, 4277), `INTEGRATION.md` (4369), `README.de.md` (4268).

Пересборка чанков из сохранённых узлов (`document_node`, 319 документов из 328)
через `docchunk.chunk_nodes` для трёх вариантов общего максимума:

| вариант | чанков | vector_partial | доля | chars | max_chunk_chars |
|---|---:|---:|---:|---:|---:|
| 1200 | 17383 | 36 | 0.21 % | 3 979 034 | 5040 |
| 950 | 17396 | 0 | 0.00 % | 3 979 022 | 3990 |
| 800 | 17410 | 0 | 0.00 % | 3 979 012 | 3360 |

Выводы:

- узловой путь: снижение максимума 1200 → 950 убирает `vector_partial` целиком
  (36 → 0) ценой +13 чанков (+0.07 %); 800 эффекта не добавляет (partial уже 0)
  и даёт ещё +14 чанков к 950;
- живой индекс уже почти здоров: 0.15 % partial; остаточные 9 — это
  outline-чанки Markdown/JSON и крупные записи (`record`), которые
  `docchunk._document_outline_chunks` строит по МИНИМУМУ бюджета секции
  (`BUDGETS["section"][0] = 500` → 2100 символов), поэтому смена максимума
  1200 → 950 их не трогает;
- `chunk_nodes` не воспроизводит outline-чанки: пересборка из узлов даёт 17383
  чанка против 5936 в БД (`db_match=false`) — сравнение вариантов относится к
  узловому пути; для outline-документов нужен отдельный замер.

## Что сделано

- `src/ragraf/docbudget.py`: `budgets(max_tokens)` (контекстный менеджер,
  восстанавливает `docchunk.BUDGETS`/`DEFAULT_BUDGET` в `finally`),
  `summarize(chunks)` (chunks, vector_partial, доля, chars, vector_chars,
  max_chunk_chars, by_kind), `rechunk(nodes_by_doc)`, `compare_variants`.
- `tools/measure_doc_chunk_budget.py` — замер на активной ревизии, JSON-отчёт
  (`--out`); объявлен в `tools/release/manifest.toml` (`oneoff_shipped_now`
  365 → 366).
- `tests/test_doc_chunk_budget.py` — 14 свойств (сводка, пустой список,
  контекст бюджетов и его восстановление при исключении, варианты).
- Решение о смене бюджета (1200 → 950) не принималось: это данные для решения
  владельца; числа выше — основание.
