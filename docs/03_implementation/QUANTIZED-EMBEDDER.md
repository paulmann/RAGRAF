# Квантование эмбеддера (QUANTIZED-EMBEDDER)

Карточка `quantized-embedder-repair` (6/10), arXiv:2612.39298.
Замер: `tools/measure_quantized_embedder.py`, отчёт
`.work/bench-quantized-embedder-2026-12-29.json`; тест
`tests/test_quantized_embedder.py` (16 проверок, CORE).

## Граница: GGUF

GGUF-рантайма (`llama_cpp`, `gguf`) и GGUF-модели в окружении нет — числа
Q8_0 / Q4_K_M / Q3_K_M не выдумываются; поле `gguf` отчёта:
`available: false`, `reason: "нет GGUF-рантайма: llama_cpp, gguf"`,
`missing_modules: ["llama_cpp", "gguf"]`. `torch.ao.quantization.quantize_dynamic`
в torch 2.11.0 оказался no-op (73 Linear остались, размер не изменился),
поэтому использована ручная эмуляция.

## Что измерено доступное (int8-эмуляция, rev-2290)

Локальный эмбеддер `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
(sentence-transformers 6.3.0, torch 2.11.0): симметричная per-tensor
int8-квантизация весов 73 `nn.Linear` (scale=max|w|/127, dequant обратно во
float32 — fake-quant) на копии модели; 40 текстов из `chunk_text`, 10
вопросов из `.work/bench-questions-ragraf.json`.

| Метрика | Значение |
|---|---|
| min cosine к f32 | 0.9784 |
| средний cosine | 0.9847 |
| top-1 flips / top-6 overlap | 3 / 0.90 |
| размер весов f32 → int8 | 85 524 480 → 21 381 412 байт (×0.25) |
| скорость (эмуляция) | 238.0 / 31.1 мс — не показатель int8-ядра |

## Вывод

GGUF-кванты не измерены: рантайма и модели нет (граница названа честно).
Доступная int8-эмуляция весов показывает: средний косинус 0.985, min 0.978,
размер весов ×0.25, но 3 из 10 вопросов меняют top-1 (overlap@6 0.90) —
квантование уже так низко бьёт по ранжированию, как в статье (overlap
предсказывает провал). Ничего не включено по умолчанию, `src/` не менялся.

## Файлы

- `tools/measure_quantized_embedder.py` (`oneoff_shipped_now` +1).
- `tests/test_quantized_embedder.py` — 16 проверок, CORE.
- `.work/bench-quantized-embedder-2026-12-29.json` — отчёт.
- `community/CHANGELOG.md`, `community/CHANGELOG.ru.md` — `[Unreleased]`;
  вики-заготовка `.work/wiki/101-Quantized-Embedder.md`.
