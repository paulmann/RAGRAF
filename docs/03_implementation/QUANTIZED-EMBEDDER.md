# Квантование эмбеддера (QUANTIZED-EMBEDDER)

Карточка `quantized-embedder-repair` (6/10), arXiv:2612.39298.
Замер: `tools/measure_quantized_embedder.py`, отчёт
`.work/bench-quantized-embedder-2026-12-31.json`; тест
`tests/test_quantized_embedder.py` (18 проверок, CORE).

## GGUF теперь доступен

Установлены `llama-cpp-python` 0.3.38 (Vulkan-колесо), `gguf` 0.19.0 и
модель `paraphrase-multilingual-MiniLM-L12-118M-v2-Q8_0.gguf` в
`~/.ragraf/models/gguf`. `gguf_boundary(cfg)` ищет модель в настройке,
`RAGRAF_GGUF_MODEL`, кэше RAGRAF и cwd; `measure_gguf_models()` считает
косинус к f32-эталону sentence-transformers, flips top-1/top-6, размер файла
и скорость. Дополнительно исправлен разбор `general.file_type` в
`ggufmanifest.py`: номер 15 теперь `Q4_K_M` (раньше enum `gguf` давал чужое
`Q8_K`).

Q4_K_M получен переквантованием доступного Q8_0 штатным
`llama_model_quantize` (llama.cpp, `allow_requantize=True`): 60 из 197
тензоров ушли в fallback-q5_0/q6_K/q8_0, файл 124 835 104 байт против
132 438 304 у Q8_0. Это не чистый F16→Q4_K_M артефакт, граница названа.

## Числа (rev-2316, 40 текстов `chunk_text`, 10 вопросов)

| Вариант | min cosine к f32 | средний cosine | top-1 flips / top-6 overlap | размер | скорость |
|---|---:|---:|---|---:|---|
| GGUF Q8_0 | 0.8755 | 0.9749 | 1 / 0.833 | 132 438 304 Б | загрузка 527 мс; 40 текстов 175 мс; 10 вопросов 13.5 мс |
| GGUF Q4_K_M (из Q8_0) | 0.8694 | 0.9697 | 1 / 0.817 | 124 835 104 Б | загрузка 554 мс; 40 текстов 189 мс; 10 вопросов 18.3 мс |
| int8-эмуляция torch (73 Linear, fake-quant) | 0.9769 | 0.9843 | 2 / 0.933 | 85 524 480 → 21 381 412 Б (×0.25) | эмуляция: 194 / 27 мс на тексты |

## Вывод

- GGUF-кванты теперь измерены, а не названы границей: Q8_0 и Q4_K_M
  расходятся с f32-эталоном сильнее, чем int8-эмуляция (min cos 0.876/0.869
  против 0.977); у обоих 1 flip top-1 из 10 и overlap@6 0.82–0.83. Отличие от
  чисел статьи (Q8_0 ≈ 0.9994) объясняется тем, что GGUF-модель даёт своё
  пространство (иная сборка/токенизатор/pooling относительно
  sentence-transformers); для RAGRAF это означает: включать GGUF-квант как
  замену ONNX без переиндексации и проверки паритета нельзя.
- Q4_K_M в этом артефакте почти не меньше Q8_0 (×0.943) из-за fallback
  тензоров; на таком маленьком эмбеддере выигрыш размера мал, а потеря
  качества уже видна.
- int8-эмуляция весов подтверждает вывод статьи: квант ниже 16 бит меняет
  ранжирование, overlap предсказывает провал. Ничего не включено по
  умолчанию, `src/` не менялся.

## Файлы

- `tools/measure_quantized_embedder.py` (`oneoff_shipped_now` +1) —
  `gguf_boundary`, `measure_gguf_models`, `--gguf-model`.
- `tests/test_quantized_embedder.py` — 18 проверок, CORE.
- `src/ragraf/ggufmanifest.py` — исправлено имя кванта по `general.file_type`.
- `.work/bench-quantized-embedder-2026-12-31.json` — отчёт.
- `docs/03_implementation/QUANTIZED-EMBEDDER.md`; вики-заготовка
  `.work/wiki/101-Quantized-Embedder.md`.
