# Контракт GGUF/llama.cpp эмбеддера: манифест артефакта и совместимость сборок

Идея `gguf-embedder-manifest`, важность 9/10 (издание enterprise, возможность
`gguf-embedder`, операция `embedder_manifest`). Модуль
`src/ragraf/ggufmanifest.py`; проверка `tests/test_gguf_embedder_manifest.py`
(43 свойства).

## Зачем

Если RAGRAF получит локальный GGUF-эмбеддер через llama.cpp / llama-server,
одного имени модели мало: другой квант, другая сборка llama.cpp, другой
pooling или потерянная projection head дают ту же размерность и тихо другие
векторы. Ориентиры (Habr 1122210, 1121328): Q8_0 ≥ 0.9994, смена сборки
сдвигает косинус до ~0.99934, pooling mean с `[D]` даёт 0.95 при top-10
overlap 95.6 % и Recall@10 0.26 против 0.255 — метрики поиска ошибку почти не
видят. Поэтому манифест объявляет всё, от чего зависит вектор, а
`compatible()` отказывает смешивать индекс и запрос из разных сборок.

## Манифест (schema `ragraf.gguf-embedder-manifest/1`)

Обязательные поля (`ggufmanifest.REQUIRED`):

| Поле | Что означает |
|---|---|
| `schema` | версия контракта; чужая — проблема загрузки |
| `model` | имя модели (непустая строка) |
| `gguf_sha256` | SHA-256 файла GGUF, 64 hex |
| `projection_sha256` | SHA-256 отдельной projection head, 64 hex |
| `llama_build` | сборка llama.cpp (коммит или версия, напр. `b12973`) |
| `tokenizer` | имя/версия токенизатора |
| `special_tokens` | непустой список строк |
| `role_labels` | `{"query": "[Q]", "doc": "[D]"}` — непустые обе метки |
| `pooling_query` / `pooling_doc` | `mean` / `none` / `cls` / `last` |
| `projection` | `builtin` / `external` / `none` |
| `window` | окно контекста, положительное целое |
| `dim` | размерность, положительное целое (не bool) |
| `quant` | квант (напр. `F16`, `Q8_0`), непустая строка |

`validate()` возвращает список проблем (пустой — годен). `fingerprint()` —
sha256 канонической записи обязательных полей (сортировка ключей, без
пробелов; лишние поля в отпечаток не входят). `sha256_file()` считает SHA-256
файла артефакта.

## Совместимость и отказ

`compatible(index_manifest, query_manifest)` сравнивает все поля, кроме
`schema`; результат: `compatible`, `differences[{field, index, query}]`,
`same_fingerprint`, оба отпечатка. `refusal(compat)` даёт текст отказа:
«индекс и запрос собраны разными сборками эмбеддера (расходятся: …) —
смешивание запрещено, переиндексируйте одной сборкой».

## Операция `embedder_manifest`

- `manifest` — JSON-строка или путь к файлу; пусто — читается сохранённый в
  `control.sqlite.meta` (`gguf_manifest`).
- Валидный манифест получает `fingerprint`; с сохранённым сравнивается
  `compatibility` (расхождение даёт отказ в `limits`); `save=true` сохраняет.
- Ответ: `manifest`, `fingerprint`, `valid`, `problems`, `stored_fingerprint`,
  `compatibility`, `saved`. CLI: `query embedder_manifest --manifest <файл|JSON>
  [--save]`; MCP: `ragraf_embedder_manifest`.

## Проверки и границы

```powershell
python tests\test_gguf_embedder_manifest.py    # 43 свойства
python tools\check_all.py --group core         # тест в CORE
```

Приманки: нет поля; чужая schema; не-SHA-256; пустой quant; pooling вне
списка; dim ≤ 0 и bool; пустые special_tokens; role_labels без doc;
projection вне списка; не объект; JSON-массив; другой quant/llama_build/
pooling/sha/dim/role_labels — несовместимо.

Границы: модуль — чистый контракт: файлов не читает, модель не запускает,
векторов не считает; сам GGUF-эмбеддер в RAGRAF пока не подключён —
контракт готов к подключению. Паспорт ONNX-модели — отдельно, в
`embeddrift.fingerprint` (`docs/03_implementation/EMBEDDING-DRIFT.md`).
