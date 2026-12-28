# Контракт вывода эмбеддера: pooling, роль-метки, окно, нормализация, эталон

Идея `embedding-pooling-contract`, важность 8/10 (издание enterprise,
возможность `embedding-contract`, операция `embedding_contract`). Модуль
`src/ragraf/embedcontract.py`; проверка `tests/test_embedding_contract.py`
(18 свойств).

## Зачем

Документный слой и поиск кодируют текст одной моделью. Если контракт вывода
нарушен (другой pooling, `[Q]`/`[D]` как обычный текст, обрезанное окно,
потерянная нормализация), метрики поиска почти не меняются (ориентир из
статьи Habr 1122210: ошибка pooling с `[D]` даёт cos 0.95 при Recall@10 0.26
против 0.255), а векторы уже чужие. Контрольный набор из трёх текстов
(русский термин, английский запрос, код) ловит это косинусом против
сохранённого эталона.

## Что измеряется (`embedcontract.build_report`)

| Проверка | Условие `ok` |
|---|---|
| `dimension` | все векторы длины `cfg.embedding.dim` |
| `normalization` | L2-норма каждого вектора в 0.99..1.01 |
| `determinism` | два вызова на тех же текстах: min cos ≥ 0.999999 |
| `role_labels` | cos(`[Q] `+текст, текст) и cos(`[D] `+текст, текст) ниже 0.9999 → метки модель не игнорирует; контракт: НЕ добавлять метки (`prefixes_used: false`) |
| `window` | текст длиннее 4000 символов и он же, обрезанный до 4000 (`truncate_for_embedding`), дают один вектор (cos ≥ 0.999999) |

Контракт-поля: `model`, `dim`, `pooling: "mean"`, `role_prefixes: false`,
`window_chars: 4000`, `normalized` (по фактической проверке). `probe_hash` —
sha256 округлённой записи контрольных векторов.

## Эталон и сверка

`control.sqlite.meta` ключ `embedding_contract` хранит
`baseline_record(report)` = контракт, векторы (округление 6 знаков), отпечаток.
`compare(report, baseline, threshold=0.999)`:

- эталона нет → `verdict: "no_baseline"`, `present: false`;
- эталон есть → `min_cosine`, `mean_cosine`, `same_hash`, `model_same`,
  `verdict: "ok"` (min ≥ порога) или `"changed"` (ниже);
- эталон другой длины → `"changed"` с причиной «перезапишите эталон».

## Операция `embedding_contract`

`action: "check" | "record"`, `threshold`. `check` — снять отчёт и сверить с
эталоном (`ok`/`changed`/`no_baseline`; при `changed` — отказ в `limits` с
min cos и подсказкой `action=record`); `record` — записать эталон. CLI:
`query embedding_contract --action check|record [--threshold 0.999]`; MCP:
`ragraf_embedding_contract`. При недоступной модели — `unavailable` с причиной.

## Границы

- Альтернативные pooling (mean / none / CLS / landmark) требуют скрытых
  состояний токенов — fastembed их не отдаёт; op фиксирует контракт (mean) и
  ловит его смену через эталон, а не пересчитывает варианты pooling.
- Top-1 / top-6 flips и Retrieval@k меряются поисковым прогоном (bench), а не
  этим модулем.
- `role_labels` проверяет, что текущая модель НЕ игнорирует `[Q]`/`[D]` как
  специальные токены (их нет в словаре); контракт — не добавлять метки.
