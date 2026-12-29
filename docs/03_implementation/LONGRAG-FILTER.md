# Пост-фильтрация абзацев после RRF (LONGRAG-FILTER)

Карточка `longrag-postretrieval-filtering` (6/10), arXiv:2612.39410
(E-LongRAG). Замер: `tools/measure_postretrieval_filter.py`, отчёт
`.work/bench-longrag-postretrieval-filtering-2026-12-29.json`; тест
`tests/test_postretrieval_filter.py` (17 проверок, CORE).

## Что сравнивалось

На `bench/eval_docs.yaml` (6 документных вопросов, limit=10, mode=auto):
- `none` — без фильтра (`evidence_share=0`);
- `share_0.5` — текущий порог доказательства `evidence_share=0.5`;
- `cross_encoder` — абзацная пост-фильтрация cross-encoder
  `cross-encoder/ms-marco-MiniLM-L-6-v2` (22M): абзацы пассажа оцениваются
  попарно с вопросом, порог адаптивный τ(q)=max(τ_min, μ_s−α·σ_s)
  (α=0.5, τ_min=0), косинусная дедупликация абзацев (порог 0.9, косинус по
  мешку слов), хит остаётся, если хотя бы один абзац прошёл порог, порядок —
  по лучшему баллу абзаца; `_para` — склеенные оставленные абзацы.

## Результат (rev-2290, 29.12.2026, модель доступна локально)

| Вариант | recall@5 | хитов (сред.) | промпт, символов | задержка, мс |
|---|---|---|---|---|
| без фильтра | 0.8333 | 15.5 | 28695.8 | 878.3 |
| `evidence_share=0.5` | 0.8333 | 11.67 | 24085.5 | 544.9 |
| cross-encoder + τ + дедуп | 0.3333 | 14.67 | 13180.3 | 393.5 |

По вопросам: cross-encoder поднял `doc-facts-erase` (12 → 3), но уронил
`doc-outline-passages` (2 → 13), `doc-ab-journal-fields` (1 → 6),
`doc-facts-supersede` (3 → 9), `doc-contract-pin` (3 → 10); `share_0.5`
ранги сохранил, сократив промпт на 16%.

## Вывод

**Не подтвердилось как улучшение по умолчанию.** Абзацный cross-encoder с
адаптивным порогом τ_min=0 сокращает промпт на 54% (28.7k → 13.2k символов)
и задержку в 2.2 раза, но recall@5 падает с 0.833 до 0.333: порог пропускает
много абзацев, а ранжирование по лучшему абзацу поднимает длинные документы
выше эталона. Текущий `evidence_share=0.5` сохраняет recall и сокращает
промпт на 16% — оставлен как есть. Канал не включается, `src/` не менялся.

## Границы

- 6 документных вопросов, одна ревизия; cross-encoder — MiniLM-L-6-v2
  (22M, скачан локально), α=0.5, τ_min=0, дедуп 0.9 — подобраны по статье,
  не оптимизировались.
- Часть задержки — `op_search` целиком (включая поиск), а не только фильтр.

## Файлы

- `tools/measure_postretrieval_filter.py` — стенд (`oneoff_shipped_now` +1).
- `tests/test_postretrieval_filter.py` — 17 проверок, CORE.
- `.work/bench-longrag-postretrieval-filtering-2026-12-29.json` — отчёт.
- `community/CHANGELOG.md`, `community/CHANGELOG.ru.md` — `[Unreleased]`;
  вики-заготовка `.work/wiki/100-Longrag-Filter.md`.
