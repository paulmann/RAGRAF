# GGUF-эмбеддер RAGRAF: манифест артефакта, бэкенд llama.cpp и настройки

Идеи `gguf-embedder-manifest` (важность 9/10) и подключение GGUF-эмбеддера;
издание enterprise, возможность `gguf-embedder`, операция `embedder_manifest`.
Модули `src/ragraf/ggufmanifest.py` (контракт и чтение артефакта) и
`src/ragraf/ggufembed.py` (бэкенд llama.cpp, манифест по конфигурации,
отпечаток и общее имя модели). Проверки:
`tests/test_gguf_embedder_manifest.py` (83 свойства) и
`tests/test_gguf_embedder.py` (88 свойств).

## Зачем

Одного имени модели мало: другой квант, другая сборка llama.cpp, другой
pooling или потерянная projection head дают ту же размерность и тихо другие
векторы. Ориентиры (Habr 1122210, 1121328): Q8_0 ≥ 0.9994, смена сборки
сдвигает косинус до ~0.99934, pooling mean с `[D]` даёт 0.95 при top-10
overlap 95.6 % и Recall@10 0.26 против 0.255 — метрики поиска ошибку почти не
видят. Поэтому манифест объявляет всё, от чего зависит вектор,
`compatible()` отказывает смешивать индекс и запрос из разных сборок, а
подключённый бэкенд сверяет объявленное с настоящим `.gguf`-файлом.

## Манифест (schema `ragraf.gguf-embedder-manifest/1`)

Обязательные поля (`ggufmanifest.REQUIRED`):

| Поле | Что означает |
|---|---|
| `schema` | версия контракта; чужая — проблема загрузки |
| `model` | имя модели (непустая строка) |
| `gguf_sha256` | SHA-256 файла GGUF, 64 hex |
| `projection_sha256` | SHA-256 отдельной projection head (или пустого файла, если головы нет) |
| `llama_build` | сборка llama.cpp (коммит/версия, напр. `b12973` или `llama_cpp-0.3.38`) |
| `tokenizer` | имя/версия токенизатора |
| `special_tokens` | непустой список строк |
| `role_labels` | `{"query": "[Q]", "doc": "[D]"}`; `(none)` — метки не добавляются |
| `pooling_query` / `pooling_doc` | `mean` / `none` / `cls` / `last` |
| `projection` | `builtin` / `external` / `none` |
| `window` | окно контекста из артефакта, положительное целое |
| `dim` | размерность, положительное целое (не bool) |
| `quant` | квант (напр. `F16`, `Q8_0`), непустая строка |

`validate()` возвращает список проблем (пустой — годен). `fingerprint()` —
sha256 канонической записи обязательных полей (сортировка ключей, без
пробелов; лишние поля в отпечаток не входят). `sha256_file()` считает SHA-256
файла артефакта.

## Проверка артефакта (пакет `gguf`)

Пакет `gguf` (llama.cpp, на машине 0.19.0) читает метаданные без запуска
модели:

- `runtime()` — что из GGUF-рантайма есть в процессе: `gguf`, `llama_cpp`,
  версии и причина отсутствия; модули не импортируются (только поиск
  спецификации);
- `read_gguf_info(path)` — SHA-256 файла, архитектура (`general.architecture`),
  имя (`general.name`), окно (`<arch>.context_length`), размерность
  (`<arch>.embedding_length`), квант, токенизатор (`tokenizer.ggml.model`),
  special tokens по id (`bos`/`eos`/`unk`/`pad`/`sep`, без повторов). Квант
  берётся из `general.file_type`; если в файле ровно один не-плавающий тип
  тензоров и он расходится с метаданными, побеждает фактический тип
  (`tensor_quants`, `file_type_quant` — у скачанной Q8_0-модели
  `general.file_type` ошибочно указывает Q5_1). Отказ называет причину: файла
  нет, `gguf` не установлен, файл не GGUF, нет архитектуры или
  `embedding_length`; файл после чтения не занят (важно на Windows);
- `draft_from_gguf(path, **overrides)` — черновик манифеста по файлу; поля,
  которых в GGUF нет (сборка llama.cpp, projection head, роль-метки, pooling),
  берутся из `overrides` или остаются пустыми и называются `validate()`;
- `verify_artifact(manifest, gguf_path, projection_path="")` — сверка
  `gguf_sha256`, `dim`, `window`, `quant`, `tokenizer`, `model` и special
  tokens с файлом; отдельный projection head сверяется по `projection_sha256`;
  `external` без файла помечает `projection_sha256` в `unchecked`;
  `artifact_refusal(verdict)` даёт текст отказа с именами полей.

## Совместимость и отказ

`compatible(index_manifest, query_manifest)` сравнивает все поля, кроме
`schema`; результат: `compatible`, `differences[{field, index, query}]`,
`same_fingerprint`, оба отпечатка. `refusal(compat)` даёт текст отказа:
«индекс и запрос собраны разными сборками эмбеддера (расходятся: …) —
смешивание запрещено, переиндексируйте одной сборкой».

## Бэкенд GGUF (llama.cpp / llama-cpp-python)

`src/ragraf/ggufembed.py`:

- `manifest_for_config(cfg)` строит манифест из настроек и настоящего файла:
  SHA-256, квант, dim, окно, токенизатор, special tokens, `llama_build`
  (настройка или версия `llama-cpp-python`), роль-метки (`[Q]`/`[D]` при
  `gguf_role_prefixes=true`, иначе `(none)`), pooling, проекция
  (`none`/`builtin`/`external` + SHA-256 файла). Результат проверяется
  `validate()` и `verify_artifact()`; расхождение размерности с
  `embedding.dim` (384), неверный pooling/проекция, отсутствие файла или
  projection head — `GGUFError` с причиной. Манифест кэшируется в процессе по
  отпечатку файла и настройкам (SHA-256 126-МБ модели не пересчитывается на
  каждый вызов);
- `effective_model_name(cfg)` — имя для `vec_meta`: `base#gguf:{quant}:{fp16}`,
  где `fp16` — первые 16 hex отпечатка манифеста. Смена кванта, сборки,
  pooling, роль-меток, проекции или окна меняет имя и отпечаток бэкенда,
  поэтому ONNX- и GGUF-векторы не переиспользуются друг под другом;
- `GGUFBackend` — ленивая загрузка `llama_cpp.Llama(model_path, embedding=True,
  n_ctx, n_threads, n_gpu_layers, pooling_type, verbose=False)`. Вход перед
  кодированием превращается в токены и обрезается до `n_ctx - 4`
  (`tokenize`/`detokenize`): llama-cpp-python 0.3.38 падает на входе длиннее
  окна, а `n_ctx` меньше 512 (у BERT-модели `context_length=511`) роняет
  нативный gemm — окно выравнивается вверх до кратного 32. Векторы
  L2-нормируются, пустой текст заменяется пробелом; роль-префиксы
  добавляются только при включённой настройке;
- один `GGUFBackend` (и один `Llama`) на процесс: второй `Llama` в том же
  процессе на Windows падает; одинаковые настройки модели делят экземпляр;
- `runtime_info()` — доступность `llama_cpp` (модуль `llama_cpp`,
  распределение `llama-cpp-python`) и `gguf`; без рантайма статус называет
  причину, а `embed()` бросает `EmbeddingUnavailable` — тихой подмены ONNX нет.

На машине проверено (31.12.2026): `gguf` 0.19.0, `llama-cpp-python` 0.3.38 —
**Vulkan-колесо** `llama_cpp_python-0.3.38-py3-none-win_amd64.whl` из релиза
`v0.3.38-vulkan` (`ggml-vulkan.dll` в пакете; SHA-256
`8ff57108f7d4…a065` сверена с релизом), модель
`~/.ragraf/models/gguf/paraphrase-multilingual-MiniLM-L12-118M-v2-Q8_0.gguf`
(132 438 304 байта, architecture `bert`, dim 384, window 511, квант Q8_0,
tokenizer `t5`, special tokens `<s> </s> <unk> <pad>`). GPU-слой проверен
реально: Vulkan0 = NVIDIA GeForce RTX 5080, `offloaded 13/13 layers to GPU`,
`llama_supports_gpu_offload() == True`; вектор 384, норма 1.0. Модель и
рантайм не скачиваются автоматически.

Там же проверена CUDA-сборка (31.12.2026): установлен CUDA Toolkit 13.5.1
(`nvcc` release 13.5, V13.5.79; в `bin\x64` лежат `cublas64_13.dll`,
`cublasLt64_13.dll`, `cudart64_13.dll`), отдельно загружено prebuilt-колесо
`llama_cpp_python-0.3.37-py3-none-win_amd64.whl` из релиза `v0.3.37-cu132`
(в `.venv` не устанавливалось): `ggml_cuda_init` нашёл RTX 5080,
`llama_cpp.Llama(..., n_gpu_layers=99)` выгрузил 13/13 слоёв на CUDA0, а
`Embedder` вернул `gguf-gpu` / `device=cuda`, векторы 384 и норму 1.0.
Рабочее `.venv` остаётся на Vulkan-колесе 0.3.38; CUDA-колесу нужен
`bin\x64` CUDA в PATH (установщик CUDA 13.5 его прописал). Сборка из
исходников через `nvcc` не выполнялась: MSVC `cl` в окружении нет.

## Настройки

Секция `embedding` конфигурации корпуса (и те же ключи в глобальных
умолчаниях `catalog/settings.json`; панель администратора пишет их в
`embedding:` и показывает в разделах «Defaults» / «By development»):

| Ключ | По умолчанию | Что означает |
|---|---|---|
| `gguf_enabled` | `false` | включить GGUF-бэкенд вместо ONNX/torch |
| `gguf_model_path` | `""` | путь к `.gguf`; пусто — `RAGRAF_GGUF_MODEL` или единственный `.gguf` в `~/.ragraf/models/gguf` |
| `gguf_llama_build` | `""` | сборка для манифеста; пусто — версия llama-cpp-python |
| `gguf_pooling` | `mean` | `mean` / `cls` / `last` / `none` |
| `gguf_role_prefixes` | `false` | добавлять `[Q] `/`[D] ` (меняет манифест и векторы) |
| `gguf_projection` | `none` | `none` / `builtin` / `external` |
| `gguf_projection_path` | `""` | файл projection head для `external` (SHA-256 в манифест) |
| `gguf_n_threads` | `0` | потоки CPU; 0 — авто |
| `gguf_n_gpu_layers` | `0` | слоёв на видеокарту; 0 — CPU; >0 на CPU-сборке честно считается CPU с причиной |

В панели администратора (`python tools/ragraf-admin.py`) все ключи эмбеддера —
`use_gpu`, `gpu_min_texts`, `gpu_batch_size` и девять `gguf_*` — собраны в
карточку «GGUF embedder and GPU» на вкладках «Defaults» и «By development».
Кнопка «Auto-detect optimal» вызывает `GET /api/settings/gguf-auto` (только
чтение, без записи): `ggufembed.optimal_settings()` проверяет рантайм,
фактическую сборку (`gpu_runtime()`), CUDA у torch и путь модели, не загружая
llama.cpp; при GPU-сборке предлагает `gguf_n_gpu_layers=99`, включает
`gguf_enabled` только при доступных рантайме и файле, иначе называет причину.
Значения подставляются в форму и сохраняются обычной кнопкой «Save global
settings» / «Save to corpus config».

Чтение: `embedding:<ключ>` → `index:<ключ>` (запись панели старого образца) →
глобальные настройки → умолчание. `config.load` проверяет значения
(`gguf_pooling`, `gguf_projection`) и включает GGUF-поля в `config_hash`, а
также `effective_model_name` — переключение настройки требует переиндексации,
старые векторы не смешиваются с новыми. При `gguf_enabled=false` путь
ONNX/torch не меняется.

## Интеграция

- `Embedder` при `gguf_enabled=true` строит манифест в `__init__` (при ошибке
  сохраняет причину в `gguf_error`, `model_name` = `base#gguf`), `status()`
  проверяет файл и рантайм без загрузки модели, `embed()`/`embed_one()`
  делегируют `GGUFBackend` (роль запроса — у `embed_one`, документа — у
  `embed`), `compute_status()` отдаёт `gguf-cpu`/`gguf-gpu` с причиной,
  `backend_fingerprint()` — `gguf|device=…|llama_cpp=…|manifest=…`;
  `gpu_runtime()`/`effective_device()` определяют фактическую сборку
  (`cpu`/`vulkan`/`cuda`/…): CPU-сборка при `gguf_n_gpu_layers>0` больше не
  выдаётся за `gguf-gpu`, а Vulkan не называется CUDA в отпечатке и статусе;
- индексатор: `vec_meta.model` = `effective_model_name`, `vec_meta.backend` =
  отпечаток GGUF, манифест сохраняется в `control.sqlite.meta`
  (`gguf_manifest`), `reuse_index` ищет по GGUF-имени;
- поиск: `_vector_after_embed` сверяет отпечаток запроса с отпечатками ревизии
  (паритет бэкендов), в `index_status` — `embedding_model` (GGUF-имя) и блок
  `embedding.gguf` (`enabled`, `available`, `error`, `manifest`, `fingerprint`,
  `runtime`);
- дрейф: `embeddrift.fingerprint` добавляет `gguf_fingerprint`, `gguf_quant`,
  `llama_build`, `gguf_window`, `model_version` = первые 16 hex SHA-256 файла;
  проба пересчитывает текст текущим GGUF-бэкендом;
- `embedding_contract` работает через тот же `Embedder`: dimension,
  normalization, determinism, window — зелёные; роль-метки не добавляются по
  умолчанию;
- операция `embedder_manifest` не менялась: `manifest` — JSON-строка или путь,
  пусто — сохранённый манифест; `compatibility` с сохранённым; `save=true`
  сохраняет. Расхождение кванта/сборки даёт отказ в `limits`.

Пример конфигурации:

```yaml
embedding:
  model: sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
  dim: 384
  gguf_enabled: true
  gguf_model_path: ~/.ragraf/models/gguf/paraphrase-multilingual-MiniLM-L12-118M-v2-Q8_0.gguf
  gguf_pooling: mean
  gguf_role_prefixes: false
  gguf_projection: none
  gguf_n_threads: 4
  gguf_n_gpu_layers: 0
```

CLI: `query embedder_manifest --manifest <файл|JSON> [--save]`; MCP:
`ragraf_embedder_manifest`. Настройки — в панели администратора
(`python tools/ragraf-admin.py`) или правкой конфигурации корпуса.

## Проверки и границы

```powershell
python tests\test_gguf_embedder_manifest.py    # 83 свойства: контракт и артефакт
python tests\test_gguf_embedder.py             # 88 свойств: настройки, бэкенд, GPU-метки, автоопределение, e2e
node tools\check_admin_frontend.mjs            # карточка GGUF и автоопределение в панели (нужна запущенная панель)
python tools\check_all.py --group core         # оба теста в CORE
```

Приманки манифеста: нет поля; чужая schema; не-SHA-256; пустой quant; pooling
вне списка; dim ≤ 0 и bool; пустые special_tokens; role_labels без doc;
projection вне списка; не объект; JSON-массив; другой quant/llama_build/
pooling/sha/dim/role_labels — несовместимо. Для артефакта: настоящий мини-GGUF
через `GGUFWriter` — другой quant/dim/window/tokenizer/model/sha/special_tokens/
projection, изменённый файл, мусор, нет `embedding_length`, нет файла, файл не
занят после чтения. Для бэкенда: fake `llama_cpp` — нормализация, роль-метки,
усечение длинного входа, отказ без модели; реальная модель — сквозная
индексация временного корпуса (vec_meta.model/backend, поиск, статус, дрейф,
контракт, `embedder_manifest`, отказ при другом кванте, отключение GGUF не
переиспользует gguf-векторы).

Границы: модель не скачивается автоматически; на машине проверено Vulkan-колесо
llama-cpp-python 0.3.38 (RTX 5080, offload 13/13 слоёв); CUDA-сборка llama.cpp
проверена отдельным prebuilt-колесом 0.3.37-cu132 с CUDA Toolkit 13.5.1
(`nvcc` V13.5.79, offload 13/13 слоёв, `device=cuda`), в `.venv` остаётся
Vulkan 0.3.38; сборка из исходников не выполнялась (нет MSVC `cl`); один `Llama` на процесс;
`window=511` в метаданных модели llama.cpp округляет до 512 (предупреждение в
stderr, не ошибка); у скачанной модели `general.file_type` врёт (Q5_1 при весах
Q8_0) — квант берётся по тензорам; разбор `general.file_type` исправлен
отдельной таблицей llama.cpp (`15 → Q4_K_M`, а не enum `gguf`, дававший
`Q8_K`); `embedder_manifest` по-прежнему не запускает модель, а сверка
артефакта доступна и в модуле, и через интеграцию. Паспорт ONNX-модели —
отдельно, в `embeddrift.fingerprint` (`docs/03_implementation/EMBEDDING-DRIFT.md`).
Паритет GGUF/Vulkan с ONNX/torch измерен в `embedding-backend-parity`:
на длинных текстах (`vec_embed_text`, 12 текстов) `min_cos=0.485`, порог 0.999
не пройден — смешивать бэкенды без переиндексации нельзя.
