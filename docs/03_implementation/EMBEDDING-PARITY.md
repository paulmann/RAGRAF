# Паритет бэкендов эмбеддера: отпечаток в vec_meta и гейт смешения

> Идея `embedding-backend-parity` (8/10, Enterprise — инфраструктура
> эмбеддера; 17.12.2026; 28.12.2026). Код: `src/ragraf/compute.py`
> (отпечаток, метрики, таблица и правило), `src/ragraf/embeddings.py`
> (`last_backend_fingerprint`, `backend_fingerprint`), `src/ragraf/store.py`
> (`vec_meta.backend`), `src/ragraf/lexvec.py` (миграция, запись backend,
> `vec_backends`), `src/ragraf/indexer.py` (гейт индексации),
> `src/ragraf/facade.py` (`_vector_after_embed` в search/doc_search/
> doc_search_levels); инструмент `tools/bench_embedding_parity.py`
> (`bench_`, разовый, `oneoff_shipped_now` 368); проверка
> `tests/test_embedding_parity.py` (43 свойства). Поверхность не менялась этим прогоном:
> 125 операций, 132 инструмента, 28 подкоманд, 37 возможностей, отпечаток
> `0771cf6f8ed4` (числа — состояние дерева на 28.12.2026; `surface_gen --check` чист).

## Зачем

Одна модель и одни тексты на разных вычислителях (ONNX CPU, torch CPU,
CUDA) должны давать практически одинаковые векторы. Заявленная близость
0.999997 не проверялась при старте: после смены сборки библиотеки или
кванта бэкенды могут разойтись, и индекс с запросами окажутся в разных
геометриях — поиск тихо ухудшится. `vec_meta` не хранил, каким бэкендом
собран вектор, и смешение происходило молча.

## Правило

- **Отпечаток бэкенда** — `compute.backend_fingerprint(kind, device)`:
  `onnx|device=cpu|onnxruntime=1.30.0`,
  `torch|device=cuda:0|torch=2.11.0+cu128|cuda=12.8|gpu=NVIDIA GeForce RTX 5080`
  (детерминирован: версии библиотек/устройство; модель хранится отдельно в
  `vec_meta.model`). `Embedder.last_backend_fingerprint` ставится на каждом
  `embed()`: ONNX-путь → `onnx|…`, torch-путь → `torch|device=…|…`.
- **vec_meta.backend** (`store.py` DDL + догоняющая миграция
  `LexVecStore._migrate_doc_role`): новые векторы получают отпечаток
  бэкенда, копии (перенос по text_hash без чтения блоба) — отпечаток
  источника, переиспользованные — прежний отпечаток того же chunk_id;
  у старых строк NULL («не записывалось»). `LexVecStore.vec_backends(rev)`
  → `{отпечаток: строк}`.
- **Паритет двух бэкендов** — `compute.parity_compare(vecs_a, vecs_b)`:
  минимальный косинус по одним текстам (`min_cosine`), максимальная |Δ|
  координат (`max_abs_diff`), число текстов с другим ближайшим соседом
  (`top1_mismatch`) и другим множеством top-6 (`top6_mismatch`).
  `PARITY_MIN_COSINE = 0.999`.
- **Таблица подтверждённых пар** `embedding_parity(a_backend, b_backend,
  model, min_cosine, max_abs_diff, top1_mismatch, top6_mismatch, texts,
  created_at)` в `control.sqlite` (пара ключей упорядочена; в corpus_hash
  и digest качества не входит). Пишет её `tools/bench_embedding_parity.py
  --record`.
- **Гейт смешения** — `compute.parity_allows(query_fp, index_fps, records)`:
  индекс без отпечатков (старые векторы NULL) — можно; у индекса один
  бэкенд и он совпал — можно; иначе у КАЖДОГО бэкенда индекса должна быть
  запись паритета с отпечатком запроса не ниже порога — тогда можно с
  примечанием «паритет подтверждён (… min_cosine=…)»; иначе — нельзя с
  причиной и подсказкой про инструмент.
  * **Запрос** (`Facade._vector_after_embed` в `op_search`,
    `op_doc_search_levels`, `op_doc_search`): отказ → вектор не применяется,
    в `limits` причина «вектор не применён: бэкенд запроса … не совпадает с
    индексом …, паритет бэкендов не подтверждён»; лексический канал работает
    как раньше.
  * **Индексация** (`indexer._build_lexvec`): перед кодированием новых
    векторов — проверка против бэкендов предыдущей ревизии; отказ → новые
    векторы не создаются, причина в `report.notes` («… — новые векторы не
    создавались»); сама индексация не падает.

## Замер (28.12.2026, `tools/bench_embedding_parity.py --texts 12 --record`)

Модель `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, 12
текстов (детерминированно из `vec_embed_text` активной ревизии); `.venv`:
onnxruntime 1.30.0, torch 2.11.0+cu128, sentence-transformers 6.3.0
(установлен с `huggingface_hub<2`), RTX 5080.

| бэкенд | мс/текст | память | отпечаток |
|---|---:|---:|---|
| ONNX CPU | 7.81 | RSS 684 МБ | `onnx\|device=cpu\|onnxruntime=1.30.0` |
| torch CPU | 8.40 | RSS 2129 МБ | `torch\|device=cpu\|torch=2.11.0+cu128` |
| torch CUDA:0 | 45.6 | RSS 3043 МБ (VRAM отдельно) | `torch\|device=cuda:0\|torch=2.11.0+cu128\|cuda=12.8\|gpu=…` |
| llama.cpp/Vulkan | — | — | нет: бэкенда llama.cpp/Vulkan в RAGRAF нет |

Пары: ONNX↔torch CPU `min_cos=0.999997`, `max_diff=0.001533`, top1=0,
top6=0; ONNX↔CUDA `min_cos=0.999997`, `max_diff=0.001532`, top1=0, top6=0;
torch CPU↔CUDA `min_cos=1.0`, `max_diff=1e-06`, top1=0, top6=0 — все три
ПАРИТЕТ (порог 0.999). Записи пар — в `embedding_parity` живого
control.sqlite.

`tests/test_embedding_parity.py` — 43/43: отпечаток детерминирован и
различает onnx/torch/cpu/cuda; `parity_compare` (одинаковые → cos=1/diff=0,
малое возмущение, перестановка соседей на кольце 8 векторов → top1/top6
mismatch, пустой вход → причина); таблица (порядок пары не важен, повторная
запись обновляет); `parity_allows` (NULL-индекс, совпадение, без записи,
0.9995 выше порога, 0.997 ниже, часть бэкендов без паритета); миграция
`vec_meta.backend`; сквозной: индексация с векторами пишет onnx-отпечаток;
подмена бэкенда ревизии на чужой → в `op_search` причина отказа вектора,
лексикий/гибридный поиск находит; запись 0.9995 → «паритет подтверждён»;
ниже порога → снова отказ; гейт индексации: чужая предыдущая ревизия без
паритета → новые векторы не создаются, причина в notes; с записью паритета
создаются.

## Обновление 31.12.2026: GGUF/Vulkan

В `.venv` установлено Vulkan-колесо `llama-cpp-python` 0.3.38 и появился
GGUF-бэкенд RAGRAF; `tools/bench_embedding_parity.py` получил
`--gguf-gpu-layers` (по умолчанию 99 при GPU-сборке) и запускает один
GGUF-backend за процесс. Замер `--texts 12` на rev-2316:

| бэкенд | мс/текст | RSS | отпечаток |
|---|---:|---:|---|
| `gguf-vulkan` (RTX 5080) | 89.6 | 2908.1 МБ | `gguf\|device=vulkan\|llama_cpp=0.3.38\|manifest=110a41835919d81e` |
| ONNX CPU | 7.44 | 686.4 МБ | `onnx\|device=cpu\|onnxruntime=1.30.0` |
| torch CPU | 7.7 | 2133.4 МБ | `torch\|device=cpu\|torch=2.11.0+cu128` |
| torch CUDA:0 | 13.92 | 3043.4 МБ | `torch\|device=cuda:0\|torch=2.11.0+cu128\|cuda=12.8\|gpu=…` |

ONNX↔torch CPU и ONNX↔CUDA — `min_cos=0.999997`, top1/top6=0 (паритет);
torch CPU↔CUDA — 1.0 (паритет). **GGUF/Vulkan с ONNX/torch паритет не
прошёл**: `min_cos=0.4855`, `max_abs_diff=1.0529`, top1=3/12, top6=6/12.
Причина видна по текстам: короткие тексты (`vec_embed_text` длиной 19–88
символов) дают косинус 0.98–0.998, а три длинных (1047–2021 символа)
опускают минимум до 0.485 из-за отличий окна/токенизации GGUF от
sentence-transformers. Пары GGUF↔ONNX/torch не записывались
(`parity_ok=False`), поэтому гейт `parity_allows` по-прежнему запрещает
смешивать GGUF-индекс с ONNX/torch-запросом без переиндексации. Отчёт:
`.work/bench-embedding-parity-2026-12-31.json`; `tests/test_embedding_parity.py`
— 43/43 (без изменений).

## Пределы

- GGUF/Vulkan теперь есть в RAGRAF, но паритет с ONNX/torch не подтверждён
  на длинных текстах (см. выше); смешивать индексы без переиндексации нельзя.
  CUDA-сборка llama.cpp не проверялась (нет CUDA toolkit); измерен Vulkan.
- `op_neighbors` (соседние корпуса) векторный бэкенд не проверяет: у соседа
  свой индекс и своя проверка модели; это названо пределом.
- Старые векторы без отпечатка (NULL) считаются совместимыми (иначе первый
  запуск после обновления отключил бы векторный канал на всём индексе);
  полная пересборка записывает отпечатки.
- Порог паритета — минимальный косинус 0.999; top-1/top-6 несовпадения
  записываются и видны в матрице, но порог по ним не задан (0 при паритете).
- `sentence-transformers` не объявлен в pyproject extras — установлен в .venv
  для замера torch/CUDA-бэкендов (torch уже был); без него torch-бэкенды
  названы недоступными с причиной.
