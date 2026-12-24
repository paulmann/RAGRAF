# Лёгкий профиль корпуса: index.light_profile и смета размера

> Идея `index-light-profile` (5/10; 24.12.2026). Модули:
> `src/ragraf/config.py` (`IndexConfig.light_profile`), `src/ragraf/indexer.py`,
> `src/ragraf/preflight.py` (`_size_estimate`), `src/ragraf/cli.py`
> (`--light` у `index`/`reindex`/`ensure`). Проверка —
> `tests/test_index_light_profile.py` (19 свойств).

## Зачем

Замер A/B MD.Viewer.Windows (23.12.2026): `.ragraf` 153,9 MiB (graph 44,8 +
lexvec 106,35), первичная индексация 25,47 с, переиндексации 7,29–10,53 с на
~300 файлах. Основная часть — векторный слой.

## Что сделано

* **`index.light_profile: true`** (конфиг корпуса, по умолчанию `false`):
  `Indexer._run_locked` отключает векторный слой для ВСЕХ путей индексации
  (index, reindex, ensure, сторож, панель); в `notes` прогона названо «лёгкий
  профиль … поиск идёт по лексике». Альтернатива в CLI: `--light` у `index`,
  `reindex`, `ensure` (то же, что `--no-vectors`).
* **`coverage.vector_layer`** считается по фактически записанным векторам
  (`created + reused`), а не по пустой причине `note`: при light профиле
  метрика 0 и в примечании сказано, что векторы не строились.
* **Смета размера до индексации** — `preflight.scan()["size_estimate"]`:
  `light_mb`, `full_mb`, `light_saves_mb`, `light_profile.how`, `basis` и
  `method`. Это ОЦЕНКА (линейная по `files`/`bytes` от замера), а не
  измерение: база — 244 файла / 2,9 МБ → 45 МиБ (light) и 153,9 МиБ (full).
  (Операция `preflight` — издание pro; в community `scan` доступен как модуль.)
* **Переиспользование векторов** по `semkey.embedding_key` уже есть в
  `_build_lexvec` (`reuse_index`, `created/reused/copied`); light профиль его
  не отменяет для корпусов, где векторы уже лежат.
* **Дубликаты**: `dedupe_enabled`/`dedupe_scope` и базовое исключение
  `artifacts/` (см. `DUPLICATE-PATHS.md`) — копии не размножают чанки.

## Замер на пробном корпусе (MD.Viewer.Windows 1.7.0, 244 файла)

* `.ragraf` без векторного слоя: **71 МиБ** (index 45 МиБ: graph 19,8 +
  lexvec 27,3; cpg 23 МиБ — остаток экспорта; control 0,1; tmp 2,4) — это
  ≤ 80 МиБ против 153,9 МиБ A/B-замера;
* индексация с CPG (joern включён, векторы нет): 30,4 с, из них CPG
  build 17 с + export 3 с; без CPG — остальные ~10 с;
* качество на опорных проверках: лексический `search` находит маркер
  (`step`), `symbol` находит функцию; `index_status.vectors_indexed=0`,
  `vector_available=false` — векторного поиска в этом профиле нет и это
  названо, а не выдано за полный режим. Полный профиль остаётся умолчанием.
