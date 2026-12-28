# Дрейф индекса и сборки эмбеддера: проба и паспорт сборки

Идея `embedding-drift-probe`, важность 9/10 (издание enterprise, возможность
`embedding-drift`, операция `embedding_drift`). Модуль
`src/ragraf/embeddrift.py`; проверка `tests/test_embedding_drift.py` (33
свойства).

## Зачем

Индекс хранит векторы, посчитанные прошлой сборкой модели: тот же ONNX-артефакт,
другой pooling, другой backend — размерность та же, поиск «что-то находит», а
ответы тихо хуже. Прежний `Embedder` проверял размерность и наличие модели, но
не сборку, не pooling и не дрейф векторов (`src/ragraf/embeddings.py`).

Ориентиры из статьи Habr 1125458 / arXiv:2511.13057: норма > 0.9998; сборка
llama.cpp сдвигает косинус до ~0.9993; неверный pooling / `[D]` даёт 0.95–0.99.
Порог пробы — данные: `embeddrift.DRIFT_THRESHOLD = 0.999`, переопределяется
параметром `threshold`.

## Что делает `embedding_drift`

1. Детерминированная выборка чанков активной ревизии с сохранённым вектором:
   `rev_id`, модель, `sample` (1..200, умолчание 50), `seed`. Тот же
   `(rev, model, sample, seed)` даёт ту же выборку (порядок — сортировка по
   `chunk_id` до `random.Random(seed).sample`).
2. Пересчёт текста, который реально кодировался: `vec_embed_text`
   (`semkey.embedding_key` — у символа смысловой ключ, а не тело). У прежнего
   индекса таблицы нет: для не-символов берётся `chunk_text` (там текст и
   кодировался), символы без ключа **пропускаются** (`skipped_no_key`) —
   подмена тела ключом дала бы ложный дрейф.
3. Косинус против сохранённого вектора из `vec_chunk` (float32 little-endian);
   чужая размерность даёт 0 и видна в `dim_stored` / `dim_fresh`.
4. Вердикт: `ok` (минимум ≥ порога), `drift` (минимум ниже порога, векторный
   слой помечен `degraded`, нужна переиндексация), `empty` (нет чанков / нет
   сохранённого текста эмбеддинга), `unavailable` (модель не отдала векторы).

Ответ: `verdict`, `min_cosine`, `mean_cosine`, `threshold`, `sampled`,
`probed`, `skipped_no_key`, `key_sources`, `items[]` (chunk_id, path, cosine,
dim_stored, dim_fresh).

## Паспорт сборки

`embeddrift.fingerprint(cfg, embedder)` пишет в `control.sqlite.meta` (ключи
`embedding_manifest`, `embedding_probe`):

| Поле | Что означает |
|---|---|
| `model` | имя модели из конфигурации |
| `model_version` | короткий SHA-256 артефакта; проставляется в `vec_meta.model_version` для своей ревизии (раньше колонка была NULL) |
| `artifact_sha256` | SHA-256 файлов модели в кэше fastembed (относительные пути + содержимое; `artifact_found=false` — модели в кэше нет) |
| `pooling` | `mean` (fastembed ONNX делает mean pooling по маске внимания и L2-нормировку) |
| `normalized` | `true` |
| `role_prefixes` | `false` — роль-меток `[Q]`/`[D]` текущая модель не использует |
| `window_chars` | 4000 — окно входа (`embeddings.truncate_for_embedding`) |
| `backend` | `onnx-cpu` / `torch-gpu` / `не выбран` (из `Embedder.compute_status`) |

В `index_status` добавлен блок `embedding` (живая часть снимка, обновляется в
`_status_live_refresh`): `manifest`, `probe`, `probe_fresh`, `vector_state` =
`ok` / `degraded` / `stale` (проба другой ревизии) / `unknown`.

## Хранение кодированного текста

`vec_embed_text(chunk_id PRIMARY KEY, text)` — таблица добавлена в
`store.LEXVEC_DDL_CHUNK_TEXT`; `lexvec.add_chunks` пишет туда
`semkey.embedding_key(chunk)`. Идентификатор чанка адресует содержимое, поэтому
ключ — `chunk_id`. Проба после переиндексации считает и символы.

## Длинный запрос

`op_search` добавляет в `limits` пометку, если текст векторного запроса длиннее
окна 4000 символов: «модель видит только начало, хвост запроса в вектор не
входит». Молчаливой обрезки в поиске нет (обрезка в индексном пути —
`truncate_for_embedding` — осталась прежней).

## Проверки и границы

```powershell
python tests\test_embedding_drift.py      # 33 свойства
python tools\check_all.py --group core    # test_embedding_drift.py в CORE
```

Приманки теста: чужая сборка (косинус 0 → drift), чужая размерность, прежний
индекс без `vec_embed_text` (символ пропущен, ложного drift нет), чужая
ревизия, битый JSON в meta, нулевой вектор, разная длина.

Границы: проба читает `control.sqlite` и `lexvec.sqlite`; переиндексацию не
запускает и векторов не удаляет. Паспорт строится и без эмбеддера
(`artifact_found=false`, `backend` пуст). Сравнение с лидербордом GraphRAG-Bench
не входит: это внутренняя проба дрейфа.
