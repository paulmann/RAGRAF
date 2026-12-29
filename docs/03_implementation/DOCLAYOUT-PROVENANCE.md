# Структура документа и провенанс `doc_search` (DOCLAYOUT-PROVENANCE)

Карточка `doclayout-provenance-bench` (6/10), arXiv:2612.38955
(DocLayout-MM-RAG Bench). Замер: `tools/measure_doc_structure.py`, отчёт
`.work/bench-doclayout-provenance-2026-12-29.json`; тест
`tests/test_doc_structure_provenance.py` (16 проверок, CORE), без сети и модели.

## Что проверялось

На документном наборе `bench/eval_docs.yaml` (6 вопросов):
1. **Провенанс хита** `op_doc_search`: разрешается ли `locator` в путь
   (`path:start-end`), есть ли строки, `heading_chain`, `level`,
   `extraction_status`, `version_id`, `reader`.
2. **Recall@3/@5, MRR** по эталонным путям (`sectioneval.evaluate`).
3. **Evidence@5** — дословные фразы-свидетельства эталона в сниппетах
   выданных хитов (порог `sectioneval`, 0.8). Сниппеты взяты с
   `text_width=1600` (дефолт 240 обрезает фразу).

## Результат (rev-2290, 6 вопросов, 30 хитов)

| Провенанс | Хитов |
|---|---|
| `locator` разрешается в путь | 30/30 |
| есть строки `путь:start-end` | 24/30 |
| `heading_chain` есть | 24/30 |
| `level` (структура) есть | 24/30 |
| `extraction_status == ok` | 30/30 |
| `version_id` есть | 30/30 |

Фрагментарные хиты (6/30, без строк) — записи `bench/eval_docs.yaml`
(`kind=record`, `#/questions/N`): структуры разделов у них нет.

| Метрика | Значение |
|---|---|
| recall@3 | 0.6667 |
| recall@5 | 1.0 |
| MRR | 0.4555 |
| Evidence@5 | 1.0 |

По вопросам: `doc-ensure-entry-config` ранг 1 (MRR 1.0), `doc-outline-passages`
и `doc-ab-journal-fields` ранг 2, `doc-facts-supersede` 3,
`doc-facts-erase` и `doc-contract-pin` 5 (MRR 0.2).

## Вывод

Провенанс документального поиска цел: у каждого хита есть путь, locator и
`version_id`; у структурных разделов (24/30) — строки, `heading_chain` и
`level`. Свидетельство-фраза находится в выданных сниппетах для всех 6
вопросов (Evidence@5 1.0), но только при `text_width=1600`: дефолтные 240
символов обрезают фразу — это названо в документе как ограничение подачи
сниппета, а не поиска. Recall@5 1.0, MRR 0.4555: эталон в top-5 у всех
вопросов, но не всегда первым (две записи-эталона и документы-соседи).
Ядро не менялось, по умолчанию ничего не включено.

## Границы

- 6 вопросов, одна ревизия; метрика «границы раздела» — не отдельная BBox-F1,
  а провенанс и Evidence@k по сниппетам.
- Сниппет обрезан `text_width`; полный текст пассажа — через `op_live_read`
  или `text_width`.

## Файлы

- `tools/measure_doc_structure.py` — стенд (`oneoff_shipped_now` +1).
- `tests/test_doc_structure_provenance.py` — 16 проверок, CORE.
- `.work/bench-doclayout-provenance-2026-12-29.json` — отчёт.
- `community/CHANGELOG.md`, `community/CHANGELOG.ru.md` — `[Unreleased]`;
  вики-заготовка `.work/wiki/99-Doclayout-Provenance.md`.
