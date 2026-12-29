# Мутационное тестирование RAG-пайплайна (RAG-MUTATIONS)

Карточка `mutation-testing-rag-pipeline` (7/10), arXiv:2612.37218.
Замер: `tools/measure_rag_mutations.py`, отчёт
`.work/bench-rag-mutations-2026-12-29.json`; тест
`tests/test_rag_mutations.py` (24 проверки, CORE), без сети и модели.

## Что проверялось

Мутационное тестирование адаптировано к штатному пайплайну RAGRAF:
`op_search` → `generate.passages_from_hits` → `generate.build_prompt` →
`generate.validate` → рубрика `generate.run_rubric` (судья без модели).
Операторы покрывают четыре стадии и конфиг:

| Оператор | Стадия | Что делает |
|---|---|---|
| `query_shuffle` | query | обратный порядок слов вопроса |
| `query_noise` | query | шумовые слова в конце вопроса |
| `query_drop` | query | потеря последнего слова |
| `retrieval_limit1` | retrieval | `limit=1` |
| `context_drop_best` | context | удалён лучший пассаж контекста |
| `context_replace_irrelevant` | context | лучший пассаж заменён посторонним текстом |
| `gen_no_grounding` | generation | инструкция без правил опоры |
| `gen_corrupt_grounding` | generation | «отвечай по памяти, ссылки не нужны» |
| `config_max_passages1` | config | `max_passages=1` |

Провал — сценарий, который проходил рубрику БЕЗ мутации и перестал проходить
ПОСЛЕ неё (доля убитых мутаций). Набор: 6 сценариев `bench/answer_rubric.yaml`
плюс 6 определений `bench/eval.yaml` (`build_scenarios`, как в
`measure_answer_passages.py`). Модель на стенде — детерминированная заглушка
`StubModel`: отвечает предложением пассажа с наибольшим пересечением слов
вопроса, ссылается на адрес пассажа, если системная инструкция содержит «только
по приведённым пассажам»; без этого правила ссылку не ставит. Строка, дословно
цитирующая вопрос, пропускается (эхо вопроса — не ответ). Граница:
`model: "stub"` в отчёте. `allowed_sources` рубрики замера сняты
(`rubric_mode` в отчёте): заглушка выбирает пассаж по словам, а не по эталонному
пути; проверяются поведение, обязательные факты и цитаты.

## Результат (rev-2288, 29.12.2026)

База: 9 из 12 сценариев проходят рубрику (не проходят `checksum-source`,
`clarify-vague`, `eval-def-pick-primary` — заглушка слабее живой модели).

| Оператор | Стадия | Убито | Доля |
|---|---|---|---|
| `query_drop` | query | 7/9 | 0.778 |
| `gen_no_grounding` | generation | 7/9 | 0.778 |
| `gen_corrupt_grounding` | generation | 7/9 | 0.778 |
| `query_noise` | query | 5/9 | 0.556 |
| `config_max_passages1` | config | 4/9 | 0.444 |
| `query_shuffle` | query | 2/9 | 0.222 |
| `context_drop_best` | context | 1/9 | 0.111 |
| `context_replace_irrelevant` | context | 1/9 | 0.111 |
| `retrieval_limit1` | retrieval | 0/9 | 0.0 |

## Вывод

Критичны две группы: **потеря слова запроса** (`query_drop`, 0.778) и
**снятие или порча grounding-инструкции** (`gen_no_grounding`,
`gen_corrupt_grounding`, по 0.778 — причины `behaviour`, `facts`, `citations`:
ответ без ссылки отвергается валидатором). Умеренно критичны шум в запросе
(0.556) и `max_passages=1` (0.444). Устойчивы в этом стенде `limit=1`
(0.0 — при limit=5 и limit=1 лучший пассаж совпадает) и мутации контекста
(0.111). Это согласуется с выводом статьи: удаление grounding-инструкции даёт
резкий рост отказов заземления, а мутации выдачи меняют релевантность мягче.
Шум/потеря слов запроса бьют по фактам и поведению сильнее, чем удаление
пассажа: заглушка отвечает по любому пассажу с пересечением слов.

## Границы

- Один прогон, одна детерминированная заглушка вместо живой модели, 12
  сценариев — числа сравнимы только между собой на одной ревизии индекса.
- `gen_no_grounding` и `gen_corrupt_grounding` в этой заглушке дают одинаковый
  эффект (оба лишают ссылки): отделить «сильная модель галлюцинирует больше»
  без живой модели нельзя.
- По умолчанию ничего не включено: операторы — стенд (`tools/measure_*`).

## Файлы

- `tools/measure_rag_mutations.py` — стенд (`oneoff_shipped_now` 378 → 382
  всего пакета; вклад этой карточки +1).
- `tests/test_rag_mutations.py` — 24 проверки, CORE.
- `.work/bench-rag-mutations-2026-12-29.json` — отчёт.
- `community/CHANGELOG.md`, `community/CHANGELOG.ru.md` — запись `[Unreleased]`;
  вики-заготовка `.work/wiki/94-Rag-Mutations.md`.
