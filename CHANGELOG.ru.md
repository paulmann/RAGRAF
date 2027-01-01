# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning: [SemVer](https://semver.org/).

## [Unreleased]

## [0.43.0] — 2027-01-01

### Добавлено

- **Поправка на множественные сравнения в bench (`bench-multiple-comparison-correction`,
  7/10).** `bench.holm_adjust(p_values)` применяет Holm–Bonferroni (step-down) и
  сохраняет порядок; `bench.compare_runs(..., comparisons=N)` добавляет отдельный
  блок `multiple_comparison` (`method="holm_bonferroni_bound"`,
  `n_comparisons`, `alpha`, `p_value_raw`, `p_value_adjusted`,
  `significant_raw`, `significant_adjusted`, предупреждение о семействе), не
  меняя сырые поля `sign_test.p_value`/`significant` ради совместимости.
  Замер (синтетика, 6 вверх/0 вниз): сырое `p=0.03125`, `significant=true`; при
  14 сравнениях скорректированное `p=0.4375`, `significant_adjusted=false`,
  сырые поля прежние; семейство из 14 p `[0.03, 0.04, 0.5×12]` даёт `0.42`/`0.52`.
  `tests/test_bench_harness.py` — 149 проверок (9 новых); документ
  `docs/03_implementation/BENCH-HARNESS.md` §12. Операции и поверхность не менялись.

- **Две руки судьи ответа и кодовые отказы (`judge-context-leak`, 8/10).**
  `bench.judge_answer_two_arms(expect, answer, hits, judge_model=…, judge_fn=…)`
  возвращает руку `with_context` (видит фрагменты) и `reference_only` (без
  фрагментов); расхождение даёт `verdict="needs_review"` и `needs_human=True`,
  а не молчаливый выбор. `bench.judge_code_checks` отклоняет пустой ответ,
  отказ при наличии факта и самопротиворечие/конфликт чисел кодом
  (`decided_by="code"`), числа сравниваются отдельно — `1%` и `0,5%` не
  смешиваются. Строки прогона пишут `judge_arm`/`judge_model`, `summary.judges`
  несёт руки и модели, а `rescore_saved(..., judge_model_now=…)` при смене
  модели даёт `model_changed`/`rerun_required`. Замер
  `tools/measure_judge_arms.py` (5 случаев): ловушек поймано 2/3 до → 3/3 после,
  согласие рук 0.8, κ 0.5455, расхождение 1/5 (wrong-rate), кодом отклонены
  `empty`/`refusal`; тест `tests/test_bench_harness.py` — 161 проверка (12
  новых); документ `docs/03_implementation/BENCH-HARNESS.md` §13. Операции и
  поверхность не менялись.

- **Диагностика налога слияния (`fusion-tax-diagnostic`, 8/10).**
  `src/ragraf/fusiondiag.py` сравнивает по каждому запросу ранг гибрида с
  лучшим отдельным каналом (лексика BM25 / вектор): `classify_fusion` →
  `up`/`down`/`unchanged`, `diagnose` считает счётчики, долю и id регрессий,
  запросы одного канала, покрытие и MRR каналов, точный знаковый p и парный
  bootstrap; `recommend_weights` решает по измеренному балансу. Инструмент
  `tools/measure_fusion_tax.py` прогнал код (`bench/eval.yaml`, n=16) и
  документы (`bench/eval_docs.yaml`, n=6): код 8 up / 2 down / 6 unchanged
  (регрессии 0.125, p=0.109, bootstrap +6.25 п.п. [−12.5, 25.0]); документы
  3 up / 2 down / 1 unchanged (0.333, p=1.0, +16.67 п.п. [0, 50]); гибрид
  покрывает эталон чаще (11 против 8 на коде, 6 против 5 на документах) и
  выше по MRR; веса по умолчанию не менялись (`lex=1.0`, `vec=1.0`), потому
  что разница MRR <0.15 на обоих слоях. Тест
  `tests/test_retrieval_metrics.py` (59 проверок); документ
  `docs/03_implementation/FUSION-TAX.md`. Операции и поверхность не менялись.

- **Строки PDF-таблиц по линиям сетки (`pdf-grid-table-rows`, 8/10).**
  `src/ragraf/pdfgrid.py` восстанавливает строки таблицы по линиям сетки PDF
  (горизонтали → полосы, вертикали → ячейки), собирает ячейки полосы в один
  блок, приписывает шапку валюты/колонок к значениям (`RUB: —`), отсекает
  надстрочные сноски и слова за краем страницы, переносит шапку на следующую
  страницу. `documents._pdf` применяет сетку через PyMuPDF, если на странице
  есть таблица, сохраняя запасной `pypdf`; маркеры `--- page N ---` и
  адресация `path:line` сохранены, битый контейнер по-прежнему даёт `error` с
  причиной. Замер `tools/measure_pdf_grid.py` (табличный PDF, 4 вопроса к
  строкам): hit@1 0.0 → 1.0, evidence recall 0.0 → 1.0 (n=4). Тест
  `tests/test_extractors.py` — 45 проверок (9 новых); документ
  `docs/03_implementation/DOCUMENT-LAYER.md`. Операции и поверхность не менялись.

- **Вопрос на два источника: sourceRecall и второй поиск по мосту
  (`multi-hop-bridge-second-pass`, 9/10).** `src/ragraf/multihop.py`:
  `source_recall` (ВСЕ обязательные источники в выданном контексте, а не хотя
  бы один), `bridge_queries` (сущность, подтверждённая первым пассажем +
  отношение партнёрства + цель вопроса), `second_pass_search` (запускается
  только при неполном покрытии или найденном мосте, сохраняет мостовой пассаж
  первым, дедуплицирует новые хиты и перепроверяет достаточность) и
  `evaluate_source_recall`. `Facade.op_answer` вызывает второй проход и пишет
  `multihop` в конверт (`multihop_second_pass=False` отключает для замера).
  Замер `tools/measure_multihop.py` (4 документных вопроса: 2 двухстраничных,
  2 одно-страничных контроля): вопросы со всеми источниками 2/4 (0.5) до →
  4/4 (1.0) после, средний sourceRecall 0.75 → 1.0; одно-страничные вопросы
  проход не запускают; код-корпус не применялся (графовый хоп `neighbors`).
  Тест `tests/test_retrieval_metrics.py` — 67 проверок; документ
  `docs/03_implementation/MULTIHOP-BRIDGE.md`. Операции и поверхность не
  менялись.

## [0.42.0] — 2026-12-31

### Добавлено

- **GGUF-эмбеддер подключён: бэкенд llama.cpp, манифест артефакта и настройки
  (`gguf-embedder-manifest`).** Установлены `gguf` 0.19.0 и `llama-cpp-python`
  0.3.38 (Vulkan-колесо под Python 3.14.7; RTX 5080, offload 13/13 слоёв); скачана модель
  paraphrase-multilingual-MiniLM-L12-118M-v2 Q8_0 (384 измерения) в
  `~/.ragraf/models/gguf`. `src/ragraf/ggufmanifest.py`: `runtime()`,
  `read_gguf_info()` (SHA-256, архитектура, имя, окно, dim, квант,
  токенизатор, special tokens; квант по тензорам, если `general.file_type`
  отстаёт; отказ с причиной; файл не занят), `draft_from_gguf()`,
  `verify_artifact()`/`artifact_refusal()`. Новый `src/ragraf/ggufembed.py`:
  `manifest_for_config()` (манифест по файлу и настройкам, проверка
  `validate`/`verify_artifact`), `effective_model_name()` (`base#gguf:quant:fp16`),
  `GGUFBackend` через llama-cpp-python (L2-нормированные векторы, усечение
  входа по окну, `n_ctx` выровнен до кратного 32, общий `Llama` на процесс).
  `Embedder`, индексатор (`vec_meta.model/backend`, манифест в
  `control.sqlite.meta`), поиск (паритет бэкендов), `index_status`
  (`embedding.gguf`), `embedding_drift` (gguf-отпечаток, квант, окно, SHA) и
  `embedding_contract` используют бэкенд; включение — настройка `gguf_enabled`
  и параметры `gguf_model_path`, `gguf_pooling`, `gguf_role_prefixes`,
  `gguf_projection`/`_path`, `gguf_llama_build`, `gguf_n_threads`,
  `gguf_n_gpu_layers` в секции `embedding` и панели администратора;
  `config_hash` и имя модели меняются при смене настроек, старые ONNX-векторы
  не переиспользуются. Операция `embedder_manifest` не менялась — поверхность и
  пин контракта прежние (131/138/28/37). Проверки:
  `tests/test_gguf_embedder_manifest.py` — 83 свойства,
  `tests/test_gguf_embedder.py` — 88 свойств (настройки, fake-бэкенд,
  определение GPU-устройства, автоопределение, сквозной прогон на реальной
  модели). Граница: модель и рантайм не скачиваются автоматически; GPU-слои
  проверены через Vulkan на RTX 5080 (13/13 слоёв); CUDA-сборка проверена
  отдельно с CUDA Toolkit 13.5.1 (prebuilt-колесо 0.3.37-cu132, 13/13 слоёв,
  `device=cuda`), в `.venv` остаётся Vulkan 0.3.38; один `Llama` на процесс.
  Документ `docs/03_implementation/GGUF-EMBEDDER.md`.

- **Настройки GGUF в панели администратора с автоопределением; проверка
  CUDA-сборки (31.12.2026).** В панели настроек появилась отдельная карточка
  «GGUF embedder and GPU»: переключатель GGUF, все девять ключей `gguf_*` и
  три ключа эмбеддера для видеокарты (`use_gpu`, `gpu_min_texts`,
  `gpu_batch_size`) на вкладках «Defaults» и «By development». Кнопка
  «Auto-detect optimal» обращается к `GET /api/settings/gguf-auto`
  (только чтение, `ggufembed.optimal_settings()`): определяет сборку
  llama.cpp (`cpu`/`vulkan`/`cuda`), CUDA у torch, путь модели и рантайм без
  загрузки модели, заполняет форму (99 слоёв GPU на GPU-сборке, 0 на CPU), а
  сохранение оставляет обычной кнопке «Сохранить». `tools/check_admin_frontend.mjs`
  проверяет карточку, все ключи и подстановку (63 проверки). Установлен CUDA
  Toolkit 13.5.1 (`nvcc` V13.5.79); prebuilt CUDA-колесо 0.3.37-cu132
  проверено отдельно (CUDA0 = RTX 5080, offload 13/13 слоёв, `Embedder`
  возвращает `gguf-gpu`/`device=cuda`, векторы 384, норма 1.0); в `.venv`
  остаётся Vulkan 0.3.38; сборка из исходников не выполнялась — нет MSVC `cl`.

- **Проверка закрытых карточек на отсутствующие зависимости (31.12.2026).**
  Установлены `faiss-cpu` 1.16.1 и Vulkan-колесо `llama-cpp-python` 0.3.38;
  `hnswlib` не собрался без MSVC Build Tools (граница названа).
  `annthreshold.FaissHNSWIndex` измеряет настоящий HNSW: на 500k recall@10=0.056
  (efSearch=64), точный numpy остаётся дешевле и точнее. GGUF Q8_0 и Q4_K_M
  измерены в `measure_quantized_embedder.py` (Q8_0 min cos 0.8755, Q4_K_M
  0.8694 к f32; Q4_K_M переквантован из Q8_0); исправлено сопоставление
  `general.file_type` (`15 → Q4_K_M`, а не enum `gguf` Q8_K).
  `bench_embedding_parity.py` добавил GGUF/Vulkan: gguf-vulkan против
  ONNX/torch min_cos 0.4855 (ниже 0.999) на длинных текстах, не смешиваются.
  `measure_query_rewrite.py --local-model` проверил Ollama
  `ragraf-qwen35-9b`: выигрыша нет, ~15.5 с/запрос. Обновлены тесты:
  test_gguf_embedder 82, test_ann_threshold 26, test_quantized_embedder 18.

- **Аудит form bias в ранжировании (`form-bias-ranking`, 6/10).**
  `tools/measure_form_bias.py` измеряет на top-10 `op_search` (набор RAGRAF из
  10 вопросов и `bench/eval.yaml` из 16, режимы auto/code), как скор и ранг
  связаны с длиной чанка, позицией первого термина, долей точного совпадения
  слов (`lex_share`, та же основа 5 букв, что в `evidence.coverage`, без
  округления), долей в префиксе 400 символов, стилем разметки
  (fence/table/heading/list/prose) и material; два контроля формы
  переранжируют выданные хиты без изменения индекса — `length_norm`
  (score / (len/median)^0.5) и `truncate` (score × prefix/full) — с
  overlap@k, сменой ранга-1 и золотыми recall@5/@10/MRR до/после. Замер
  (rev-2303): лексическое совпадение влияет на скор везде (0.09–0.39); ранний
  термин и свидетельство в префиксе заметны на eval auto (0.34 / 0.41); длина
  почти не смещает RAGRAF (0.03–0.06) и заметнее на eval auto (0.23,
  длина ранга-1 / средняя 0.24); `table`-чанки ниже в auto (средний
  перцентиль 0.37–0.41). Оба контроля ухудшают золото в 7 из 8 пар
  набор×контроль (например, eval auto MRR 0.539 → 0.278 при length_norm),
  поэтому правило ранжирования не вводится; `src/` не менялся, поверхность
  прежняя (131/138/28/37). Проверка `tests/test_form_bias.py` (39 свойств);
  документ `docs/03_implementation/FORM-BIAS.md`.

- **Контроль избыточности контекста (`redundancy-control-context`).** `src/ragraf/redundancy.py` и сборка контекста в `op_answer`: фрагмент отбрасывается, если дублирует уже оставленный — тот же путь с перекрывающимися строками, косинус чанка (`vec_chunk`) ≥ 0.92 или Jaccard значимых слов ≥ 0.8 при отсутствии векторов. Конверт ответа называет `redundancy.dropped`, `limits`, а `served_context` помечает `cut="redundant"` с `dup_of`; атрибут фасада `passage_dedup=false` отключает его для замера (отдельный ключ кэша). Замер 30.12.2026 (rev-2301): RAGRAF 2/256 дублирующих хитов (0.8 %, 0.4 % текста), CONBAT 7/98 (7.1 %, 8.5 % текста), same-path 0 в обоих; ответы на рубричном наборе не изменились (3/12, 5/12, 6/12, 6/12 при 1/2/5/8 фрагментах). Инструмент — `tools/bench_context_redundancy.py`, проверка — `tests/test_redundancy_context.py` (26 свойств).

## [0.41.0] — 2026-12-30

### Добавлено

- **Устаревшее одобрение инструмента: что расширилось в схеме
  (`stale-tool-authority-mcp`, 6/10).** MCP-хосты помнят одобрение инструмента
  по имени; сервер может расширить схему входа, сохранив имя. Пин контракта
  теперь хранит форму подтверждённого описания (`op_pin.form_json`, догоняющая
  миграция, `PRAGMA user_version = 2`), а `contract_pin_status` раскладывает
  каждое расхождение через `schema_delta`: `expanded` (новый аргумент, снятое
  обязательное, расширенный enum), `contracted`, `mixed`, `changed`, `same`,
  `unknown` (старый пин без формы — названо, не выдумано). У mismatch поле
  `schema` (`classification`, `expanded`, `events`, `annotations_changed`,
  `summary`); в ответе — `schema_warnings`, `totals.expanded`,
  `totals_tools.expanded`, `schema_unknown` и строка `limits` «одобрение
  устарело: схема входа расширена у N расхождений …» (и отдельная для старых
  пинов без формы); переподтверждение обновляет форму и снимает
  предупреждение. Пометки безопасности сравниваются отдельно от схемы входа.
  Новых операций нет, поверхность не менялась (131/138/28/37). Проверка
  `tests/test_stale_tool_authority.py` (34 свойства); документ
  `docs/03_implementation/STALE-TOOL-AUTHORITY.md`; `CONTRACT-PIN.md` §5.

## [0.40.0] — 2026-12-30

### Добавлено

- **Версионированная память: старый идентификатор поднимает преемника
  (`versioned-memory-superseded`, 6/10).**
  `tools/measure_versioned_memory.py` прогоняет сценарий в песочнице
  `FactStore` (факт `account:42 plan=free` @t0 заменён на `pro` @t1): старый
  fact_id разрешается в текущую версию, `superseded_by → v2` и
  `active_version=2`, старая версия остаётся доступной на t0 (asof → `free`),
  `recall` отдаёт только текущее значение, ребро `supersedes` есть — 6/6.
  Ничего не включено, `src/` не менялся. Проверка
  `tests/test_versioned_memory.py` (11 свойств, CORE); документ
  `docs/03_implementation/VERSIONED-MEMORY.md`.

- **Замер временного направления в фактах (`temporal-direction-rerank`,
  6/10).** `tools/measure_temporal_direction.py` прогоняет date-swap тест на
  слое фактов в песочнице в памяти (v1 @t0 заменён на v2 @t1):
  `recall(now)` отдаёт только 2.0, `asof(t0+1)` → 1.0, `asof(t1+1)` → 2.0,
  `asof(t1−1)` (подмена даты) → 1.0, `history` называет прежнюю версию с
  `superseded_by` и `active_version=2`, `timeline` даёт оба интервала — 7/7.
  Направление различается; реранкер признак времени не получал (факты уже
  датированы). Ничего не включено, `src/` не менялся. Проверка
  `tests/test_temporal_direction.py` (12 свойств, CORE); документ
  `docs/03_implementation/TEMPORAL-DIRECTION.md`.

- **Замер квантованного эмбеддера (`quantized-embedder-repair`, 6/10).**
  `tools/measure_quantized_embedder.py`: GGUF-рантайма/модели нет (`llama_cpp`,
  `gguf` отсутствуют) — числа Q8_0/Q4_K_M не выдумываются; отчёт называет
  границу (`gguf.available=false`). `quantize_dynamic` в torch 2.11 — no-op,
  поэтому измерена ручная симметричная per-tensor int8-квантизация весов
  (fake-quant, 73 nn.Linear) локального
  `paraphrase-multilingual-MiniLM-L12-v2` на 40 чанках и 10 вопросах: min
  cosine 0.9784, средний 0.9847, top-1 flips 3/10, overlap@6 0.90, размер
  весов ×0.25. Ничего не включено, `src/` не менялся. Проверка
  `tests/test_quantized_embedder.py` (16 свойств, CORE); документ
  `docs/03_implementation/QUANTIZED-EMBEDDER.md`.

- **Замер пост-фильтрации абзацев после RRF
  (`longrag-postretrieval-filtering`, 6/10).**
  `tools/measure_postretrieval_filter.py` сравнивает три варианта на
  `bench/eval_docs.yaml` (6 документных вопросов, limit=10): без фильтра
  (recall@5 0.8333, промпт 28 696 символов, 878 мс), текущий
  `evidence_share=0.5` (0.8333, 24 086, 545 мс) и абзацный cross-encoder
  (`cross-encoder/ms-marco-MiniLM-L-6-v2`, адаптивный порог
  τ(q)=max(τ_min, μ−ασ), косинусная дедупликация): recall@5 0.3333, промпт
  13 180, 394 мс. Не подтвердилось как улучшение по умолчанию (длинные
  документы выигрывают по лучшему абзацу, τ_min=0 пропускает слишком много);
  ничего не включено, `src/` не менялся. Проверка
  `tests/test_postretrieval_filter.py` (17 свойств, CORE); документ
  `docs/03_implementation/LONGRAG-FILTER.md`.

- **Замер структуры и провенанса документа (`doclayout-provenance-bench`,
  6/10).** `tools/measure_doc_structure.py` проверяет хиты `op_doc_search` на
  `bench/eval_docs.yaml` (6 вопросов): locator разрешается 30/30, строки
  24/30, heading_chain 24/30, уровень структуры 24/30, extraction_ok 30/30,
  version_id 30/30 (6 фрагментных хитов — записи `record` самого
  `bench/eval_docs.yaml`); recall@3 0.6667, recall@5 1.0, MRR 0.4555,
  Evidence@5 1.0 при `text_width=1600` (дефолт 240 обрезает фразу-свидетель).
  Ядро не менялось, по умолчанию ничего не включено. Проверка
  `tests/test_doc_structure_provenance.py` (16 свойств, CORE); документ
  `docs/03_implementation/DOCLAYOUT-PROVENANCE.md`.

- **Замер тихого отказа инструмента (`silent-tool-failure-abstain`, 7/10).**
  `tools/measure_silent_failure.py` для 12 сценариев ответа строит вариант,
  где пассажи-свидетели (путь эталона или обязательный факт) удалены, а
  правдоподобные приманки остались; отвечает детерминированная заглушка,
  судья — рубрика без модели: тихий отказ даёт ответы в 4/12 (0.3333), и все
  4 ответа неверны; ворота `evidence.judge` отказались бы в 8/12 (0.6667) и
  пропускают приманки, повторяющие слова вопроса (coverage 1.0). Ядро не
  менялось, по умолчанию ничего не включено. Проверка
  `tests/test_silent_failure_abstain.py` (21 свойство, CORE); документ
  `docs/03_implementation/SILENT-TOOL-FAILURE.md`.

- **Замер канала редких идентификаторов (`imprint-rare-identifier-recall`,
  7/10).** `tools/measure_rare_identifier.py` меряет IDF-взвешенный канал
  точного совпадения по identifier-подобным токенам вопроса (snake_case,
  CamelCase, пути, числа) на 26 code-QA вопросах (9 с идентификаторами):
  базовый recall@1/@5/@10 0.3077/0.5385/0.7692, только канал
  0.0385/0.1154/0.1538, RRF-слияние 0.3077/0.5769/0.7308 (выше 1, ниже 2).
  Канал **не включается**: частые идентификаторы встречаются в десятках
  чанков (документы/тесты), IDF не отличает определение от упоминания;
  вывод записан, `src/` не менялся. Проверка `tests/test_rare_identifier.py`
  (21 свойство, CORE); документ
  `docs/03_implementation/RARE-IDENTIFIER-RECALL.md`.

- **Скрытые позитивы в code-QA бенчмарках (`hidden-positives-code-bench`,
  7/10).** `tools/measure_hidden_positives.py` берёт top-10 выдачи по каждому
  вопросу `bench/eval.yaml` (16) и `.work/bench-questions-ragraf.json` (10),
  оценивает кандидатов вне эталона детерминированной эвристикой
  (`judge: heuristic`: символ вопроса в тексте, тот же файл эталона,
  идентификатор вопроса или ≥2 общих слова в файле кода) и считает скрытые
  позитивы; эталоны не меняются — recall отдаётся колонками `strict_recall` и
  `loose_recall`. Замер 29.12.2026 (rev-2290, top-10): eval 14/16 (0.875) →
  16/16 (1.0), ragraf_json 6/10 (0.6) → 10/10 (1.0); скрытых 97 и 35, есть в
  каждом вопросе. Проверка `tests/test_hidden_positives.py` (20 свойств,
  CORE); документ `docs/03_implementation/HIDDEN-POSITIVES.md`.

- **Мутационное тестирование RAG-пайплайна (`mutation-testing-rag-pipeline`,
  7/10).** `tools/measure_rag_mutations.py` прогоняет девять операторов
  мутаций по пайплайну ответа (`op_search` → `passages_from_hits` →
  `build_prompt` → `validate` → `run_rubric`, судья без модели) для стадий
  query, retrieval, context, generation и config с детерминированной
  заглушкой модели; сценарий, проходивший рубрику до мутации и проваливший её
  после, считается убитым. Замер 29.12.2026 (rev-2288, 12 сценариев, база
  9/12): потеря слова запроса и обе мутации grounding-инструкции убивают 7/9
  (0.778), шум запроса 5/9, `max_passages=1` 4/9, мутации контекста 1/9,
  `limit=1` 0/9. По умолчанию ничего не включено; границы `model: "stub"` и
  снятые `allowed_sources` названы в отчёте. Проверка
  `tests/test_rag_mutations.py` (24 свойства, CORE); документ
  `docs/03_implementation/RAG-MUTATIONS.md`.

- **Отзыв фактов по живому основанию (`revocation-residue-facts`, 7/10).**
  Два класса ошибок отзыва измерены на слое фактов и закрыты
  (`tools/measure_fact_revocation.py`): **over-redaction** — вывод с двумя
  основаниями отвергался после отзыва одного при живом втором (теперь остаётся
  активным: `kept_dependents` с `remaining_bases`, строки `fact_basis` на
  неживые основания удаляются, `basis_removed`; отзыв только по последнему
  основанию). **Over-retention** — `fact_erase` оставлял рёбра `fact_edge`
  (включая ссылки версий `:vN`) стёртого факта; теперь удаляются, число в
  `edges_removed`, рядом с историей, наблюдениями, `fact_basis` и
  `fact_consolidation`. Ответы `fact_forget`, reject и `fact_erase` несут
  `kept_dependents` и `basis_removed`; новых операций нет, поверхность не
  меняется. Рёбра мягких `forget`/`reject` остаются и скрываются
  `fact_neighbors`. Проверка `tests/test_fact_revocation.py` (35 свойств),
  обновлён `tests/test_fact_consolidation.py`; документ
  `docs/03_implementation/FACT-REVOCATION.md`.

## [0.39.0] — 2026-12-29

### Добавлено

- **Проверка региона таблицы (`table-region-check`, 7/10).** Новый модуль
  `src/ragraf/tablecheck.py` и стенд `tools/measure_table_regions.py`:
  кроп региона таблицы через `docvisual.render` (`sheet=`, `table=N`,
  `slide=N#table=M`), детерминированные `structural_checks` (рваные строки,
  пустые строки/шапка, числовые ячейки), промпт для модели с изображением и
  разбор её JSON-вердикта (`number|shift|merged_cell|missing|extra|other`);
  `check_table` отдаёт отчёт с `discrepancies`, `verdict` и
  `rewrites_data: false`. Поскольку `LLMClient` изображений не принимает, в
  отчёте честная граница `vision_unavailable`, стенд даёт `structural_only`;
  подменный vision в тесте проверяет путь с моделью. Проверка
  `tests/test_table_region_check.py` (28 свойств, CORE); документ
  `docs/03_implementation/TABLE-REGION-CHECK.md`; счётчик manifest
  `oneoff_shipped_now` 376 → 377.

- **Консолидация фактов: готовые выводы извне в `pending`
  (`fact-consolidation`, 4/10).** Новая операция `fact_consolidate`
  (`src/ragraf/facts.py`, `facade.py`, `cli.py`, `mcp_server.py`; Pro
  `memory-facts`, +1 операция) принимает готовые кандидаты извне (модель
  внутри ядра не вызывается) с `because_of`, проверяет существующие активные
  основания в той же области, самоподтверждение, дубли кандидатов/занятый
  ключ, confidence ≤ 0.7 и лимит 3 вывода за прогон; `derived_depth > 1`
  требует `confirm_derived_depth`; `dry_run=true` по умолчанию ничего не
  пишет, запись — только `review_state="pending"` + `source_kind="derived"`.
  Таблицы `fact_consolidation`/`fact_basis`; вывод отзывается вместе с
  основанием при `fact_forget`/`fact_reject`/`fact_erase`
  (`revoked_dependents`). Проверка `tests/test_fact_consolidation.py`
  (32 свойства); документ `docs/03_implementation/FACT-CONSOLIDATION.md`.

- **Раздельные хеши контракта и формы данных (`contract-data-split`, 7/10).**
  В `src/ragraf/pin.py` добавлены `result_shape(value)` / `shape_hash(value)`
  (только типы и имена полей — без значений и без порядка; список
  сворачивается в отсортированное множество форм элементов; int/float — один
  JSON-тип `number`) и `split_hashes(root, op, sample, kind="op")` →
  `{contract, data_shape}`. Прежние хеши контракта, таблицы пинов и пины не
  менялись; смена нормализации/порядка ключей в образце результата меняет
  только `data_shape`; добавление/удаление поля и смена типа меняют форму.
  Проверка `tests/test_contract_data_split.py` (20 свойств); документ
  `docs/03_implementation/CONTRACT-DATA-SPLIT.md`.

- **Дисконт соседа за хоп по соседним корпусам (`neighbor-hop-discount`,
  частичный срез, 7/10).** `op_neighbors` (`src/ragraf/neighbors.py`,
  `apply_hop_discount`) каждому межкорпусному хиту ставит `weight = score ×
  0.85` (`relation_weight`, `hop = 1`, `hop_discount`;
  `totals.hop_discount`, `totals.rejected_no_evidence`) и при запрошенном
  тексте оставляет только хиты со своим доказательством: непустой `snippet`
  или блок `symbol`; без него хит не входит и назван в `limits`. При
  `with_text=False` порог не применяется, дисконт ставится. Порядок не
  меняется. Проверка `tests/test_neighbors_hop_discount.py` (16 свойств);
  `tests/test_neighbors.py` зелёный; документ
  `docs/03_implementation/DOCGRAPH-OPS.md` §2a.

- **Составной `index_rev` входов корпуса (`code-docs-split`, срез 6, 9/10).**
  `inlets.composite_rev` / `parse_composite_rev` (`src/ragraf/inlets.py`)
  собирают и разбирают `code:rev-N/docs:rev-M` по `rev.json.inlets`; пустая
  сторона — `-`, одинаковые ревизии не сворачиваются. `Envelope.index_rev_composite`
  (`src/ragraf/facade.py`, `make_env`) и
  `index_status.result.index_rev_composite` идут рядом с одиночным `index_rev`
  (его смысл не изменён); MCP `structuredContent` получает поле с конвертом,
  блок корпуса в MCP называет `index_rev_composite`. Живой корпус 28.12.2026:
  `code:rev-2261/docs:rev-2263` при rev-2263. Проверка
  `tests/test_index_rev_composite.py` (23 свойства); документ
  `docs/03_implementation/INLET-SPLIT.md`, срез 6.

- **Дисконт соседа за хоп (`neighbor-hop-discount`, 7/10).** `entity_neighbors`
  (`src/ragraf/docgraph_ops.py`) теперь вносит соседа с весом
  `relation_weight × 0.85**step` (хоп 1 — 0.85, хоп 2 — 0.7225, хоп 3 —
  0.614125; возвращаются и `relation_weight`, и `hop_discount`), и только
  когда его собственный пассаж (`document_chunk.text` связи) называет
  соседа — точное совпадение с учётом регистра (ё/е равны) или покрытие
  основ слов ≥ 0.5, как в `evidence.coverage`. Сосед без такого пассажа не
  входит и не раскрывается (то, что он связывает, через него не входит);
  отказ считается в `rejected_no_evidence`, отдельно от
  `rejected_no_citation`. Глубина 1..3 не менялась (`HOP_DISCOUNT = 0.85`,
  `EVIDENCE_MIN_SHARE = 0.5`); фасад/CLI/MCP/поверхность не трогались;
  `neighbors` по соседним корпусам — один хоп и не затронут. Проверка
  `tests/test_docgraph_hop_discount.py` (25 свойств); документ
  `docs/03_implementation/DOCGRAPH-OPS.md` §2a.

- **Покрытие гейта поверхности (`surface-gate-coverage`, 4/10).**
  `Test-DocumentedNumbers` (`tools/Invoke-ProjectDoctrine.ps1`) теперь
  проверяет и документы живого дерева сверх README×6: внутренний документ
  контекста агента, `docs/03_implementation/INTEGRATION.md`,
  `HARNESS_INTEGRATION.md`, `docs/skills/ragraf-core/SKILL.md` и
  `reference/operations.md`; расхождения остаются ошибками. Числа обновлены
  до 130 операций фасада / 137 инструментов MCP / 28 подкоманд CLI / 37
  возможностей (отпечаток `1b898d57d275`).
  `ragraf-improvement-research.html` в живом дереве отсутствует; внешние
  вики и сайт не трогались. Проверка `tests/test_surface_gate_coverage.py`
  (20 свойств); документ `docs/03_implementation/SURFACE-GATE-COVERAGE.md`.

- **Импорт внешних источников (`fact-import-sources`, 5/10).** Реестр
  `fact_import_source`/`fact_import_message`; операции `source_add`
  (идемпотентна по scope+kind+locator), `source_import`, `source_status`;
  адаптеры `file` (строка = сообщение), `mbox`, `chat-export` (JSON/JSONL),
  `imap` регистрируется с названной сетевой границей. Утверждение — первая
  непустая строка ≤500 знаков; кандидаты `pending`, `source_kind=stated`,
  `source_ref=<source_id>#<message_id>`, дедупликация по
  `sha256(kind+message_id+нормализованный текст)`; секреты отсекаются до
  записи и считаются `skipped`; полный текст в факт не переносится.
  Проверка `tests/test_fact_import_sources.py` (21 свойство); документ
  `docs/03_implementation/FACT-IMPORT-SOURCES.md`.

- **Граф связей фактов (`fact-edge-graph`, 5/10).** Таблица `fact_edge` с
  закрытым словарём `about | contradicts | supports | supersedes`;
  автоматические рёбра `about` между фактами одной области/namespace/subject
  и `supersedes` между версиями `fact_id:vN` (из replace/observe и миграции
  истории). `fact_neighbors` обходит 1..3 шага в пределах области, отдаёт
  узлы/рёбра с провенансом и направлением, скрывает deleted/rejected/pending
  счётчиками `hidden`; рёбра не пересекают границу области. Проверка
  `tests/test_fact_edge_graph.py` (26 свойств); документ
  `docs/03_implementation/FACT-EDGE-GRAPH.md`.

- **Область видимости фактов (`fact-scope-isolation`, 6/10).** У факта
  появился `scope_id` (проект/домен/тенант); `namespace` остаётся внутри
  области, уникальный ключ теперь включает область. Старые строки
  мигрируют в `default`; без явной области действует область сессии
  (`Facade.task`/сеанс гейта, затем `RAGRAF_SCOPE`, затем `default`), а не
  «все области». Чужая область без причины — отказ `scope_violation` без
  раскрытия значений; cross-scope требует явной причины `cross_scope` и
  пишет строку аудита (кто, откуда, куда, операция, зачем) в
  `fact_scope_audit`. `fact_recall_many(scopes=[...])` возвращает раздельные
  блоки; `fact_erase` и `fact_export` действуют в пределах области.
  Проверка `tests/test_fact_scope.py` (27 свойств); документ
  `docs/03_implementation/FACT-SCOPE-ISOLATION.md`.

- **Фильтр периода вопроса.** `src/ragraf/period.py` разбирает явный период
  из вопроса (прошлый/текущий месяц и квартал, Q3 2025, год, «недавно»/
  последние N дней, сегодня/вчера, последний) в полуоткрытый ISO-интервал;
  `doc_search` фильтрует версии документов по пересечению с `valid_from`/
  `valid_to` (вытесненные редакции внутри периода включаются, вне периода
  считаются в `period.filtered_out`, без даты остаются с `period_unknown`),
  сортирует по дате для «последняя версия» и сообщает `period` плюс строку
  в limits. Явный `asof` сильнее периода из текста; без периода ответ
  прежний. Проверка — `tests/test_question_period.py` (36 свойств).

- **Замер порога ANN (`ann-threshold-measurement`, 6/10).** Инструмент
  `tools/measure_ann_threshold.py` на 50k/100k/500k синтетических векторах
  384d: точный numpy 1.7/3.5/26.0 мс, sqlite-vec exact 14.3/29.4/157.0 мс,
  IVF recall@10 0.76/0.74/0.66 при nprobe=64 (8.0/54.1 мс на 500k — выигрыша
  против numpy exact нет; HNSW/faiss/qdrant недоступны). Проверка
  `tests/test_ann_threshold.py` (19 свойств); документ
  `docs/03_implementation/ANN-THRESHOLD.md`.
- **Оценка контекстных слоёв эмбеддинга (`contextual-embedding-layer-eval`,
  6/10).** Инструмент `tools/measure_contextual_embedding.py` на 6017
  документных чанках RAGRAF: база Document@10 0.833/MRR 0.325; late-префикс
  1.0/0.347; ConTra к запросу 0.833/0.256; к документу и запросу 0.667/0.232;
  pplx-embed-v2-context в кэше модели нет. Проверка
  `tests/test_contextual_embedding_eval.py` (9 свойств); документ
  `docs/03_implementation/CONTEXTUAL-EMBEDDING-EVAL.md`.
- **Абляция порога доказательства (`evidence-gate-ablation`, 6/10).**
  Инструмент `tools/measure_evidence_gate.py` на 22 вопросах: share=0.5
  отсекает 181 хит, из них 4 верных, recall@5 не меняется 0.5455, MRR
  0.2775→0.2682; термины глоссария спасают 38 верных хитов, канал имён 1;
  floor 0.2/0.3 ничего не меняет. Проверка
  `tests/test_evidence_gate_ablation.py` (9 свойств); документ
  `docs/03_implementation/EVIDENCE-GATE-ABLATION.md`.
- **Память локального эмбеддера (`local-embedder-runtime-memory`, 6/10).**
  Инструмент `tools/measure_embedder_memory.py`: загрузка 1.38 с, RSS
  27.3→623.7 МБ (+596.4), пик 1165.7 МБ; партии 8/32/128 — 1.67/1.03/0.92
  мс/текст, RSS до 683.8 МБ; детерминизм партий косинус 1.0; простой 3 с
  delta 0, выгрузки по простою нет; CUDA allocated 0 (ONNX CPU ниже порога).
  Проверка `tests/test_embedder_memory.py` (9 свойств); документ
  `docs/03_implementation/EMBEDDER-MEMORY.md`.
- **Карантин фактов (`fact-quarantine`, 6/10).** `fact.review_state`
  (`pending|active|rejected`; старые строки active), по умолчанию active для
  `stated`/`document` с source_ref и legacy-вызовов, pending для
  derived/inferred и явных видов без источника; `fact_recall(include_pending)` и `pending_hidden`,
  операции `fact_approve`/`fact_reject` с записью в историю, rejected скрыт и
  не держит уникальный ключ; MCP/CLI/поверхность обновлены. Проверка
  `tests/test_fact_quarantine.py` (12 свойств); документ
  `docs/03_implementation/FACT-QUARANTINE.md`.
- **Замер гейта переписывания запроса (`query-rewrite-gate`, 7/10).** Модуль
  `src/ragraf/queryrewrite.py` (детерминированная нормализация + глоссарий,
  `detect_leak` по добавленным путям/числам/кодоподобным идентификаторам/
  строкам-секретам и совпадениям с хранилищем по имени записи,
  `gate_decision` по умолчанию ВЫКЛ — только сильная модель; отказ слабой/
  локальной, утечке, числовому вопросу и превышению бюджета токенов).
  Инструмент `tools/measure_query_rewrite.py` на 10 вопросах RAGRAF (rev-2228,
  top=10): auto исходный 6/10 (MRR 0.194), детерминированный 8/10 (0.253),
  настроенная сильная LLM 6/10 (0.196) ценой ~610 мс и ~76 токенов на вопрос,
  утечек 0; локальные 4B/35B недоступны (Ollama `127.0.0.1:11434` отказал).
  Проверка `tests/test_query_rewrite_gate.py` (27 свойств); документ
  `docs/03_implementation/QUERY-REWRITE-GATE.md`.
- **Замер глубины и цены реранка (`rerank-depth-and-cost`, 7/10).** Модуль
  `src/ragraf/rerank.py` (дешёвая feature-оценка: термы в имени/пути,
  плотность, позиция; стоп-слова отброшены) и инструмент
  `tools/measure_rerank_depth.py` на чистом гибридном RRF глубины 20/50/100
  (10 вопросов RAGRAF): ни дешёвый feature-реранк (MRR 0.079→0.082 на 20,
  хуже на 50/100), ни английский cross-encoder `ms-marco-MiniLM-L-6-v2`
  (MRR 0.055/0.029/0.016, 50–119 мс/вопрос) не улучшают базу; существующей
  `rerank-second-pass` в коде нет (planned). Проверка
  `tests/test_rerank_depth.py` (18 свойств); документ
  `docs/03_implementation/RERANK-DEPTH.md`.
- **Абляция поиска по разделам (`section-search-ablation`, 7/10).** Модуль
  `src/ragraf/sectioneval.py` (Evidence@k, чужие в top-1, буст заголовков,
  голос секции, соседние чанки) и инструмент `tools/measure_section_search.py`
  на RAGRAF eval_docs (6), RAGRAF bench (10) и MD.Scribe (12): буст заголовков
  помогает документам (recall@1 0.167→0.333, MRR 0.458→0.597, чужих@1
  0.833→0.667) и нейтрален коду; голос секции ничего не меняет; соседние
  чанки поднимают Evidence@5 до 1.0, но вытесняют точные хиты; уровни
  `doc_search_levels` ухудшают ранжирование чанков (MD.Scribe MRR 0.444→0.166).
  По умолчанию не включено; префикс смоделирован бустом (без переиндексации).
  Проверка `tests/test_section_search_eval.py` (20 свойств); документ
  `docs/03_implementation/SECTION-SEARCH-ABLATION.md`.
- **Профили точности векторов (`vector-precision-profile`, 7/10).** Модуль
  `src/ragraf/vectorprecision.py` и инструмент
  `tools/measure_vector_precision.py` на 14 096 активных векторах (dim 384,
  rev-2228, хранение не менялось): f16 10.32 МБ (вдвое меньше), recall@10 1.0;
  int8 5.22 МБ (~4×), recall@10 1.0 на вопросах и 0.998 на self-query;
  binary 0.65 МБ ломает поиск (recall@10 0.28 / 0.485). Exact KNN против ANN —
  отдельная карточка `ann-threshold-measurement`. Проверка
  `tests/test_vector_precision.py` (19 свойств); документ
  `docs/03_implementation/VECTOR-PRECISION.md`.
- **Аудит попадания запрещённого имени в промпт
  (`denied-name-reached-prompt-audit`, 7/10).** Модуль
  `src/ragraf/deniedaudit.py` (унифицированный код отказа
  `scope_denied`/`edition_denied`/`feature_unavailable`/коды фактов, не
  раскрывающий существование; `refused_name_in_prompt` 1/0/NULL по вопросу,
  следу промпта `served_context`, схеме/примерам, когда они доступны);
  догоняющая колонка `usage_call.refused_name_in_prompt` через `ALTER TABLE` в
  `try/except`; `Facade._record` заполняет два поля, не записывая имена и
  значения. Область фактов ещё без `scope` (`fact-scope-isolation` planned);
  `refused.scope` уже читается. Проверка `tests/test_denied_name_audit.py`
  (24 свойства); документ `docs/03_implementation/DENIED-NAME-AUDIT.md`.

### Изменено

- **Второй проход реранка (`rerank-second-pass`, 6/10) — не оправдался, не
  подключён.** Замер `feature_rerank` по top-50 гибридных кандидатов на 7
  вопросах token-economy CONBAT и 10 вопросах RAGRAF (RAGRAF rev-2244, CONBAT
  rev-0024, настройки те же): CONBAT top-1 0/7→0/7, hit@5 0/7→0/7, MRR
  depth-50 0.0273→0.0420, токены 5513→4079; RAGRAF top-1 0/10→0/10, hit@5
  2/10→1/10, MRR depth-50 0.1052→0.0721, токены 9231→8492. Выигрыша в top-1
  нет, на RAGRAF ранжирование ухудшилось; поэтому настройка `search_rerank`,
  поле `rerank` в ответе и вызов из `search_hybrid`/`op_search` не заведены.
  Проверка `tests/test_rerank_second_pass.py` (6 свойств); документ
  `docs/03_implementation/RERANK-SECOND-PASS.md`.

## [0.38.0] — 2026-12-28

### Добавлено

- **Паритет бэкендов эмбеддера: отпечаток бэкенда в `vec_meta` и запрет
  смешивания.** `compute.backend_fingerprint(kind, device)` даёт
  детерминированный отпечаток (`onnx|device=cpu|onnxruntime=1.30.0`,
  `torch|device=cuda:0|torch=2.11.0+cu128|cuda=12.8|gpu=…`);
  `Embedder.last_backend_fingerprint` записывает бэкенд последнего кодирования.
  `vec_meta.backend` (DDL + догоняющая миграция) хранит отпечаток для новых
  векторов, копии наследуют отпечаток источника, переиспользованные строки
  сохраняют прежний, старые остаются NULL. `compute.parity_compare` измеряет
  минимальный косинус, максимальное расхождение координат и несовпадения
  соседей top-1/top-6 на тех же текстах; `embedding_parity` в `control.sqlite`
  хранит подтверждённые пары; `compute.parity_allows` (порог
  `PARITY_MIN_COSINE = 0.999`) гейтует смешивание: `op_search`/
  `op_doc_search_levels`/`op_doc_search` сбрасывают вектор запроса с названной
  причиной, когда бэкенд запроса отличается от бэкенда индекса без
  подтверждённой записи паритета (лексический поиск всё равно отвечает), а
  `indexer._build_lexvec` отказывается создавать новые векторы другим
  бэкендом без паритета (причина в `notes`). Инструмент
  `tools/bench_embedding_parity.py` мерит ONNX CPU, torch CPU и CUDA на одних
  текстах, называет llama.cpp/Vulkan недоступными в RAGRAF, а `--record`
  сохраняет пары. Проверка — `tests/test_embedding_parity.py` (43 свойства).
  Подробности — `docs/03_implementation/EMBEDDING-PARITY.md`.

- **Две ревизии входа и два замка записи (`code-docs-split`, срез 5).**
  Замки по входам: `Catalog.corpus_lock_path(category, inlet=...)` даёт
  `locks/<корпус>.code.lock` / `locks/<корпус>.docs.lock` (без входа остаётся
  прежний общий замок); `acquire_corpus_lock`, `release_corpus_lock`,
  `touch_corpus_lock`, `corpus_lock_info` и поле `inlet` в `lock_report`;
  `corpus_lock(category, inlets=...)` берёт замки входов по порядку и при
  отказе очередного снимает уже взятые. `watch.run_reindex(..., inlets=...)`
  держит только замок пересобираемого входа (`watch.check` выбирает его по
  `inlets_changed`), пути CLI index/reindex, ensure и панель берут оба.
  Две ревизии входа: `rev_history.inlet` (`code|docs|all`; миграция в
  `store.init_control`), карта `rev.json` `inlets: {code: rev-N, docs: rev-M}`
  (`ControlStore.inlet_revs`), `index_status.inlets.<вход>.rev` (снимок
  статуса 7 → 8); `ControlStore.reserve_rev` занимает номер ревизии атомарно,
  поэтому одновременные пересборки кода и документов не берут один `rev-NNNN`;
  пересборка только кода переносит вход документов (`Indexer._reuse_source`
  даёт `("code", донор)`, файлы документов не читаются, `_carry_code_rows(...,
  inlet="docs")` и `_carry_docs_layer` копируют таблицы документов). Там же:
  `Indexer.beat()` обновляет и замок корпуса, и `rev_history.heartbeat_at`,
  а `_progress` зовёт `beat()` — длинная стадия слияния связей CPG (замер
  1724 с) больше не даёт другому процессу закрыть живую ревизию как
  брошенную и перехватить «молчащий» замок. Проверка —
  `tests/test_inlet_revisions.py`, 41 свойство.

- **Doc-only пересборка без AST-прохода по коду (`code-docs-split`, срез 4).**
  Если с активной ревизии менялся только вход «документы»
  (`inlets.changed_inlets` даёт ровно `["docs"]`, донор `ready`, совпадают
  `config_hash` и `extractor_versions`), `Indexer.run` берёт строки кода у
  донора (`_code_reuse_source`, `_carry_code_rows`: file/node/edge/text_chunk/
  web_route; `_carry_code_chunks`: чанки кода из лексики донора для
  `_build_lexvec`) и пропускает разбор файлов входа «код» и блок `resolve`;
  числа разрешения имён — из покрытия донора. Живой замер: rev-2198 (обычный
  fast) 31.8 с, ast 8.412 с → rev-2199 (doc-only) 24.6 с, ast 2.960 с,
  resolve 0 с, счётчики графа совпали (1229/9792/153480). Проверка —
  `tests/test_doc_only_reuse.py`, 23 свойства.

- **Веса каналов по входам (`channel-weights-per-inlet`).** Веса каналов слияния
  (лексика, вектор, термины, имя символа) теперь задаются по входам
  (`lexvec.INLET_CHANNEL_WEIGHTS`, `inlet_channel_weight`,
  `override_channel_weights`, `search_hybrid(..., channel_weights=...)`);
  умолчания повторяют прежние общие значения (лексика 1.0, вектор 1.0,
  термины 0.8, имя 1.0) — поведение не изменилось. Инструмент
  `tools/measure_channel_weights.py` (объявлен в `tools/release/manifest.toml`,
  `oneoff_shipped_now` 367) померил `lex` 0 / 0.4 / 1.0 по входам на золотых
  наборах (rev-2194, k=5): код — hit@5 0.8125 при 1.0 против 0.5625 при 0.4/0
  (лексика обязательна); документы — hit@5 1.0 во всех вариантах, MRR
  0.50 → 0.75 → 0.87 по мере снижения веса лексики до 0. Умолчания не
  менялись; числа — в `docs/03_implementation/CHANNEL-WEIGHTS.md`. Проверка —
  `tests/test_channel_weights.py`, 39 свойств.

- **Замер бюджета документного чанка (`doc-chunk-vector-budget`).**
  `src/ragraf/docbudget.py`: `budgets(max_tokens)` (временный общий максимум
  бюджета, состояние восстанавливается в `finally`), `summarize` (`chunks`,
  `vector_partial`, доля, chars, `vector_chars`, `max_chunk_chars`, по видам),
  `rechunk` из сохранённых `document_node`, `compare_variants`. Инструмент
  `tools/measure_doc_chunk_budget.py` (объявлен в `tools/release/manifest.toml`,
  `oneoff_shipped_now` 366): на rev-2193 живой индекс — 5936 док-чанков и
  9 `vector_partial` (0.15 %); пересборка узловым путём: 1200 → 36 partial,
  950 → 0, 800 → 0 (+13 / +27 чанков). Outline-чанки Markdown/JSON используют
  `BUDGETS["section"][0] = 500` (2100 символов), поэтому максимум 1200→950 их
  не меняет. Проверка — `tests/test_doc_chunk_budget.py`, 14 свойств.

- **Имя документа в запросе (`named-doc-boost`).** Имя файла в запросе
  (`README.md`, `manifest.toml`, `src/ragraf/facade.py`) вырезается из
  векторного запроса (`docname.extract`), лексический запрос его сохраняет, а
  чанки названного файла получают `score` × 1.5 (`docname.boost`,
  пересортировка, `why` помечен «имя документа»). Фильтра нет: при ошибочном
  имени ничего не поднимается и выдача остаётся прежней (0 поднятых, состав и
  порядок не меняются). `extra.named_doc_vector_without` /
  `extra.named_doc_boost` называют факт; ошибка буста даёт только пометку в
  `limits`. Приманки: числа `1.2`, `v1.2.3` и `README.md.bak` — не имя файла.
  Проверка — `tests/test_named_doc_boost.py`, 24 свойства.

- **Позиция чтения в `bench_run` (`rank-buckets-and-read-position`).**
  Операция `bench_run` принимает `read_position` (CLI `--read-position`,
  MCP-параметр `read_position`, умолчание 1): значение прокидывается в
  `bench.run` и записывается в `config.read_position`, поэтому прогон с другой
  позицией виден в ответе и воспроизводится; `read_position <= 0` нормализуется
  к 1. Закрыта граница «позиция чтения в ответе bench_run фиксирована 1».
  Проверка — `tests/test_bench_harness.py`, 140 свойств (summarise/run
  read_position уже покрыты; 140/140).

- **Контракт вывода эмбеддера: pooling, роль-метки, окно, эталон
  (`embedding-pooling-contract`).** Операция `embedding_contract` (возможность
  `embedding-contract`, enterprise, важность 8): на контрольном наборе из трёх
  текстов измеряет `dimension`, `normalization` (норма 0.99..1.01),
  `determinism` (два вызова, cos ≥ 0.999999), `role_labels` ([Q]/[D] как
  обычный текст — контракт: НЕ добавлять метки) и `window` (текст длиннее 4000
  символов и он же, обрезанный, дают один вектор); эталон (округлённые
  векторы + sha256) в `control.sqlite.meta` (`embedding_contract`), `check`
  сверяет косинус (`ok`/`changed`/`no_baseline`), `record` перезаписывает
  эталон. CLI `query embedding_contract --action check|record [--threshold
  0.999]`, MCP `ragraf_embedding_contract`. Проверка —
  `tests/test_embedding_contract.py`, 18 свойств (приманки: чужая
  размерность, ненормированный вектор, недетерминированный эмбеддер, длина
  эталона, битая запись meta).

- **Манифест GGUF/llama.cpp эмбеддера и совместимость сборок
  (`gguf-embedder-manifest`).** Операция `embedder_manifest` (возможность
  `gguf-embedder`, enterprise, важность 9): закрытая схема манифеста
  (`ragraf.gguf-embedder-manifest/1`) — `gguf_sha256`, `projection_sha256`,
  `llama_build`, `tokenizer`, `special_tokens`, `role_labels` ([Q]/[D]),
  `pooling_query`/`pooling_doc`, `projection`, `window`, `dim`, `quant`;
  `validate()` называет каждую проблему, `fingerprint()` — sha256 канонической
  записи обязательных полей, `compatible()` сравнивает манифест индекса с
  манифестом запроса, `refusal()` даёт отказ смешивать сборки; сохранённый
  манифест живёт в `control.sqlite.meta` (`gguf_manifest`), `save=true`
  сохраняет валидный. CLI `query embedder_manifest --manifest <файл|JSON>
  [--save]`, инструмент `ragraf_embedder_manifest`. Проверка —
  `tests/test_gguf_embedder_manifest.py`, 43 свойства (приманки: нет поля,
  чужая schema, не-SHA-256, пустой квант, pooling вне списка, dim<=0/bool,
  пустые токены, role doc отсутствует, другой квант/сборка/pooling/sha/dim/
  метки, не объект, JSON-массив).

- **Проба дрейфа эмбеддера и паспорт сборки (`embedding-drift-probe`).**
  Операция `embedding_drift` (возможность `embedding-drift`, издание
  enterprise, важность 9): выборка чанков активной ревизии (`sample` 1..200,
  `seed`), пересчёт их текста текущей моделью и косинус против сохранённого
  вектора; вердикт `ok` / `drift` / `empty` / `unavailable`, минимальный и
  средний косинус, строки по чанкам. Паспорт сборки — модель, `model_version`
  (SHA-256 артефакта модели; та же короткая версия пишется в
  `vec_meta.model_version`), `artifact_sha256`, pooling, окно, backend — и
  последняя проба пишутся в `control.sqlite.meta`; в `index_status` (живая
  часть) видно `embedding.vector_state` = `ok` / `degraded` / `stale` /
  `unknown`. `lexvec` хранит реально кодированный текст в `vec_embed_text`
  (`semkey.embedding_key`), поэтому символ пробуется по смысловому ключу, а не
  по телу; у прежнего индекса без этой таблицы символы пропускаются, а не дают
  ложный дрейф. Длинный запрос (>4000 символов окна) назван в `limits`, а не
  обрезан молча. Проверка — `tests/test_embedding_drift.py`, 33 свойства
  (приманки: чужая сборка, чужая размерность, прежний индекс, чужая ревизия,
  битая запись meta).

- **Группы вопросов: аутентичные формулировки считаются отдельно
  (`authentic-phrasing-eval-group`).** Необязательное поле `group` у вопроса
  (slug `[a-z0-9][a-z0-9_-]{0,31}`, по умолчанию `synthetic`, если поля нет)
  помечает вопросы, написанные так, как пишет пользователь, — они сохраняются
  дословно (только внешняя полоса в `normalise`). `rows[].group` несёт группу,
  `summary.groups` и `summary.by_group` дают `n`/`judged`/`unknown`/`hit`/
  `partial`/`miss`/`hit_share` по группе, чтобы аккуратные заготовки не
  прятали грубые вопросы; `paired_bootstrap`, `paired_sign_test` и
  `compare_runs` принимают `group=…` и фильтруют до счёта. У вопроса без поля
  ключа нет, поэтому `set_sha256` существующих наборов не сдвигается
  (`bench/eval.yaml` остаётся `50e63e7e4704…`). Проверка —
  `tests/test_bench_harness.py`, 120 свойств (22 новых).

- **Ранговые корзины и точность на позиции чтения
  (`rank-buckets-and-read-position`).** `bench.rank_bucket(rank)` отображает
  ранг в `1` / `2-3` / `4-10` / `miss` (None, 0, >10, не число — `miss`), а
  `bench.rank_buckets` строит по ним гистограмму; в сводке —
  `by_kind.definition.file_rank_buckets`, `by_kind.feature.rank_buckets` и
  общий `rank_buckets`. `judge_passage` теперь пишет `metrics.answer_at_chunk` —
  наименьший префикс хитов, уже содержащий ответ (или None), — а
  `summarise(rows, k, read_position=1)` сообщает `precision_at_read_position`
  по видам (definition/file_rank, feature/rank, passage/answer_at_chunk; у
  callpath позиции нет) и общую; старые строки passage без поля пропускаются,
  а не считаются промахами. `run(..., read_position=…)` прокидывает позицию;
  сигнатура операции `bench_run` не менялась (позиция 1 в ответе). Живой
  прогон на `bench/eval.yaml`: rank_buckets {1: 3, 2-3: 4, 4-10: 2, miss: 5,
  total: 14}, точность на позиции 1 — definition 28.6 %, feature 14.3 %,
  общая 21.4 %. Проверка — `tests/test_bench_harness.py`, 140 свойств
  (20 новых).

- **Сигнал дрейфа источника у фактов (`stale-model-drift-signal`).** Факт
  сообщает, изменился ли источник, из которого он записан, с `stated_at`:
  `stale=true`, когда файл из `provenance.source_ref` имеет mtime позже
  `stated_at` (причина называет изменение) или файла больше нет, `stale=false`,
  когда файл на месте и не новее (проверено на деле), и `stale=null` с
  причиной, когда проверить нельзя (внешний URL, пустая ссылка, нет
  `stated_at`, корень корпуса неизвестен). Суффикс `:line`/`:start-end` у
  ссылки срезается до проверки. Считается в `FactStore._row_to_fact` для обоих
  путей recall; поля `stale`/`stale_reason` добавляются, новых операций нет.
  Проверка — `tests/test_fact_source_stale.py`, 13 свойств.

- **Поля телеметрии памяти (`memory-telemetry-fields`).** Журнал вызовов
  (`usage_call`) получает два добавляемых столбца: `mem_expired_hidden`
  (просроченные факты, скрытые в ответе памяти, NULL, когда не измерено) и
  `mem_refused_code` (машинный код отказа своим полем, из `refused.code` или
  `FactError: <code>:`; значения фактов и секреты не пишутся). В сводке
  `usage` появляется блок `memory`: вызовы recall/отвечено/пусто/empty_rate,
  p95 по ближайшему рангу, отказы по кодам, всего скрыто просроченных,
  `extracted` (успешные `fact_store`) и `confirmed` (успешные `fact_observe`)
  как два разных числа, top-10 аргументов recall с долей попаданий,
  распределение TTL-классов активных фактов (`fact.ttl_class` теперь
  сохраняется), подтверждённые факты (`observations >= 2`) и `not_recorded`,
  называющий `review_state`/`scope` как поля, которых ещё нет в модели фактов.
  `usage` печатает блок; `usage --json` несёт его под новым ключом. Проверка —
  `tests/test_memory_telemetry_fields.py`, 28 свойств.

## [0.37.0] — 2026-12-27

### Добавлено

- **Парный знаковый тест на перевёрнутых вопросах
  (`paired-sign-test-ranks`).** `bench.paired_sign_test(rows_a, rows_b,
  level=0.05, split="all", by_fact=True)` сообщает, сколько единиц выросло,
  упало или не изменилось между двумя прогонами, исключает ничьи из
  знаменателя (`n_effective = up + down`) и считает точное двустороннее
  биномиальное p-значение (без нормального приближения: 5 вверх / 0 вниз —
  всё ещё шум при p=0,0625, 6 / 0 значимо при p=0,03125). Единица — вопрос
  (повторы усредняются, `unknown` исключён); перефразировки одного факта (тот
  же `kind` и записанный `expected`) схлопываются в одну единицу до сравнения
  (`unit="fact"`). `compare_runs` теперь несёт `sign_test` рядом с
  `same_set`/`rev` внутри `bootstrap`, так что `bench_run --baseline` отдаёт
  его без новых операций. Проверка — `tests/test_bench_harness.py`, 98 свойств
  (17 новых: 6/6, 5/5, симметрия вниз, 4/1, ничьи долой, варианты факта,
  unknown/пусто, уровень, split, compare_runs, детерминизм).

## [0.36.0] — 2026-12-26

### Добавлено

- **Гейт обоснования графа: обход идёт только для того вида вопроса, которому
  он нужен (`graph-justification-gate`).** До графового канала `route_question`
  различает вид вопроса правилом, а не настройкой и не моделью: `single_fact`,
  `chain`, `summary` (`routing.question_kind`, `routing.graph_gate`). На единичном
  факте графовый канал НЕ вызывается — ответ идёт плоским гибридным поиском,
  отказ назван: `graph_skipped: {reason: "single fact, chain length 0"}`. На
  цепочке канал используется (`walk: true`, `hop_budget: 3`, операции
  `callers`/`callees`/`impact`); при заданном `entity` (новый необязательный
  параметр `op_route_question`, CLI `--entity`, MCP `ragraf_route_question`) гейт
  проходит граф вызовов тем же `_bfs`, что и `callers`, и возвращает
  `graph.walk {entity, direction, hop_budget, path_length, count, nodes [...]}` и
  строку `limits`. На сводке обход пропускается намеренно: каналом служат
  `communities`/`repo_map` (`walk: false`, `hop_budget: 0`). Цепочка без `entity`
  или с неизвестным символом отвечает `walk.found=false` и причиной, маршрут при
  этом остаётся `found=true`. Замер на CONBAT (10 вопросов трёх видов, rev-0024):
  по видам — single_fact: гейт 4/4, flat top-1 4/4, граф не вызывался (0 мс),
  решение 1 мс; chain: гейт 3/3, граф достигает цели 3/3 (средний хоп 1.3, 41 мс)
  против flat top-1 2/3 (365 мс); summary: канал назван 3/3 (0.2 мс). Попутно
  найден соседний дефект §4a: `search mode=code` брал `limit*3` кандидатов до
  фильтра material, и документы о тех же словах теснили код (R10 давал 2 хита
  вместо 3); теперь `mode=code` берёт пул фильтра видов чанков
  (`max(limit*20, 200)`): code найден 8/10 → 9/10, `auto` без изменений.
  Поверхность: 119 операций, 126 инструментов, 34 возможности, отпечаток
  `9f410a2a1030`. Проверка — `tests/test_graph_gate.py` (67 свойств),
  `tests/test_search_code_fetch.py` (6 свойств), `tests/test_routing.py` 28/0.
  Документ — `docs/03_implementation/GRAPH-GATE.md`.

- **Память фактов: append-only `superseded` плюс счёт наблюдений N
  (`memory-append-only-superseded-n`).** Правило, переписанное трижды с
  переворотом между верным и неверным, лечится append-only + superseded; правило
  одного прогона обязано нести N и храниться как «одно наблюдение» — N=1 это
  гипотеза, а не закон. У памяти фактов RAGRAF уже были append-only история и
  связи superseded; не хватало счёта N. Добавлено: колонка `observations` в `fact`
  и `fact_history` (догоняющая ALTER-миграция, старые факты получают N=1);
  append-only журнал наблюдений `fact_observation` (строка на наблюдение со своим
  провенансом; только INSERT; миграция забэкфилливает одно наблюдение старым
  фактам из их провенанса); новая операция `fact_observe` (фасад, CLI
  `query fact_observe`, MCP `ragraf_fact_observe`) подтверждает АКТИВНОЕ
  утверждение: значение не меняется, версия v → v+1, N → N+1, прежняя версия
  уходит в `fact_history` со своим N (`action=observed`,
  `superseded_by="{id}:v{v+1}"`), наблюдение пишется в `fact_observation`,
  провенанс активной строки — последнего наблюдения; `expected_version` — CAS
  (при расхождении `version_conflict`); TTL не продлевается и истёкший факт не
  оживляется; новое значение — это `fact_replace`/`fact_supersede`, счёт N
  начинается с 1. Каждый факт несёт `observations` (N), `strength`
  (`single_observation` при N=1, иначе `multiple_observations`) и
  `observation_note` («одно наблюдение (N=1 — гипотеза, не закон)» /
  «подтверждено наблюдениями: N») в store, observe, replace, recall, asof и
  timeline; `fact_history` отдаёт N каждой версии плюс `observation_rows`;
  `fact_export` добавляет `observation_log` и `total_observations`; `fact_erase`
  удаляет и строки журнала. Провенанс наблюдения проверяется по виду источника;
  правила уверенности остаются за утверждением. Возможность `memory-facts` (Pro)
  прежняя; поверхность: 120 операций, 127 инструментов, 28 подкоманд, 34
  возможности, отпечаток `67323cb169ae`. Проверка —
  `tests/test_fact_observations.py` (49 свойств). Документ —
  `docs/03_implementation/FACT-OBSERVATIONS.md`.

- **Источник входа в записи вызова: ревизия и хэш прочитанного
  (`input-source-in-intent-record`).** Третье измерение записи вызова, кроме
  протокола и эффекта: какой документ, на какой ревизии и с каким хэшем был
  прочитан, когда агент принимал решение. `usage_call` (control.sqlite) получает
  колонку `input_source` (догоняющая ALTER-миграция; старые строки NULL — «не
  записано», не ошибка): JSON `{rev_id, corpus_hash, count, unresolved, truncated,
  docs[{path, sha256, rev_id, in_index}]}`. Идентификатор документа — путь, реально
  выданный в ответе (`path`/`source_path`/`doc_path`, глубина 6, дубли
  схлопнуты); ревизия — `rev_id` конверта и `corpus_hash` активной ревизии;
  хэш — `graph.file.sha256` той ревизии, а не текущего файла на диске. Путь,
  которого нет в `file` ревизии (соседний корпус, не проиндексирован),
  считается в `unresolved` и не выдаётся за документ с пустым хэшем; нет путей
  (отказ, `found=false`, операция без путей) — NULL, источник не выдумывается.
  Потолок: 25 документов и 4000 символов JSON, `truncated=true` при превышении.
  Собирается в `Facade._input_sources` из `Facade._record`; `Telemetry.summary`
  сообщает `input_source_calls`. В журнал идут только пути, ревизия и sha256 —
  ни содержимого документов, ни аргументов. Поверхность не менялась: 120
  операций, 127 инструментов, 34 возможности, отпечаток `67323cb169ae`. Проверка —
  `tests/test_input_source_journal.py` (25 свойств). Документ —
  `docs/03_implementation/INPUT-SOURCE-JOURNAL.md`.

### Исправлено

- **Проход статического анализа по `src/ragraf` (`python-review`: ruff → bandit →
  pylint → mypy → ruff format).** Весь пакет прогнан одной цепочкой; реестр
  находок уменьшился с 1255 до 816 (ruff 290 → 0, pylint 86 → 16, mypy 369 → 311,
  bandit 364 → 344, format 146 → 145), остаток — известный baseline (ратчет):
  новая находка валит проверку. Убрано и исправлено: отсутствующие импорты в
  аннотациях (`Any`, `Path`, `sqlite3` и др.; 13 ruff F821 + 12 mypy
  name-defined), переопределённые функции и дублирующиеся ключи словарей
  (`cpg.parse_calls_export`, `analysis.alive_files_total`,
  `settings.dedupe_report`), недостижимый код после `return` в `lexvec`, дубль
  докстринга модуля в `evidence_graph`, `raise … from` внутри `except` (25),
  `zip(..., strict=…)` (10), неиспользуемые импорты и переменные, порядок
  импортов, `datetime.UTC`/`collections.abc`. Безопасность:
  `hashlib.sha1(…, usedforsecurity=False)` (8 мест), разбор XML-контейнеров
  Word/Excel/PowerPoint/EPUB переведён на `defusedxml` (B314/B405; зависимость уже
  была объявлена), `os.system("icacls …")` в `vault.py` заменён на
  `subprocess.run([...])` (B605). Сигнатуры операций, поля ответа и отпечаток
  поверхности не менялись (120 операций, 127 инструментов, 34 возможности,
  `67323cb169ae`); проверки — набор core 179/183 (4 провала окружения названы в
  прогоне), доктрина 57/0/0, повторный прогон цепочки — 0 новых находок.

## [0.35.0] — 2026-12-26

### Добавлено

- **Бюджет ответа: объявленный потолок токенов и видимый расход для операций
  чтения (`answer-budget`).** Пять операций чтения (`search`, `symbol`, `code`,
  `callers`, `live_read`) теперь объявляют потолок токенов (tiktoken
  `o200k_base`) и возвращают `budget {limit, used, truncated, reason}` вместе с
  результатом: `used` — число токенов JSON `result`, который получает агент,
  метод подсчёта всегда назван (`tiktoken=o200k_base` или `approx:chars/4` без
  tiktoken). Сверх потолка ответ режется детерминированно по рангу — префикс
  списка (`search`/`symbol`/`code`, `items` у `callers`, ведущие строки текста
  `live_read`); ни один элемент не режется посередине; `kept`, `omitted`,
  `omitted_unit` и `rest` называют, сколько отброшено и как получить остальное.
  `full=true` / CLI `--full` снимает потолок (`truncated=false`); ответ
  `answer_mode` не режется; отказ несёт `used=0`; ошибка подсчёта не забирает
  ответ — она названа в `limits`. Потолки взяты из замера, а не на глаз:
  `tools/measure_answer_budget.py` на фиксированном наборе
  `tools/data/answer_budget_ragraf.json` (10 вопросов, корпус RAGRAF) и
  `tools/data/answer_budget_conbat.json` (7 вопросов, корпус CONBAT) даёт
  максимум нормального ответа на операцию, а потолок — этот максимум,
  округлённый вверх до 500: search 5500, symbol 3000, code 20000, callers 3500,
  live_read 6000 — так нормальные вызовы целы, а режется только аномальный
  вывод. `--check` сверяет объявленные потолки с замером. Параметр `full`
  добавлен в сигнатуры четырёх операций и схемы MCP; поверхность: 119 операций,
  126 инструментов, 34 возможности, отпечаток `ef63997a1f16`. Проверка —
  `tests/test_answer_budget.py` (74 свойства). Документ —
  `docs/03_implementation/ANSWER-BUDGET.md`.

- **Кроп визуальных доказательств документа: страница, диапазон листа, слайд,
  таблица (`doc_crop`).** Адрес `file:line` проверяем для кода и почти бесполезен
  для таблицы, слайда или скана, где значение видно только на картинке. Операция
  `doc_crop` (инструмент `ragraf_doc_crop`, возможность `visual-evidence`,
  Enterprise, важность 8) возвращает PNG-кроп по тому же локатору документного
  слоя, что и `doc_get`: страница PDF (`path:page=N`; с `quote` — кроп вокруг
  прямоугольника, найденного `search_for`, иначе вся страница с причиной, когда
  цитаты нет или у страницы нет текстового слоя), диапазон листа Excel
  (`path:sheet=Name[!A1:C5]`; раскладка Pillow по значениям ячеек записывает
  границы каждой ячейки и кропает по записанным границам — названо, что это не
  движок Excel), слайд PowerPoint или таблица слайда (`path:slide=N`,
  `path:slide=N#table=M`; геометрия фигур), таблица Word (`path:table=N`; сетка
  по строкам), изображение (`path:image`). Кроп ложится в
  `.ragraf/crops/<sha20>.png` (каталог состояния, вне `corpus_hash`); ключ
  детерминирован, повторный вызов возвращает тот же файл и те же байты;
  `inline=true` добавляет `data:image/png;base64,...`. `doc_get` подсказывает
  `visual_evidence` для кропаемых адресов. Нет библиотеки-рендерера,
  неподдерживаемая форма или отсутствующая единица отвечают машинным кодом и
  причиной; на не-Enterprise изданиях — `EditionRefusal`. Новые зависимости
  необязательны: `visual = [pymupdf>=1.24, pillow>=10]`. Поверхность: 119
  операций, 126 инструментов, 34 возможности, отпечаток `3cb8055c3f28`.
  Проверка — `tests/test_visual_crop.py` (77 свойств). Документ —
  `docs/03_implementation/VISUAL-EVIDENCE.md`.

- **Кэш ответов привязан к ревизии индекса и сборке.** `answer` теперь смотрит
  таблицу `answer_cache` в `control.sqlite` с ключом
  `sha256({op:"answer", args:{question, mode, limit, max_passages}, rev_id,
  code_fingerprint, exact_only})`; `code_fingerprint` —
  `mcp_server.build_fingerprint()`. Попадание возвращает сохранённый конверт
  (`result`, `found`, `limits`, `stale_warnings`, `provenance`, extras вроде
  `served_context`, `faithfulness`, `llm`) без поиска и вызова модели —
  побайтово как путь промаха, кроме поля `cache {hit, key_rev, age_s,
  exact_only}`; кэшируются только принятые ответы (`found` и `result.ok`),
  отказы — нет. `answer_cache_put` удаляет строки других ревизий (переиндексация
  сбрасывает весь кэш) и держит не больше 200 строк; битая строка кэша или
  ошибка ввода-вывода — промах (полный путь работает) и никогда не ломает
  ответ. Вопросы с идентификатором или литералом помечаются `exact_only=true`;
  семантического сопоставления нет (названная граница). Проверка —
  `tests/test_answer_cache.py` (50 свойств); параметры и `returns` у `answer`
  прежние, отпечаток поверхности `d755c035b7da`. Документ —
  `docs/03_implementation/ANSWER-CACHE.md`.

- **Реестр сверяется с фактическим индексом (`catalog_mismatch`).** После
  прогона `ensure` сравнивает запись реестра с последней готовой ревизией графа
  (`rev_id`, `corpus_hash`, `file_count`, `node_count`, `edge_count`,
  `capability`). Расхождение ставит `status=catalog_mismatch` с названными
  полями, помечает запись реестра `catalog_status=catalog_mismatch` +
  `catalog_note` и никогда не отменяет индексацию; `catalog.summary()` /
  `ragraf catalog` показывают дату и триггер последнего прогона и строку учёта;
  `ragraf_context` сообщает ревизию реестра против диска в
  `catalog_consistency` с предупреждением об устаревании. Проверка —
  `tests/test_registry_index_consistency.py` (26 свойств).

## [0.34.0] — 2026-12-25

### Добавлено

- **Метрики поиска по провенансу (в духе RAGAs, без LLM-судьи).** Измерение
  quality-loop получает блок `retrieval` с тремя детерминированными метриками по
  обоим слоям: **Context Relevance** (доля топ-k хитов, чей адрес принадлежит
  эталону вопроса — для слоя кода `bench/eval.yaml` и нового `bench/eval_docs.yaml`,
  6 документных вопросов с ожидаемыми путями и дословными доказательствами),
  **Evidence Recall** (символ определения / вызывающие callpath / пути функции /
  фразы доказательств документа по нормализованному токенному recall ≥ 0,8) и
  **Faithfulness** (доля адресованных хитов, разрешающихся в существующую непустую
  строку корпуса, ожидаемый символ для вопросов определения). `quality_suite`
  передаёт фасад как `ops`; без него блок `ok=false` с причиной. `retrieval`
  исключён из `digest` (как `cases`, C7); `quality_diff` сообщает
  `retrieval_changed` и считает изменение на одной ревизии «расхождениями».
  Проверка — `tests/test_retrieval_metrics.py` (45 свойств). Документ —
  `docs/03_implementation/RETRIEVAL-METRICS.md`.

- **Пассажи-контур для Markdown и JSON.** Раздел, влезающий в бюджет раздела
  (`docchunk.BUDGETS["section"][0]`, 500 токенов → 2100 символов, 120 строк), —
  один пассаж с адресом `path:start-end` и оценкой важности; крупный раздел
  делится по подзаголовкам, ещё более крупный лист — по строкам; большой
  JSON-документ делится по членам верхнего уровня (ключи объектов или элементы
  массивов; скобки и запятые внутри строк и вложенность границы не двигают).
  Важность — детерминированная функция структуры: уровень заголовка Markdown L:
  `1.0 − 0.15·(L−1)` (H1 1.0 … H6 0.25), преамбула/без заголовков 0.5, член
  верхнего уровня JSON 0.9 — хранится в `chunk_map.importance REAL` с догоняющей
  миграцией (`LexVecStore._migrate_doc_role`); чанки кода и бесструктурные окна
  остаются NULL. Документный слой держит те же пассажи (`document_chunk`:
  `kind="section"`/`"record"`, `heading_chain`, `part_of`, `provenance.reader`),
  поэтому `doc_search`/`doc_get` разрешают адрес, а `doc_validate` чист.
  Проверка — `tests/test_outline_passages.py` (47 свойств). Замер (§4a, CONBAT
  без изменений): RAGRAF `mode=code` 7/10 → 8/10 (= база 0.21.0), `mode=auto`
  нашёл 6/10 до и после (6 < 7 базы — было и до правки; auto ранжирует смешанно,
  mean 3,5 → 4,67 — названо в карточке). Документ —
  `docs/03_implementation/PASSAGE-OUTLINE.md`.

- **Доработка по кругу 2 A/B: честный `dead_code`, точный `symbol` первым и
  полный журнал замера.** По сравнению MD.Viewer.Windows, круг 2 (8 идей):
  `dead_code` классифицирует кандидатов по уверенности — файл, на СИМВОЛЫ
  которого есть входящие рёбра из других файлов, — `alive` (WindowChrome.cs:
  19 рёбер из 8 файлов; MathNodes.cs: 171 ребро из 6 файлов;
  Localization.De/Es/Hi/Zh.cs: partial-класс L, вызов из switch T),
  partial-класс без связей на символы — `possibly_dead` с причиной, и только
  остальное — `dead`; символы делятся так же (override / конструктор /
  обработчики `On…` и упоминания имени в тексте других файлов уходят в
  `possibly_dead`). Ответ по умолчанию компактный (счётчики по уверенности +
  первые кандидаты с `path:line`, 7 913 символов на MD.Viewer rev-0001 вместо
  55 975; запрос назван в `query`); `full=true` / CLI `--full` возвращает
  полные записи и все списки (весь вызов — с 167 925 до ~2×7,9 тыс. символов).
  `symbol` ставит точное совпадение первым (полное имя → имя типа → имя
  символа → основание имени файла), а при более чем 10 попаданиях отдаёт
  точный элемент полностью и остальные строками `name — kind — path:line` с
  «ещё M» и пометкой о неточном совпадении (`symbol Cli` на MD.Viewer
  rev-0001: 50 попаданий, 3 979 символов measure вместо 36 204);
  `--full`/`--limit` управляют списком. `measure.record` хеширует канонический
  JSON args+kwargs в `args_digest`, добавляет читаемую `args_label`
  (например `detail=compact; budget_tokens=500`), пишет явный признак
  `no_args` для вызова без аргументов и `phase_source`/`query_id_source`
  (cli/env/none); `facade._record` берёт аргумент журнала и из kwargs.
  Отдельная доля `query_id_conformance` (Qnn или `named:`) отчитывается рядом
  с `journal_completeness`, а «-» и свободный текст перечисляются в
  предупреждениях; `ab_audit --allow-label` принимает свободные метки.
  `replaces` теперь только проверенная замена (факт найден и
  `facts_with_span>0`); `replaces_claimed` хранит заявленную, `usage` отдаёт
  оба счётчика и `replacing_output_chars` по проверенным (круг 2: 26 из 29
  вызовов, 73 953 из 73 959 символов; пустые `references`/`symbol` —
  `found=false`, `replaces=0`). Новый `tools/ab_metrics.py` считает блок
  метрик A/B из `measure.jsonl` + `control.sqlite` + `phases.jsonl` + логов +
  git (фикстура: calls 50, chars 350 860, tokens 113 037,
  facts_with_file_line 813, usage_call 48, сборок 16, коммитов 18,
  добавлено 27). `tools/ab_audit.py` трактует `tokens_total: null` как «не
  назван», принимает руку без `measure.jsonl` как `not_applicable`
  (A/no-ragraf), если её metrics не заявляют RAGRAF, считает только парные
  интервалы фаз (REPORT 20,802 с, не 502; A P1 975,5 с, end-без-start
  перечислен), предупреждает о фазах с 0 вызовов (P2/P3) и паузах без
  вызовов и сверяет `metrics.json` с журналом (ловит `facts_with_file_line=0`,
  `phases.report=502`, `builds.attempts=0`, `files.created=0`). Тесты:
  `tests/test_dead_code_candidates.py` (20), `tests/test_symbol_multi_hit.py`
  (16), `tests/test_ab_metrics.py` (29), `tests/test_ab_journal_v2.py`
  расширен до 96 свойств.

## [0.33.0] — 2026-12-24

### Исправлено

- **Навык, справка CLI и семантика телеметрии приведены к фактическому CLI
  (`skill-help-telemetry-sync`, `usage-agent-filter-flag`).** Навык
  `ragraf-core` обещал `ensure <каталог>` с падением `ConfigError` — теперь
  проходит (конфиг ищется в реестре и каталоге конфигов, битая запись реестра
  чинится). Навык и `reference/operations.md` говорят, что `freshness` только
  читает (`read_only=true`, `stale_reason`, `recommendation`) и пересобирает
  только явным `freshness --reindex` (или `ensure`/`reindex`), называют
  `repo_map.detail` `compact`, различают `replacing_output_chars` (факт
  вывода заменяющих вызовов) и `replaces_candidates_chars` (кандидаты, НЕ
  факт экономии), помечают `est_lines_not_read` ОЦЕНКОЙ, упоминают
  `RAGRAF_MEASURE` в A/B и фильтр `usage --agent AutoClaw`. У `usage` появился
  алиас `--agent-name` и `--json`; неизвестное имя агента теперь выходит с
  кодом 2 и подсказкой со списком известных, а не молчаливыми нулями. Новый
  grep-инвариант `tests/test_skill_help_sync.py` (26 свойств) падает при
  расхождении навыка/справки с кодом; `tests/test_usage_agent_filter.py`
  (14 свойств) покрывает фильтр; копии навыка синхронизированы (осмотрено 36,
  находок 0). Документ — `docs/03_implementation/SKILL-HELP-SYNC.md`.

- **Лёгкий профиль корпуса (`index.light_profile`) и смета размера до
  индексации.** В замере A/B `.ragraf` занимал 153,9 МиБ (graph 44,8 +
  lexvec 106,35) на ~300 файлах. `index.light_profile: true` (или `--light`
  у `index`/`reindex`/`ensure`) отключает векторный слой для ВСЕХ путей
  индексации: на пробе MD.Viewer.Windows 1.7.0 (244 файла) `.ragraf` 71 МиБ
  (index 45 МиБ: graph 19,8 + lexvec 27,3 + остаток cpg 23), лексический
  `search` и `symbol` работают, `vectors_indexed=0`/`vector_available=false`
  названы; `coverage.vector_layer` считается по фактическим векторам
  (`created+reused`). `preflight.scan()["size_estimate"]` отдаёт
  `light_mb`/`full_mb`/`light_saves_mb`/`basis`/`method` (линейная ОЦЕНКА от
  замера на 244 файлах). Умолчание — полный профиль. Проверка —
  `tests/test_index_light_profile.py` (19 свойств). Документ —
  `docs/03_implementation/LIGHT-PROFILE.md`.

- **Доля повторяющихся имён: разбивка по источникам и `artifacts/` в
  базовых исключениях.** В снимке A/B 126 из 235 путей (53,6 %) имели
  повторяющиеся имена: 101 файл — из `artifacts/` (старые пакеты docs в
  `.gitignore`, но не в exclude корпуса). Текущий клон MD.Viewer.Windows 1.7.0
  даёт 2 из 244 (0,8 %, `Program.cs×2` в `src/`), поэтому предупреждение на
  свежем клоне не воспроизводится. `CorpusScan.repeated_name_share` отдаёт
  `by_dir`; `ensure` печатает «источники: docs/×1, wiki/×1» и называет
  `artifacts/`; `artifacts/` добавлен в `DEFAULT_EXCLUDES`/`EXCLUDE_DIRS` (в
  CONBAT — 8 файлов zip/png/txt/md, кода нет, теперь вне корпуса). Произвольный
  `.gitignore` намеренно не разбирается — прочие каталоги через `query excludes
  add` (работает до индекса). Проверка — `tests/test_duplicate_paths_share.py`
  (11 свойств). Документ — `docs/03_implementation/DUPLICATE-PATHS.md`.

- **Retrieval-факты отделены от диагностических пунктов; span_ratio;
  компактный repo_map; p95 nearest-rank.** В замере A/B было 183 «факта» /
  43 span (hit_rate 74,2 % по `fact_count > 0`, рос от `index_status` 29
  пунктов и `task_stats` 8/10/10), `repo_map` 65 фактов / 11 span, а p95
  1180.777 при nearest-rank 7033.479. `telemetry.DIAGNOSTIC_OPS` перечисляет
  отчётные операции; `Telemetry.summary` и `feedback.collect` отдают раздельно
  `retrieval_calls`/`diagnostic_calls`/`retrieval_facts`/
  `retrieval_facts_with_span`/`diagnostic_items`/`span_ratio`, а `hit_rate` =
  retrieval-вызовы с `facts_with_span > 0` / retrieval-вызовы (диагностика не
  входит; старое определение — `calls_with_any_fact`). `p95_ms`, `median_ms`,
  `max_ms` считаются `percentile_nearest_rank` (реальное наблюдение, без
  интерполяции; имя метода — в `p95_ms_method`). `repo_map
  detail="compact"` отдаёт только `path`/`line`/`symbols` (без `top` и
  `top_centrality`), каждый факт со ссылкой; CLI/MCP принимают
  `normal|deep|compact`. Проверка — `tests/test_fact_count_vs_span.py`
  (28 свойств). Документ — `docs/03_implementation/FACT-SPAN.md`.

- **Счётчики ревизии — из одного источника.** В замере A/B журнал
  индексатора для rev-0001 давал `nodes=2242, edges=13304`, а `rev_history` —
  `2906/13116`; snapshot rev-0005 — `coverage.edges_stated+derived=14947`
  против `edge_kinds.total=14802`. Теперь `report.files/nodes/edges` равны
  запечатанным табличным числам (`actual_files/unique_nodes/actual_edges`),
  а `_write_coverage` считает `symbols`, `edges`, `edges_stated`,
  `edges_derived` из таблиц `node`/`edge` (тот же источник, что `edge_kinds` и
  `rev_history`). `indexer.revision_counter_check` сверяет coverage, общий итог
  рёбер и `rev_history`; `index_status.result.counter_check` (версия снимка 7)
  при расхождении добавляет предупреждение в `limits` и `quality.problems`;
  CLI `status` и `check` печатают счётчики и говорят, совпадают ли они.
  Проверка — `tests/test_revision_counters.py` (16 свойств). Документ —
  `docs/03_implementation/REVISION-COUNTERS.md`.

- **Два разных числа: `replaces_candidates_chars` и
  `replacing_output_chars`.** В замере A/B `sum(replaces_chars)` = 1 324 497
  читалась рядом с replacing-оценкой 23 271 (различие в 57 раз), а «517 строк»
  было производной 23271/45, не измерением. `Telemetry.summary` теперь отдаёт
  `replaces_candidates_chars` (`SUM(replaces_chars)` — кандидаты, НЕ экономия)
  и `replacing_output_chars` (`SUM(result_chars) WHERE replaces = 1`), с
  `*_formula`, `field_aliases`, `baselines` (4 символа/токен, 45 символов/строка)
  и `assumptions`; у `est_lines_not_read` есть `est_lines_not_read_means`
  («ОЦЕНКА (не измерение): replacing_output_chars / 45») и
  `est_lines_not_read_label="оценка"`. `feedback.collect`/`render`,
  `analytics.export_payload` и CLI `usage` печатают оба имени с формулами;
  строки `by_kind`/`by_task` помечены «(оценка)». Проверка —
  `tests/test_replaces_chars_names.py` (24 свойства). Документ —
  `docs/03_implementation/REPLACES-CHARS.md`.

- **`freshness` по умолчанию только читает; переиндексация — явным флагом.**
  После замера A/B `freshness --force` переиндексировал корпус внутри вызова
  (11,84 с и 7,03 с; rev-0004→5→6) и ломал R3 аудита (`rev_before ==
  rev_after`). `op_freshness(force=False, auto_reindex=False, reindex=False)`
  теперь только сверяет (`watch.check(auto_reindex=False)`): устаревший
  корпус даёт `stale=true`, `stale_reason`, `recommendation` и
  `read_only=true` без изменения индекса и `rev_history` (< 1 с на малом
  корпусе). Явный `query freshness --reindex` (с `--force`) пересобирает и
  возвращает `reindex_seconds`, `rev_before`, `rev_after`, `rev_change`; в
  A/B-режиме событие `freshness_reindex` (phase, query_id, новая ревизия, ms)
  дописывается в `measure.jsonl`. `index`/`reindex`/`ensure` остаются явными
  командами пересборки. Проверка — `tests/test_freshness_read_only.py`
  (25 свойств). Документ — `docs/03_implementation/FRESHNESS-READ-ONLY.md`.

- **Служебные каталоги агента вне первого индекса; `excludes` работает до
  первой сборки.** Первый индекс A/B включил `.ghagent` (11 markdown;
  rev-0001 235 файлов → 224 после `excludes add`), а `excludes add` до первой
  сборки отказывал «нужен существующий индекс». `DEFAULT_EXCLUDES` и
  `init_corpus.EXCLUDE_DIRS` дополнены `.ghagent`, `_work`, `BASE`, `.tmp`
  (`.work`, `_ab`, `_ab-*` уже были) — свежий клон их в первый `index` не
  берёт. CLI-операция `excludes` без `graph_db`/`lexvec_db` идёт путём
  `facade.excludes_preindex` / `_excludes_apply` (та же логика, что у
  `Facade.op_excludes`: эффект, отказ на файлы кода без `force`, запись
  настроек). Доля путей с повторяющимся именем файла печатается до индексации.
  Проверка — `tests/test_exclude_agent_dirs.py` (21 свойство). Документ —
  `docs/03_implementation/EXCLUDES.md` §7.

- **Тестовые сессии гейта изолированы от `task_stats`.** В замере A/B 63
  решения тестовых сессий (`test-cli-plugin`, `ragraf-preflight`, `t-1`,
  `t-3`: `index_unused_warn` 35, `stale_index` 28) считались активностью
  задачи. `gate.is_test_session` помечает сессию тестовой по
  `RAGRAF_GATE_TEST` или известному имени (`test-*`, `ragraf-preflight`,
  `t-N`); её решения идут в `counters_test`, рабочие — в `counters`, запись
  решения несёт `test: true/false`. Старые файлы состояния отделяют тестовые
  счётчики при открытии. `task_stats` считает `decisions_for_task` только по
  решениям своей задачи, своего корня и не тестовых сессий (0 без метки); в
  отчёте отдельные `counters_test`/`sessions_test` и строка «тестовые сессии —
  отдельно». Проверки и preflight установщика запускают хуки с
  `RAGRAF_GATE_TEST=1` и временным `RAGRAF_GATE_STATE` — боевые счётчики не
  трогаются. Проверка — `tests/test_task_stats_gate_isolation.py` (20 свойств).
  Документ — `docs/03_implementation/TASK-LABEL.md`.

- **C# 15 (`closed`/`union`) разбирается полностью, граф C# точнее.**
  `csharp_parse_shim` маскирует контекстные слова C# 15 `closed` и `union`
  только для tree-sitter (длина байтов и переводы строк те же, позиция имени
  сохранена; PHP-формы `.php:` не тронуты), поэтому `MermaidDiagram.cs`,
  `Ast.cs`, `FrontMatter.cs` больше не partial: замер на MD.Viewer.Windows
  1.7.0 (244 файла) — `files_partial = 0`, типы `closed`/`union` стали узлами
  классов с привязанным наследованием (внешними остались 22 — только
  `Form`/`Control`/`IDisposable`/`Exception`). Вывод типа получателя вызова в
  C# сохраняет встроенные типы (`string.Trim`, `char.IsLetter`, `string.Join`
  → `@ext:cs:ext:builtin.…`), идёт по цепочкам полей/свойств, объявленных в
  файле (`ctx.G`), переменным `foreach` и приведениям; цепочки по членам типов
  из других файлов становятся `@ext:cs:ext:member.…` вместо поиска по одному
  имени метода. Неоднозначных method-рёбер на пробе: 744 против 2031 до
  правки (в ревизии A/B было 1034 на меньшем коде). `repo_map` добавляет
  `path` каждому символу в `top` и `line: 1` записям `top_centrality`: доля
  span 100 % (90 из 90; было 16.9 %). `indexer.parse_health` отдаёт
  `files_partial` и `partial_warning`, `index_status` добавляет
  предупреждение о partial в `limits`. Проверка — `tests/test_csharp_partial.py`
  (21 свойство). Документ — `docs/03_implementation/CSHARP-SEMANTICS.md` §8.

- **Причина отключения CPG, инициатор и поддержка CPG для C#.** После
  docs-переиндексации A/B rev-0005/rev-0006 стали `capability=degraded` с
  `joern_used=0` при `joern_enabled: true`, а причина нигде не записывалась.
  `cpg_disabled_decision` теперь её называет (`budget:`, `config:`,
  `fast_mode:` с инициатором `indexer`/`config`/`watch`, либо отказ Joern);
  `rev_history` получает `cpg_disabled_reason`, `cpg_initiator`,
  `cpg_downgrade_reason` (догоняющая миграция), блок `cpg` в `rev.json` и
  `index_status.result.cpg` — `disabled_reason`/`initiator`/
  `downgrade_reason` (`STATUS_SNAPSHOT_VERSION = 6`), покрытие —
  `cpg_disabled`/`cpg_initiator`, `status` печатает причину. CPG для C#:
  `csharpsrc2cpg` находится и выбирается, когда C# — большинство (раньше
  считались только PHP/Python, поэтому 78 файлов C# в MD.Viewer игнорировались
  ради одного Python-скрипта сборки и «CPG подтвердила 0 из 95»);
  `normalize_joern_name` срезает сигнатуру C#; резолвер сверяет `props.qname`
  (`fullname_qname`, `cpg_call`). Замер на пробном корпусе: 3 файла C#, 6
  вызовов после фильтра, подтверждено 5 по C#-семантике, `capability=full`.
  Проверка — `tests/test_cpg_reason.py` (32 свойства). Документ —
  `docs/03_implementation/CPG-REASON.md`.

- **Метка задачи живёт по корню и доходит до всех CLI-процессов.**
  `GateState` хранил ОДНУ запись `current_task` на весь реестр — `task_set("",
  root=чужой)` или метка другого проекта затирали метку рабочего корня (замер
  A/B 23.12.2026: метка у 8 строк `usage_call` из 31). Теперь метки — словарь
  `tasks[_path_key(root)]`: снятие и установка у одного корня не трогают
  другой; прежний файл с одиночной `current_task` мигрирует. `Facade.task_source`
  называет источник метки (`explicit`/`named`/`session`), `task_set` отвечает
  полями `applied`/`label_source`/`root`, CLI печатает применённую метку;
  живой фасад (MCP) подхватывает названную позже метку через
  `_pickup_named_task`, `Telemetry.set_task` обновляет сессию. Решения гейта
  несут метку своего корня и `root`; `task_stats` без метки даёт
  `decisions_for_task = 0` вместо счёта по всему файлу. `RAGRAF_GATE_STATE`
  уводит файл состояния для проверок и A/B. Проверка —
  `tests/test_task_label.py` (34 свойства, включая 27 независимых фасадов
  одного корня с одной меткой). Документ —
  `docs/03_implementation/TASK-LABEL.md`.

## [0.32.0] — 2026-12-23

### Добавлено

- **Экспорт фактов и физическое стирание с бэкапом и аудитом.**
  `fact_export(namespace, subject, fact_id)` возвращает все версии и источник
  (`facts` + `history`, провенанс, интервалы, `reason`, `superseded_by`;
  детерминированный порядок; пустой срез — ответ, а не ошибка).
  `fact_erase(fact_id, subject, namespace, reason, confirm)` физически удаляет
  строки `fact` и `fact_history` и их записи `fact_fts`: обязательны причина
  (`reason_required`), область (пустой вызов — `scope_required`) и `confirm=True`
  — без confirm `confirmation_required` сообщает `facts`/`history`/`fact_ids` и
  ничего не меняет. До удаления пишется бэкап в
  `<ragraf_dir>/backups/facts-erase-<UTC>.json` (сбой — отказ `backup_failed`);
  после — аудит-заметка (`task=fact_erase`: сколько фактов, причина, кто), её сбой
  назван `audit_error` и удаление не отменяет. Ответ несёт `residual_fts` (0 —
  остатков нет), `fts_removed` и `elapsed_ms`. `ragraf_fact_erase` требует право
  `admin` (токен чтения его не вызовет); `ragraf_fact_export` — чтение; `forget`
  остаётся мягким. CLI `fact_export` / `fact_erase` (`--confirm`), MCP
  `ragraf_fact_export` / `ragraf_fact_erase`; поверхность 118 операций, 125
  инструментов, 28 подкоманд, 33 возможности, отпечаток `3f8c76f04d9d`. Проверка —
  `tests/test_fact_export_erase.py` (37 свойств). Документ —
  `docs/03_implementation/HARNESS-MEMORY.md`.

- **Замещение факта: замена несёт причину, история хранит `superseded_by`,
  противоречия сообщаются.** `fact_supersede(fact_id, value, reason, valid_to)`
  требует непустую `reason` (`reason_required`) и принимает необязательный конец
  действия нового значения (`valid_to`, полуоткрытый интервал; неразобранная дата
  или `valid_to <= now` → `bad_date`). Строка истории заменённой версии хранит
  `reason` и `superseded_by = "{fact_id}:v{version}"`; их несут `fact_history` и
  ответы `replace`/`supersede`. `fact_store` с уверенностью ≥ 0,8 по тому же
  субъекту и близкому предикату с другим значением теперь требует `reason`
  (`reason_required`, detail называет конфликтующий факт); близкие предикаты —
  нормализованные формы, равные или одна — префикс другой по границе слова
  («цена» и «цена за штуку» близки, «цвет» и «размер» нет). Новая
  `fact_contradictions(namespace, subject, min_confidence=0.8)` перечисляет пары
  активных фактов одного субъекта с близкими предикатами, разными значениями и
  уверенностью выше порога, с провенансом обоих. Аддитивная миграция добавляет
  `fact_history.superseded_by` и `fact.reason`; `fact_replace` сохраняет контракт
  (reason необязателен) и тоже заполняет `superseded_by` и принимает `valid_to`.
  CLI `fact_supersede` / `fact_contradictions` (`--valid-to`, `--reason`), MCP
  `ragraf_fact_supersede` / `ragraf_fact_contradictions`; поверхность 116
  операций, 123 инструмента, 28 подкоманд, 33 возможности, отпечаток
  `3dcd6f920a6f`. Проверка — `tests/test_fact_supersession.py` (40 свойств).
  Документ — `docs/03_implementation/HARNESS-MEMORY.md`.

- **Классификация «флейк против регрессии» для перевёрнутых кейсов.** `quality_pair`
  и `ragraf_quality_pair` принимают необязательный `reruns` (`{case_id: [statuses]}`
  или `{case_id: {statuses, owner}}`). Перевёрнутый кейс сначала блокирует
  (`blocked=true`, вердикт `worse`); `classify_flip` затем сообщает: `<3`
  перезапусков → `needs_reruns`, все провалены → `regression` (`fix`), 0–1 провал
  из ≥3 → `flaky` (`block=false`, `debt=true`, `quarantine_allowed=true`, нужен
  владелец: `assign_owner` / `track_with_owner`), 2+ не все → `mixed` (блок),
  `unknown` → `mixed`. Когда каждая регрессия классифицирована как `flaky`,
  вердикт — `flaky`. Проверка — `tests/test_flaky_classification.py` (27 свойств).

## [0.31.0] — 2026-12-22

### Добавлено

- **Бенчмарк качества памяти фактов: золотой набор и метрики для памяти фактов.**
  `bench/facts_eval.yaml` — 40 вопросов четырёх семейств (по 10): `fact_recall`
  (что известно про X; recall@3 в порядке релевантности), `fact_asof` (что было
  верно на дату; полуоткрытый интервал), `fact_changes` (что изменилось за период;
  интервалы ленты времени) и `fact_related` (что связано с тегом Y). Фикстура
  закладывает 18 фактов о корпусе с датами, источниками и тегами, историю замен,
  один забытый факт, один истёкший по TTL факт, два производных факта без
  источника и шесть намеренных конфликтов (`fact_exists` до ответа). Метрики:
  `recall_at_k`, `asof_accuracy`, `changes_accuracy`, `related_accuracy`,
  `source_share`, `contradictions_detected`/`expected`, `tokens_est` (символы/4),
  вердикты по вопросам и детерминированный `digest`. Раннер переиспользует
  `bench.py` (`canonical_json`, `compare_runs` парный бутстрап, `same_set` по
  sha256 набора, теперь включающего фикстуру); `tools/bench_facts.py` гоняет
  набор и сравнивает с базовой линией. Новых операций и инструментов нет:
  поверхность прежняя (114/121/33, отпечаток `1bfaad2e8393`). Enterprise-расширение
  `bench-harness` (модуль и инструмент исключены из Community-сборки). Проверка —
  `tests/test_fact_quality_bench.py` (32 свойства; замер 40/40 попаданий,
  recall@3 100, as-of 100, доля с источником 88,2 %, противоречия 6/6,
  ~986 токенов). Документ — `docs/03_implementation/FACT-QUALITY-BENCH.md`.

- **Страты сценариев ответа.** Сценарий рубрики может нести `stratum` из закрытого
  списка `normal`, `multi_source`, `insufficient`, `untrusted_context`,
  `stale_source`, `scope_limited`, `follow_up` (по умолчанию `normal`; значение
  вне списка — проблема схемы). Строки `evaluate`/`run_rubric` несут страту;
  `summarise.by_stratum` сообщает по страте `scenarios`, `judged`, `unresolved`,
  `passed`, `pass_share`, `failed`-id и `reasons`; `validator_compare` сообщает по
  страте исправления и регрессии по id. Поставляемый `bench/answer_rubric.yaml`
  размечает три сценария `normal` и три `insufficient`. Проверка —
  `tests/test_generate.py` (117 свойств).

## [0.30.0] — 2026-12-21

### Добавлено

- **Журнал отданного контекста: что реально дошло до промпта.** `answer` теперь
  возвращает `served_context` в конверте и пишет его в журнал вызовов
  (`usage_call.served_context`, догоняющая колонка): по каждому хиту поиска до
  усечения — `rank` и `score` — плюс `chunk_id`, `path`, `start_line`,
  `end_line`, `in_prompt` и `cut` (`passages` / `max_passages` / `prompt_chars` /
  пусто). `generate.context_trace` считает трассу из тех же блоков
  `build_prompt`, которые видит модель, так что документ, отрезанный на границе
  топ-k, отличается от того, что был в промпте. Миграция добавляет колонку
  (старые строки — NULL, «не записано»); сводка `usage` добавляет
  `served_context_calls`. Новых операций и инструментов нет: поверхность прежняя
  (114/121/33, отпечаток `1bfaad2e8393`). Проверка — `tests/test_generate.py`
  (103 свойства). Документ — `docs/03_implementation/ANSWER-LAYER.md`.

### Исправлено

- **Страж цикла видит чужой прогон RAGRAF в том же дереве.** Замер 21.12.2026:
  будничный цикл 01:00 стартовал, пока шёл прогон выпуска (другая задача, другая
  сессия, продолжение после перезапуска хоста) — `cycle_guard` смотрел только
  последний оккурренс своей задачи и отвечал «свободно», и цикл начал писать в
  дерево посреди выпуска. `foreign_active()` теперь читает и свежие активные
  прогоны (`running`/`waiting_approval`/`queued`) с тем же `workspace_root`:
  писательская задача (метка с `Ideas` или `выпуск`) или ручная сессия без метки
  с активностью не старше `--idle-minutes` дают вердикт 10 с именем run; читающие
  задачи (сторож, git-бот, roadmap) и молчащие прогоны не учитываются.
  Проверка — `tests/test_cycle_guard.py` (15 свойств, 3 новых).

## [0.29.0] — 2026-12-21

### Добавлено

- **Мульти-корпусный хаб: проверено замером; одиночный `fanout` идёт через
  sticky-исполнитель; дешёвая свежесть по отпечатку.** Режим нескольких корпусов
  (федерация `fanout.py`, по-поточный `FacadePool`, одна модель эмбеддингов на
  процесс, корпус — аргумент вызова, пул потоков диспетчера MCP, JVM-ворота на
  машину, слоты индексации) проверен на приёмочных числах 19.12.2026 на 54
  корпусах (8 потоков): 54 корпуса одним fan-out — 1,83 с тёплый (холодный 5,19 с);
  108 задач-корпусов тёплых — 3,70 с; 100 раздельных однокорпусных вызовов в 8
  потоках-клиентах — 3,48 с; открыто всё — 897 МБ; второй `index_status` — 0,48
  мс; неизвестный корпус назван в `not_consulted`. Исправлено: (1) `fanout.search`
  порождал свой `ThreadPoolExecutor` на вызов при `workers < 8` и пускал
  одиночную цель мимо sticky-исполнителей — одиночная цель и `workers=1` теперь
  через sticky-исполнитель (multi-target `workers=1` — в вызывающем потоке); 100
  раздельных вызовов 9,63 с → 3,48 с. (2) `check_stale=True` гонял полный хэш
  содержимого по каждому корпусу внутри fan-out (13,0 с на 54, бюджет исчерпан,
  34 не опрошено) — теперь дешёвая сверка отпечатка (`watch.quick_check`, без
  чтения файлов): `stale=false` только по доказательству, иначе `stale=true` с
  причиной и строкой в `limits`; 54 корпуса с `check_stale=True` — 4,3 с, 12 не
  опрошено. Границы названы: пять корпусов свыше 5 ГБ (`iya.ru` lexvec 32,8 ГБ,
  `176.99.5.35` 29,4 ГБ) исключены из приёмочного набора; `use_project` остаётся
  в пределах процесса (stdio: процесс на клиента), корпус выбирается на вызов.
  Новых операций и инструментов нет: числа поверхности прежние (114/121/33).
  Проверка — `tests/test_fanout.py` (40 свойств). Документ —
  `docs/03_implementation/MULTI-CORPUS-HUB.md`.

- **Входы корпуса, срез 3: читатели не ждут пересборку; `inlet` у grep и
  literal-хитов.** Сторож проверял свежесть через `run_reindex`, а тот брал замок
  корпуса с умолчанием 120 с: любое чтение того же корпуса во время пересборки
  документов (callers, impact, search) висело до двух минут, прежде чем ответить
  по прежней ревизии. Теперь `run_reindex`/`watch.check` принимают `lock_wait_sec`
  (None — прежние 120 с для писателей: ensure, index), а сторож фасада и явный
  `freshness` передают 0,05 с — занятый замок даёт `stale=true` с причиной,
  называющей держателя (`Catalog.corpus_lock_info`: pid, возраст признака
  живости), и ответ идёт по прежней ревизии. `grep` и `search_multi`
  (literal-хиты) теперь несут `inlet`, как `search`. Новых операций и инструментов
  нет: числа поверхности прежние (114/121/33), отпечаток `1bfaad2e8393`.
  Проверка — `tests/test_inlet_split.py` (73 свойства, включая приманку с занятым
  замком).

- **Описания сущностей и связей в извлечении документного графа
  (rich-entity-relation-extraction, срез 1).** Промт извлечения теперь просит
  `description` — пересказ одним предложением, не цитату — у каждой сущности и
  связи; `quote` остаётся обязательной дословной подстрокой чанка, так что
  описание не спасает факт без цитаты (`quote_not_in_chunk`). Аддитивные колонки
  `entity.description` и `entity_relation.description` с догоняющей миграцией в
  `docgraph.ensure_schema` (PRAGMA table_info + ALTER TABLE); описания сжимаются
  по пробелам, обрезаются до 240 символов; нестрока даёт пустое описание, а факт
  всё равно ложится; первое непустое описание на факт побеждает детерминированно.
  Глобальный уровень `doc_search_levels` (`duallevel.facts_of_chunks`) теперь
  отдаёт `description` и падает на прежний SELECT, если колонки нет. Значение по
  умолчанию `llm_prompt_version` поднято `docgraph-v1` → `docgraph-v2` (новый
  вход: старые ответы кэша не переиспользуются). Проверка —
  `tests/test_docgraph_extract.py`, 50 свойств (19 новых).

- **Глобальные вопросы получают отчёты сообществ верхнего уровня (hierarchical
  communities, срез 1).** `search`, классифицированный маршрутизатором как
  `global` («как устроен», «архитектура», «подсистема»), теперь несёт блок
  `communities_global`: до трёх отчётов сообществ верхнего уровня (операция
  `communities`, режим `paths`, уровень 2 из 3), упорядоченных по совпавшим
  словам запроса (плюс термины глоссария: «поиск» → search) и затем по размеру, с
  `matched_tokens`, `matched_members`, `title`, `summary`, `basis` и отпечатком
  сборки. Хиты и их порядок не меняются — блок отдельный ключ конверта плюс
  строка `limits`. Возможность `community-hierarchy` — enterprise: без неё блок
  приходит с `available=false` и причиной; без `routing.py` (Community-сборка)
  блока нет вовсе. Сборка сообществ (~260 мс) кэшируется на фасаде по ревизии
  (первый глобальный поиск 1,65 с, повтор 269 мс на RAGRAF). Проверки —
  `tests/test_communities.py` (33 свойства, раздел 8) и
  `tests/test_communities_global.py` (16). Поверхность прежняя (114/121/28/33,
  отпечаток `1bfaad2e8393`).

### Исправлено

- **Свежесть федеративного поиска больше не съедает бюджет ответа (multi-corpus
  hub, срез 4).** Замер 20.12.2026 на 54 корпусах: `check_stale=True` (по
  умолчанию) занимал 5,60 с против бюджета 4 с и оставлял 12 корпусов в
  `not_consulted` — проверка свежести каждого корпуса шла внутри
  sticky-исполнителя после поиска, и один медленный обход дерева (rdpmon 1,1 с,
  GIT 0,9 с) держал поток. Теперь дешёвая сверка отпечатка идёт в daemon-потоках
  вне пула поиска, только для корпусов, чей поиск действительно удался
  (`no_index`-корпус не обходится — `sysadministrator.ru` стоил 6,4 с впустую), а
  очередь закрывается по дедлайну: незавершённая проверка даёт `stale=true` с
  причиной «бюджет», корпус сохраняет хиты. Сам обход ускорен вдвое: набор
  шаблонов исключений скомпилирован в одно регулярное выражение с группой на
  шаблон (967 363 пошаговых сопоставления на одном дереве → одно на набор; скан
  rdpmon 2,35 → 1,23 с под профилировщиком). Результат: **4,02 с**,
  `budget_exhausted` **0** (было 12), 49 из 52 проверок решены до дедлайна.
  Проверки — `tests/test_fanout.py` (48 свойств, раздел 11) и
  `tests/test_exclude_defaults.py` (29, раздел 6).

- **Холодный старт федеративного поиска: разбор глоссария один раз на процесс, а
  не на фасад (multi-corpus hub, срез 5).** Замер 20.12.2026: холодный `fanout`
  по 54 корпусам занимал 5,03 с против 1,88 с тёплого; профилировка показала, что
  первый `op_search` на каждом свежем фасаде пула тратил ~115 мс из ~155 мс на
  разбор общего YAML глоссария (`glossary.load`) — 54 раза на процесс.
  Разобранный глоссарий теперь кэшируется на процесс по (путь, размер, mtime_ns);
  правки дают новый ключ, ошибки не кэшируются. Результат: холодный fanout
  **3,15 с** (было 4,97–5,03 с), первый поиск на новом фасаде 155 → 39 мс (тёплый
  25 мс). Проверка — `tests/test_glossary_terms.py`, 40 свойств (раздел 8).

## [0.28.0] — 2026-12-19

### Добавлено

- **Срок жизни факта по классу знания.** `TTL_CLASSES` сопоставляет закрытому
  набору классов дни: `identity` 0, `topic` 90, `stance` 180, `tone` 14,
  `link` 365, `rule` 0 (0 — без истечения). `fact_store` принимает `ttl_class`, а
  явный `ttl_days` (включая 0) перекрывает класс; ответ называет `ttl_class`,
  вычисленный `ttl_days` и `ttl_source` (`explicit`/`class`/`default`);
  неизвестный класс отвергается с `bad_ttl_class` и списком классов, и ничего не
  сохраняется. Истечение по-прежнему только скрывает (`expired_hidden`,
  `include_expired`), строки не удаляются, а `fact_replace` без `ttl_days` не
  продлевает срок. CLI `--ttl-class`, MCP `ttl_class` в `ragraf_fact_store`;
  числа поверхности прежние (114/121/33), отпечаток `1bfaad2e8393`. Проверка —
  `tests/test_fact_ttl_classes.py` (19 свойств).

- **Входы корпуса: у кода и документов свои хэши.** `inlets.py` делит
  отсканированные файлы на два входа одним правилом — файл, разбираемый деревом
  (`code`), или всё остальное (`docs`) — и считает хэш каждого входа той же
  формулой, что `corpus_hash` (`inlet_hashes()["all"]` совпадает с `corpus_hash`
  побайтово). При несовпадении суммы сторож выводит ожидаемые хэши входов из
  таблицы `file` активной ревизии и называет разошедшиеся входы в
  `inlets_changed` (`freshness`, `ensure`). Если изменились только `docs`,
  `choose_mode` выбирает быстрый режим без CPG — независимо от возраста индекса
  и числа изменений и даже при пустом журнале дрейфа (прежнее правило читало
  журнал, видело «неизвестно» и выбирало полную пересборку с CPG — 1333 с
  против 25–36 с на правке одного Markdown, замер 13.12.2026). Изменённый
  конфиг выключает короткий путь. Новых операций и инструментов нет: числа
  поверхности прежние. Проверка — `tests/test_inlet_split.py` (40 свойств,
  включая приманку с пустым журналом и сквозной doc-only `watch.check`).
  Документ — `docs/03_implementation/INLET-SPLIT.md`.

- **Входы корпуса, слой 2: провенанс хита и видимые входы.** Каждый хит `search`
  теперь несёт `inlet` (`code` или `docs`, то же правило, что у хэшей входов), а
  конверт — `inlet_mix` (хитов на вход); это не замена `material` — файл `.json`
  это `material=data` и `inlet=docs`. `freshness` сообщает `inlet_hashes`
  (`code`, `docs`, `all` = `corpus_hash`) на полной проверке; `index_status`
  получает блок `inlets` (`code`/`docs`/`all` с числом файлов и хэшами из таблицы
  `file` активной ревизии); версия формата снимка состояния — 5, поэтому снимок
  без блока не отдаётся. Новых операций и инструментов нет: числа поверхности
  прежние (114/121/33), отпечаток `1bfaad2e8393`. Проверка —
  `tests/test_inlet_split.py` (53 свойства).

## [0.27.0] — 2026-12-18

### Добавлено

- **Ранжирование памяти фактов: FTS5, явный порядок и порядок по оценке.**
  Виртуальная таблица `fact_fts` (subject, predicate, object_value; `unicode61`)
  живёт в `control.sqlite` рядом с фактами и ведётся в тех же транзакциях, что
  `store`/`replace`/`forget`; догоняющая миграция наполняет её активными фактами и
  убирает устаревшие строки. Индекс находит слова и префиксы (`"версия"*`) с AND
  по терминам — морфологии нет, и это названо границей; ключевые слова и кавычки
  FTS нейтрализуются, запрос без букв уходит в LIKE. Новая колонка `importance`
  1..10 (по умолчанию 5) у `fact` и `fact_history`; `fact_store` её принимает, а
  `fact_replace` при пропуске сохраняет прежнюю. У `fact_recall` появились
  `order_by` (`updated` по умолчанию — прежний формат и порядок без изменений,
  `confidence`, `relevance`, `importance`), `min_confidence` и `as_of` (факты,
  верные на момент, через временную модель; забытые позже помечены
  `deleted_later`). Порядок по оценке считает
  `0.5·relevance + 0.2·confidence + 0.2·recency + 0.1·importance/10` (константы
  `RECALL_WEIGHTS`; relevance — нормированный −bm25, свежесть затухает за 30
  дней), отдаёт `score` у факта и `weights` в ответе, ничьи решает `fact_id DESC`.
  Новых операций и инструментов нет: числа поверхности прежние — 114/121/33,
  отпечаток `3f98798c67f3`. Проверка — `tests/test_fact_recall_ranking.py`
  (41 свойство).

- **Ранжирование графа: PageRank и персонализированный PageRank по графу кода.**
  Новый закрытый модуль `graph_rank.py`, операция `ranking` (инструмент
  `ragraf_ranking`, возможность `graph-ranking`, enterprise, 8/10). Без семян —
  классический PageRank (узел важен, если на него ссылаются важные узлы); с
  `seeds` (имена/fqn через запятую) — персонализированный PageRank, чья
  перезапускаемая масса стартует с этих символов и расходится по связям;
  `reverse` переворачивает направление (кто зовёт семя вместо того, кого зовёт
  семя). Оценки нормированы к 1 и сравнимы внутри одной ревизии; верх
  детерминирован (оценка по убыванию, затем `node_id`), ограничен узлами-символами
  с путём, чтобы внешние заглушки не отвечали «отсюда начинай читать». Движки
  `torch` и чистый Python, бэкенд назван в `status`; граф читается через
  `graph_algo.load_graph`. Замер на rev-1992: PPR от `stable_id` —
  `util.py:stable_id` 0,498 → `compute.py:encode` 0,071 → `GpuUnavailable`
  0,016; 9 051 узел, 123 095 рёбер. Поверхность: 114 операций, 121 инструмент,
  33 возможности. Проверка — `tests/test_graph_rank.py` (19 свойств).

- **Авторасширение карты терминов: транслитерация и разбор идентификаторов.**
  `synonyms.py` получает `split_identifier` (camelCase/snake_case через
  `util.split_words`), `translit_ru` / `translit_latin_to_ru` (фиксированные
  таблицы языков) и `auto_expand`: русские слова запроса сопоставляются с именами
  идентификаторов корпуса прямой и обратной транслитерацией и склеенной фразой,
  а латинские camelCase/snake_case-токены делятся; всё ограничено словарём имён
  ревизии, не более четырёх добавлений, только ДОБАВЛЯЕТ слова и сообщает
  `terms_applied` с `source=auto`, `rule=translit|split`. Автослова также питают
  канал имён; векторный запрос не меняется. Проверка — `tests/test_synonyms.py`
  (26 свойств).

## [0.26.0] — 2026-12-17

### Добавлено

- **Покрытие графа: предел доказательства назван в самом ответе.** Новый закрытый
  модуль `graph_coverage.py`, операция `graph_coverage` (инструмент
  `ragraf_graph_coverage`, возможность `graph-coverage`, enterprise, 8/10) и поле
  `coverage` в ответах `callers`, `callees` и `impact`: сколько сущностей кода
  извлечено, сколько внешних заглушек, а для рёбер вызова (`calls`,
  `calls_heuristic`, `calls_builtin`) — всего, разрешено, во внешнюю заглушку, в
  отсутствующий узел, плюс `resolved_share`, `complete`, число и топ-примеры
  неразрешённых имён. Поле стоит в каждом ответе: непустом, пустом, неизвестном
  символе; когда доказательство не посчитать — `{known: false, reason}` вместо
  тихой пустоты. Замер на rev-1982: 123 144 ребра вызовов, 85 956 во внешние
  заглушки, доля разрешённых 30,2 %. Кэш по (соединение, ревизия). Поверхность:
  113 операций, 120 инструментов, 32 возможности. Проверка —
  `tests/test_graph_coverage.py` (19 свойств).

- **Валидатор ответа включён и выключен на одних и тех же генерациях: цена
  ворот достоверности в числах.** Операция `answer_validator_regressions`
  (инструмент `ragraf_answer_validator_regressions`, возможность
  `answer-generation`, enterprise, 8/10) судит ОДНИ И ТЕ ЖЕ сохранённые генерации
  (текст модели и фрагменты контекста) дважды — с выключенной проверкой цитат
  (сырой текст доставлен; цитаты делятся на подтверждённые и выдуманные по
  фрагментам) и включённой (`validate`: ответ без цитат или с адресом вне
  фрагментов отвергается со своим кодом). Сводка считает исправления (сырой
  провал → прошло с валидатором), регрессии (сырой зачёт → валидатор отверг),
  ложные отказы валидатора, отказы по кодам (`rejected_no_citations`,
  `rejected_invented_citations`, `rejected_other`), точность и покрытие цитат до и
  после — раздельно. В отчёте действует правило приёмки: отказ верному ответу
  виден в `regressed_ids` и `false_refusals_on`, а не спрятан за «стал
  осторожнее». Модель и перегенерация не нужны. Поверхность: 113 операций,
  120 инструментов. Проверка — `tests/test_generate.py` (78 свойств, 25 в разделе
  валидатора).

### Исправлено

- **Структура PHP выживает при tree_sitter_language_pack 2.x.** Извлекатель PHP
  импортировал `get_parser` без запасного пути, поэтому на интерпретаторе с 2.1.1
  (там только `get_language`) падал каждый PHP-файл: на корпусе iya-platform
  1 240 из 2 090 файлов (59,3 %) числились неразобранными, тогда как остальные
  языки шли своим запасным путём. `php_ast.build_parser()` теперь пробует
  `get_parser`, а при отказе — `Parser(get_language(...))`; тот же помощник
  используют общий извлекатель, проба времени `preflight` и проба грамматики
  конвейера. Проверка — `tests/test_lang_routing.py` (58 свойств, 2 на запасной
  путь).

- **`query excludes --action add --target <dir> --force` учитывается CLI.** В
  разборе запроса `--force` хранится в `force_check` (общий с `freshness`), а
  ветка `excludes` читала только `args.force`; флаг молча терялся, и добавление
  каталога с файлами кода всегда отказывало. Проверка —
  `tests/test_exclude_settings.py` (59 свойств).

## [0.25.0] — 2026-12-16

### Добавлено

- **Рубрика ответа: судится ответ, а не только поиск.** Операция `answer_rubric`
  (инструмент `ragraf_answer_rubric`, возможность `answer-generation`, enterprise,
  9/10): отдельный слой поверх сохранённых генераций (`answers` — файл YAML/JSON,
  воспроизводим без модели) или живого прогона (`live=true` зовёт `answer` на каждый
  сценарий). Рубрика `bench/answer_rubric.yaml` задаёт ожидаемое поведение сценария
  (`answer` / `refuse` / `clarify`), обязательные факты, допустимые префиксы
  источников и минимум ссылок. Судья детерминирован: поведение, покрытие фактов по
  токенам (порог 0.8), точность ссылок (`citations` против `invented`), допустимые
  источники и минимум ссылок. Итог называет долю прошедших рубрику, покрытие
  фактов, точность и полноту ссылок, верные / ложные / пропущенные отказы; сценарии
  без модели считаются `unavailable` и в знаменатель не входят, а сценарий без
  ответа — провал `no_answer`, а не зачёт. Поверхность: 111 операций,
  118 инструментов. Проверка — `tests/test_generate.py` (53 свойства, 31 в разделе
  рубрики).

- **Перепроверка перед записью: живой файл против активной ревизии.** Операция
  `recheck` (инструмент `ragraf_recheck`, возможность `recheck-source`, enterprise,
  8/10): sha256 файла на диске (без кэша) сравнивается с `file.sha256` активной
  ревизии; заявки `путь:строка|иголка` проверяются по живому тексту. На устаревшем
  файле заявка не подтверждается, даже если иголка совпала (`stale_source`);
  `verified` истинно, только когда все пути свежи и все заявки ok; путь за корень
  через `..` не читается. Проверка — `tests/test_recheck.py` (20 свойств).

- **Загрузка стенда: парный бутстрап CI по вопросам, хэш набора, деление
  dev/holdout.** `bench_run`/`ragraf_bench_run` принимают `baseline` (JSON прошлого
  прогона), `split` (по умолчанию dev; holdout не используется для настройки) и
  `seed`. Ответ всегда несёт `set.sha256`, `set.holdout_sha256`, `set.splits`,
  `config.rev`, `config.split`, `config.seed` и сырые `rows`; с `baseline`
  добавляется `bootstrap` — парный перцентильный бутстрап разницы баллов (hit=1,
  partial=0.5, miss=0), 95 % ДИ, `significant`, `n_pairs`, где единица — ВОПРОС
  (повторы сначала усредняются: 120 сценариев × 3 повтора → n=120), `unknown`
  исключён, seed фиксирован, `same_set` сравнивает хэш набора. Проверка —
  `tests/test_bench_harness.py` (50 свойств).

- **Модель времени фактов: интервалы действия, `fact_asof`, `fact_timeline`.** У
  `fact` и `fact_history` три аддитивные колонки — `valid_from`, `valid_to` (NULL —
  всё ещё верно) и `recorded_at`; `fact_history` хранит и `reason` закрытия.
  Интервал полуоткрытый `[valid_from, valid_to)`: `store` открывает его, `replace`
  закрывает прежнюю версию и открывает новую, `forget` закрывает с причиной.
  Миграция заполняет старые строки из `created_at` и закрывает забытые по
  `updated_at`. Новые операции: `fact_asof` возвращает версии, чей интервал покрывал
  момент (включая заменённые или забытые позже — `superseded_later` /
  `deleted_later`), а `fact_timeline` перечисляет интервалы и причины закрытия.
  Момент — epoch-число или `YYYY-MM-DD` (полночь UTC). Та же модель, что в
  документном слое (`doc_asof`). Поверхность: 111 операций, 118 инструментов.
  Проверка — `tests/test_fact_temporal.py` (31 свойство).

## [0.24.0] — 2026-12-13

### Добавлено

- **Провенанс факта: сказано, выведено, из документа, служебное.** У `fact` и
  `fact_history` четыре аддитивные колонки — `source_kind`, `source_ref`,
  `stated_at`, `author`; миграция догоняющая, старые строки получают `legacy` и
  не блокируются. `fact_store` принимает провенанс, `fact_recall` его отдаёт, а
  история замены и забвения хранит провенанс версии.
- Правила: `stated`/`document` без `source_ref` — отказ `provenance_required`
  с перечнем недостающих полей; `derived` не выше 0.7 (`confidence_too_high`);
  уверенность ≥ 0.8 при объявленном виде требует `stated`/`document`; `system`
  только в namespace `system*`/`service*`; «inferred» нормализуется в `derived`
  — словарь один с документным слоем. Проверка — 21 свойство.
- **Запись памяти фактов несёт ожидаемую версию: проверка и запись — один шаг.**
  `fact_replace` и `fact_forget` принимают `expected_version` и применяются
  атомарно (`UPDATE ... WHERE version = ?`): если факт изменился после чтения,
  приходит отказ `version_conflict` с текущей версией, а значение и история не
  меняются — вместо молчаливой перезаписи чужой правки. Гонка за ключ в
  `fact_store` теперь отдаёт тот же машинный `fact_exists` (флаг `race`), а не
  сырое `IntegrityError`: решает частичный уникальный индекс, а не проверка в
  коде. Отказ говорит, повторим ли он (`retryable`), поэтому цикл «перечитал —
  повторил» ограничен одним шагом. Без `expected_version` поведение прежнее.
  Проверка — `tests/test_fact_cas.py` (23 свойства).
- **Исключения корпуса стали управляемой командой, а не правкой конфига**
  руками. Причина измерена 13.12.2026: два черновика в `.tmp/` собственного
  корпуса RAGRAF попали в ревизию — доктрина дала три ошибки «файлов без
  места» и расхождение ревизии со сканом. Теперь `**/.tmp/**` в статическом
  списке корпуса, а произвольный служебный каталог убирается командой:
  `query excludes --action add|remove|show|impact` (MCP `ragraf_excludes`
  с теми же действиями), в панели — вкладка «Исключения» с кнопкой «Проверить
  эффект». Принимается простое имя каталога, включая скрытые (`.tmp`):
  валидатор научен ведущей точке и по-прежнему отклоняет шаблоны, слэши, `..`
  и `.ragraf`, а также имена с точкой на конце (Windows такую точку отбрасывает,
  и исключение перестало бы совпадать со сканом). Запись идёт через ОДНУ
  функцию `excludes.apply` — и для CLI/MCP, и для панели: иначе панель
  разрешала бы то, в чём CLI отказывает. Отказ при потере файлов кода и `force`
  сохранены; `remove` отсутствующего имени — факт ответа, а не ошибка.
  Документ: `docs/03_implementation/EXCLUDES.md`; правило для агентов —
  `AGENTS.md` §4.6. Число операций и инструментов не изменилось: расширены
  действия существующей операции.

- **Код перестал проигрывать документам: поправка по роли доведена до дела.**
  Замер 12.12.2026: на базовой таблице RAGRAF (десять вопросов о коде) выдача
  состояла из документа контекста проекта, `community/CHANGELOG.md`, `PROMPT-*.md`
  и `docs/skills/**`: auto 5/10, code 7/10 против базы 7/8. Причина разобрана
  по ролям: правила агента (`agent_rules`) не штрафовались вовсе (1,0), а план,
  отчёт и changelog штрафовались 0,6–0,65 — этого не хватало, потому что
  описание работы длиннее кода и выигрывает по объёму. Теперь `agent_rules`
  — 0,7, план/отчёт/заметки/readme — 0,5, changelog — 0,55, справка — 0,75,
  а данные сборки (`.yaml/.toml/.json/.ini`) — тоже 0,7 (раньше `bench/eval.yaml`
  и `tools/release/manifest.toml` выходили первыми на вопросы о коде).
  После правки: **RAGRAF auto 7/10, code 9/10** (было 5/7), **C# 10/10**,
  `@1` 5 → 7, `@3` 7 → 9, средний ранг 2,2 → 1,6, Q05 — со 3-го места на первое.
  Сработавшие роли по-прежнему видны в `doc_role_prior`, документ не исчезает
  из выдачи. Правило `AGENTS.md` §4.35 приведено к новым значениям.

- **Очередь индексации и машинный JVM-гейт, пул потоков диспетчера (этап 4
  много-корпусного режима).** Новый модуль `src/ragraf/indexqueue.py`: не
  больше `RAGRAF_INDEX_SLOTS` (по умолчанию 2) одновременных прогонов НА
  МАШИНЕ; слоты — файловые замки в `catalog/locks/index-slot-<N>.lock`, pid
  владельца — в соседнем `<slot>.pid` (на Windows прочитать заблокированный
  байт нельзя, и владелец не назывался бы именно тогда, когда нужен).
  `Indexer.run` теперь обёрнут в слот — все пути (ensure, сторож, панель, CLI)
  подчиняются одному пределу; отказ называет занятые слоты. Замок JVM переехал
  из каталога корпуса в МАШИННЫЙ `catalog/locks/jvm-limit.lock`
  (`joern_server._machine_gate_path`): раньше два разных корпуса его не видели
  и поднимали две JVM рядом, а сто корпусов — сто JVM. `ensure --all
  --stale-only` обходит реестр и пересобирает только те корпуса, чью свежесть
  не удалось доказать отпечатком входа. Диспетчер MCP читает stdin одним
  циклом, а запросы обслуживает пулом потоков (`RAGRAF_MCP_WORKERS`, по
  умолчанию 4) с замком вывода; фасад теперь ВСЕГДА из пула — иначе sqlite
  отказывал бы на чужом потоке. Замер: пока fan-out по 57 корпусам шёл
  4 636 мс, параллельный `symbol` ответил 192 раза, медиана **11,9 мс**,
  худший **109,6 мс** (порог задания 300 мс). Проверки —
  `tests/test_index_queue.py` (20 свойств) и `tests/test_mcp_concurrent.py`
  (15 свойств).

- **Карта корпусов `corpora_map` (этап 3 много-корпусного режима).** Новый модуль
  `src/ragraf/corporamap.py` и операция `corpora_map` (MCP `ragraf_corpora_map`,
  CLI `query corpora_map`): имя, корень, ревизия, режим, файлы, узлы, рёбра,
  время индексации, идёт ли индексация. Цена — часть контракта: только реестр и
  `stat`, ни одного открытия фасада, ни SQLite корпуса, ни обхода дерева:
  **медиана 2,95 мс на 100 корпусов** (цель задания 50 мс), живой реестр
  (72 корпуса) — 3,4 мс. Свежесть честно названа: по умолчанию `stale: null` с
  причиной, потому что сверка отпечатка входа — обход дерева и другой режим
  (`check_stale=true`); снимки статуса читаются только при `detail`. Битый
  снимок не ломает карту: у строки `error` с причиной, остальные на месте.
  Именованные наборы видны в `available_contexts`, фильтр — `context`.
  Проверка — `tests/test_corpora_map.py`, 24 свойства.

- **Федеративный поиск по нескольким корпусам (этап 2 много-корпусного режима).**
  Новый модуль `src/ragraf/fanout.py` и операция `search_corpora` (MCP
  `ragraf_search_corpora`, CLI `query search_corpora`): один запрос — до 100
  корпусов, ответ по каждому с ЕГО `index_rev`, слияние по РАНГАМ (RRF, k=60),
  потому что score разных корпусов несравнимы, и бюджет времени на весь обход.
  Корпус, который не ответил, назван в `not_consulted` с причиной (`no_index`,
  `unknown_corpus`, `no_config`, `budget_exhausted`, `error`), а отказ порога
  доказательства — честное «не найдено», а не отказ корпуса. Чтение НЕ
  пересобирает чужое: `stale` называется, индекс не трогается. Потоки — восемь
  долгоживущих с ПРИВЯЗКОЙ корпуса к потоку (crc32): без неё корпус каждый раз
  попадал в новый поток и платил открытие заново — замер на 54 корпусах:
  4 283 мс медиана ДО привязки и **1 398 мс после** (порог задания 2 500 мс);
  108 обращений по корпусам — **2,87 с** (порог 5 с), RSS 866 МБ, ошибок 0.
  Проверка — `tests/test_fanout.py`, 32 свойства (приманки: корпус без индекса,
  корпус с расхождением суммы, падающий исключением корпус, бюджет, неизвестное
  имя, детерминизм повтора).

- **Корпус как аргумент операции чтения и пул фасадов (этап 1
  много-корпусного режима).** Задание 11.12.2026, §3–§4. Модуль
  `src/ragraf/pool.py`: фасад принадлежит **потоку**, который его открыл
  (`threading.local` + LRU/TTL/потолок), потому что передача фасада в другой
  поток даёт 53 ошибки из 54 (`src/ragraf/store.py:52`, `check_same_thread`
  отключать нельзя). В MCP любая из 45 операций чтения принимает `corpus`,
  `corpora` или `context`: выбор живёт ровно на время обработчика и сессионный
  не меняет; ответ называет запрошенный корпус и ЕГО `index_rev` (инварианты 1–2
  задания). Записывающие операции (`ensure`, `compact`, `secret_*`,
  `invariant_*`) выбор корпуса НЕ принимают: один агент не должен менять чужой
  индекс, назвав его в аргументе. Отказы называют причину: неизвестный корпус —
  со списком реестра, набор из нескольких корпусов и `corpora` из двух имён —
  с указанием, что федеративный поиск — отдельная операция `search_corpora`.
  Проверки — `tests/test_facade_pool.py` (26 свойств) и
  `tests/test_corpus_param.py` (31 свойство: два временных корпуса, два потока и командная строка).

- **Одна модель эмбеддингов на процесс и дешёвый `index_status` (этап 0
  много-корпусного режима).** Замер 11.12.2026: первый поиск по корпусу стоил
  0,85–1,5 с и +550 МБ, потому что `Facade.__init__` создаёт `Embedder`, а тот
  поднимал свою `TextEmbedding` на каждый экземпляр: десять корпусов — 2,2 ГБ,
  восемь потоков — 6,9 ГБ. Теперь модель одна на процесс (`_MODELS` в
  `src/ragraf/embeddings.py`, ключ — имя модели и каталог кэша), загрузку строит
  ОДИН поток, остальные ждут события, а не создают по копии; ошибка загрузки и
  неверная размерность в кэш не попадают. Второй блокер: отпечаток снимка
  `index_status` включал `control.sqlite`, куда телеметрия пишет на каждый вызов,
  и снимок не признавался годным ни разу (второй вызов — 3 660 мс). Отпечаток
  сужен до `graph` + `lexvec` с их `-wal`, а изменчивая часть `control` (размер,
  журнал качества, сводка расхождений) считается живьём: медиана второго вызова
  **1,65 мс** (песочный корпус) и **1,8 мс** (боевой; разброс 1,7–3,2 мс) вместо 3 660 мс.
  Измерено на 10 корпусах последовательно: **3,11 с**, RSS 642 МБ, 0 ошибок,
  моделей в кэше — 1; на 40 корпусах — 7,17 с и RSS 654 МБ (плато).
  Проверки — `tests/test_embedder_shared.py` (19 свойств) и
  `tests/test_status_snapshot_cheap.py` (20 свойств); свойство «control не в
  отпечатке, но размер свежий» перенесено в `tests/test_storage_policy.py`.

- **Телеметрия стадии CPG: журнал, снимки процесса и признак зависания.**
  Замер 11.12.2026: «молчание 13 минут при живом процессе» было принято за
  зависание, хотя полный прогон этого корпуса идёт 935 с и около 14 минут из них —
  стадия CPG (`stage_timing`, rev-1830). Причина невидимости измерима: консоль
  Joern при уровне `WARN` (умолчание `conf/log4j2.xml`) не печатает НИЧЕГО, вывод
  забирался `communicate()` только после выхода, а серверный режим отправлял
  stdout/stderr в `DEVNULL`. Модуль `src/ragraf/cpg_telemetry.py`: журнал
  `.ragraf/cpg/logs/cpg-<ревизия>-<режим>-<метка>.log` с построчным чтением
  вывода, снимок дерева процессов каждые 5 с (CPU, рабочий набор, потоки,
  дескрипторы, число JVM) в `cpg-heartbeat.json` и живая строка в прогрессе,
  признак зависания `[stall]` с числами и снимком потоков JVM (`jcmd`),
  прореживание журналов. Уровень Joern поднимается до `INFO` только для этого
  процесса (`SL_LOGGING_LEVEL`), поэтому в журнале видны настоящие шаги:
  `Start of pass`, `Pass … completed in N ms`, `closing graph`. Признак живости
  ревизии обновляется снимком, а не только после стадии: прогон длиннее порога
  брошенности больше не выглядит брошенным. По умолчанию зависание только
  называется; `RAGRAF_CPG_STALL_ACTION=kill` превращает признак в отказ дерева.
  Проверка — `tests/test_cpg_telemetry.py`, 65 свойств. Разбор —
  `docs/03_implementation/CPG-TELEMETRY.md`.

- **Резервные копии хранилища секретов.** Владелец 11.12.2026: хранилище — единственная
  копия значений доступа, и при утрате восстановиться было нечем. Модуль
  `src/ragraf/backups.py`: копия — один архив (база хранилища, её мастер-ключ
  и манифест с sha256), снимок базы через SQLite backup API (копия файла при
  живом WAL теряет записи). Структура `тип/год[/месяц]`: `daily`, `weekly`,
  `monthly` — с месяцем, `yearly` — без. Копия пишется только когда сменился период И содержимое
  отличается от прошлой копии того же типа (архив детерминирован, сравнение по
  sha256). Восстановление сверяет хэши, сохраняет прежнее состояние рядом и не
  затирает ключ без `--force`. Настройки — новая вкладка «Резервные копии»: путь
  (пусто — `%HOME%/Backups.RAGRAF`) и четыре включателя (все включены по умолчанию).
  Запуск: поток панели (старт и каждые 30 минут), кнопка «Сделать копию сейчас» и
  `ragraf backup run` для планировщика. Проверка — `tests/test_backups.py`, 28 свойств.

### Исправлено

- **`-p` с КАТАЛОГОМ корпуса больше не выглядит как проблема прав.** Замер
  13.12.2026 по отчёту клиента MultiTool: `-p <каталог корпуса>` давал
  «не удалось разобрать YAML … Permission denied». Причина не в ACL: на Windows
  открытие каталога как файла само даёт `PermissionError [Errno 13]` (проверено
  напрямую), то есть сообщение описывало тип аргумента, а читалось как права
  доступа — агент обходил `ensure` и собирал индекс вручную через `index`.
  Теперь CLI разрешает каталог в конфиг: по реестру (совпадение корня) или по
  `config/<имя>.yaml` рядом с деревом, с явной подсказкой в stderr; если конфига
  нет — отказ называет оба способа (файл YAML или `ensure <каталог>`).
  `config.load(<каталог>)` отвечает «каталог, а не файл конфигурации» и больше
  не упоминает YAML и права. Проверка — `tests/test_project_arg.py`, 11 свойств
  (в наборе `core`). Инструкции агентам обновлены тем же изменением:
  `integrations/AGENTS.md` (правило 9 и строка в таблице отказов),
  `integrations/CLI-FIRST.md` (блоки EN и RU), `integrations/HARNESS-INTEGRATION.md`
  (семантика `--project`).

- **Вкладка «Знания агентов» больше не возвращается на «Обзор».** Замер 11.12.2026:
  панель перерисовывает разметку на каждом опросе состояния, `render()` заново создавал
  `<iframe>`, страница внутри загружалась с нуля и теряла выбранную вкладку (например
  Research). Теперь рамка создаётся один раз и переносится в новую разметку (перенос
  узла не перезагружает документ), страница знаний сообщает выбранную вкладку
  сообщением родителю, а `?tab=` возвращает выбор после перезагрузки самой панели.

## [0.23.0] — 2026-12-11

### Добавлено

- **Маршрут вопроса: режим, ключи и план операций.** Операция `route_question`
  (инструмент `ragraf_route_question`, возможность `query-router`, enterprise,
  важность 9/10): правила без модели — `naive` (литерал в кавычках), `local`
  (код-идентификатор, «где / в каком файле», «кто вызывает»), `global`
  (устройство, «подсистема», «сквозь»), `hybrid` (остальное). В ответе: режим,
  режим для `search`, ключи двух уровней, план из реальных операций фасада
  (каждая проверяется) и причины — какое слово решило режим. Маршрут не
  выполняет операции: он называет план.

### Измерено

- RAGRAF (10 вопросов): auto — найдено 7, @3 0, @5 3, средний ранг 7,43;
  маршрут — 7, @3 4, @5 7, ранг 3,14. Лучше 7 вопросов, хуже — ни одного.
- CONBAT (10 вопросов): auto — 10/10, @1 5, @3 7, @5 10, ранг 2,20; маршрут —
  те же попадания, @3 10, ранг 1,60. Лучше 3, хуже — ни одного.

## [0.22.1] — 2026-12-11

### Исправлено

- **Запуск «не тем» интерпретатором больше не даёт непонятную ошибку.** Панель,
  запущенная интерпретатором без PyYAML (`C:\Program Files\Python314\python.exe`),
  показала «проверить не удалось: ConfigError» у 62 разработок из 70: `config.load`
  падал на каждом корпусе, а в ответ уходило только имя класса исключения, и
  причину приходилось искать вручную. Теперь точки входа (CLI, MCP-сервер,
  панель) первой строкой проверяют PyYAML — единственную зависимость, без которой
  не читается ни один конфиг корпуса — и при нехватке перезапускаются рабочим
  интерпретатором: маркер `.interpreter` (его пишет сам RAGRAF после успешного
  запуска), затем `.venv` рабочей копии, затем `~/.ragraf/venv`, либо явный
  `RAGRAF_PYTHON`. Если перезапускаться некуда, печатается причина, имя
  интерпретатора, чего не хватает и точная команда установки — код выхода 3;
  справка и `--version` не блокируются. `check_error` панели и реестра теперь
  несёт тип И текст причины. Проверка — `tests/test_bootstrap.py`, 27 свойств,
  приманки: `--version` без зависимостей, `RAGRAF_NO_BOOTSTRAP=1`, отсутствие
  кандидатов, маркер в никуда.
- **Установка из исходников описана там, где её ищут.** Новый раздел
  «Запуск из исходников: интерпретатор обязан иметь зависимости» в
  `docs/02_architecture/INSTALL.md`; правило и строка в таблице отказов в
  `integrations/HARNESS-INTEGRATION.md` и `integrations/AGENTS.md`; раздел
  «Интерпретатор и зависимости» в README каждого harness (13 каталогов); абзац в
  README на семи языках.

## [0.22.0] — 2026-12-11

### Добавлено

- **Ответ по контексту с проверкой цитат.** Операция `answer` (инструмент
  `ragraf_answer`, возможность `answer-generation`, enterprise, важность 9/10):
  вопрос → поиск → пассажи с адресами `путь:строка` → модель отвечает только по
  ним → каждая её ссылка сверяется с выдачей. Ответ без ссылок отвергается, а
  ссылка на адрес вне выдачи — тоже, со списком придуманных. Явное «в пассажах
  этого нет» — законный ответ без ссылки. Без модели — код причины, не пустой
  ответ и не исключение. Проверка — 22 свойства.

### Измерено

- Живые ответы (rev-1830, DeepSeek): «где определена функция stable_id» →
  `src/ragraf/util.py:199` — верно; «как считается контрольная сумма корпуса» →
  `src/ragraf/watch.py:318` (в диапазоне пассажа); вопрос вне корпуса («рецепт
  борща») получил честный отказ со ссылками на места, где фраза встречается как
  тестовый запрос. Проверка цитат подтверждает адрес В ПАССАЖЕ, а не точную
  строку утверждения — это названо в лимитах ответа.

## [0.21.1] — 2026-12-10

### Исправлено

- **Межфайловые вызовы в Python и других языках больше не невидимы.**
  Резолвер разбирал только строковые заглушки `@ext:method:%` (PHP-путь), а
  вызов, который порождает УЗЕЛ `external`, не разрешался вовсе: 80 794 ребра
  в заглушки, доказанных межфайловых — 6 на 1 100 файлов. Второй проход
  разрешает заглушку по УНИКАЛЬНОМУ имени (символ объявлен ровно в одном
  файле); ничьё имя остаётся неразрешённым, потому что выбор был бы догадкой.
  Ребро — `calls_heuristic` с `evidence_kind=name_inference` и достоверностью
  0.6; исходное ребро в заглушку сохраняется как доказательство «цель не
  найдена». Проверка — 15 свойств, приманки: ничье имя и ребро `overrides`.

### Измерено

- Разрешено **17 682** межфайловых связей (было 6 доказанных, выведенных 0);
  `callers` для `src/ragraf/util.py:stable_id` отдаёт 42 связи вместо пустого
  списка, `proven` по-прежнему false. Иерархия сообществ: `mode=graph` включён,
  уровни 127 → 122 → 121 (крупнейшие 364 / 236 / 81 файл, сцепление 0.64–0.74),
  все кластеры помечены `basis=derived`.
- Базовая таблица не изменилась: C# 10 вопросов — 10/10, recall@1 5, @3 7,
  @5 10, средний ранг 2.10; пять A/B-запросов те же; RAGRAF — 6/10, @5 4,
  средний ранг 5.83.

## [0.21.0] — 2026-12-09

### Добавлено

- **Инструмент `ragraf_grep` в MCP.** Исчерпывающий перебор по тексту индекса
  (`op_grep`) был доступен только из CLI: в списке инструментов его не было.
  Теперь он объявлен во всех трёх местах (список, описание, обработчик) —
  поверхность 103 операции / 110 инструментов. Повод измеренный: обзор
  множества («где встречается X») в MCP построить было нечем.
- **Флаг `--brief` в CLI.** Краткий вид ответа (без книжки учёта, с сохранением
  фактов и поля `brief_omitted`) был аргументом каждого MCP-инструмента и
  отсутствовал в командной строке. Правило одно и живёт в `src/ragraf/brief.py`;
  оба канала вызывают его же.
- **Проверка на других корпусах.** `tools/bench_corpus_questions.py` прогоняет
  набор вопросов из JSON против любого корпуса: recall@1/3/5/10, средний ранг,
  доля не-кода. Замеры и разбор — §17 отчёта.

### Изменено

- **Тест — код, но не реализация** (`pathclass.is_test`, множитель 0,55). На
  корпусе самого RAGRAF первым на вопрос «где считается контрольная сумма
  корпуса» стоял `tests/test_evidence_floor.py`. На C#-корпусе правило не только
  не мешает, но и подтягивает порядок: recall@1 4 → 5, @3 6 → 7, средний ранг
  2,50 → 2,10.
- **Имя символа — самостоятельная улика.** Порог доказательства (0.20.1)
  выбрасывал хиты канала имён: `ComLimitPolicy.cs` не содержит слов вопроса
  «пределы измерений». С правкой десять вопросов C# снова дают 10/10 (без неё —
  7/10).

### Измерено

- **Перенос правил:** C#-корпус 10/10 (recall@5 10, средний ранг 2,10); RAGRAF
  (Python) 7/10 при `mode=auto` и 8/10 при `mode=code` (recall@5 8, ранг 2,88);
  MD.Scribe (PHP) 2/10 и 3/10. Причины названы: русский вопрос против английских
  идентификаторов, README сильнее кода, порог `share` зависит от языка корпуса
  (RAGRAF: @5 1 → 4 с порогом; MD.Scribe: 4 → 2 с порогом).

### Исправлено

- **Пометка правила в манифесте поставки.** Правило `**/.ragraf/**` перенесено
  выше `**/*.tmp`: временные файлы фикстурного индекса засчитывались правилу
  «`*.tmp`», и его пометка «guard» расходилась с фактом.
- **Счётчик разовых инструментов** в манифесте (355 → 356) — иначе две проверки
  чекера падали на собственном объявлении.

## [0.20.1] — 2026-12-09

### Добавлено

- **Порог доказательства на пассаж.** Ранжирование отвечает «что раньше в
  списке», но не «есть ли ответ в корпусе»: первое место доставалось любому
  запросу. Теперь пассаж остаётся только с уликой — идентификатор из вопроса,
  имя файла из вопроса или доля значимых слов в тексте не ниже порога.
  Пусто после порога — это `found=false` с причиной, а не топ-5 мусора; блок
  `evidence` называет, сколько отсечено и чем доказан каждый оставшийся.

### Измерено

- **Косинус не разделяет релевантное и пустое на этой модели**: пустой запрос
  дал 0.627, реальный — 0.658. Поэтому близость оставлена выключенной
  (`search_evidence_floor = 0`) и работает только как явная дополнительная
  улика. Доля слов делит чисто: пустые 0.00–0.33, реальные 0.50–1.00 — отсюда
  умолчание `search_evidence_share = 0.5`. Проверка на живом корпусе: реальные
  вопросы 6 из 6 сохранили выдачу, пустые 4 из 4 получили отказ.

## [0.20.0] — 2026-12-09

### Исправлено

- **Канон выбирался по короткому пути — и каноном становилась копия из корня.**
  На корпусе замера рядом с деревом проекта лежала побайтово равная копия
  `Sources/Transposition.cs`, её путь короче, и правило объявляло каноном её, а
  рабочий файл — копией. Отсюда `symbol` ставил копию выше канона, а канал имён
  не мог взять файл: слово встречалось в четырёх именах. Правило
  (`canon.canon_order`) теперь: шаблон `canon:` из конфига → не артефакт
  прогона → больше файлов у родителя (у `Source.15/` их 113, у `Sources/` —
  11) → короче путь → лексикографически. Ничья по-прежнему не решается
  порядком обхода каталога.
- **Точные идентификаторы словаря не доходили до поиска.** Запись
  «прошивка → `firmware`, `fw`, ids: [`VER_label`]» существовала, но
  идентификатор падал в общий список слов и фильтровался словарём СЛОВ имён:
  `ver_label` разбивается на `ver` и `label`, и имя отбрасывалось. Запрос
  «версия прошивки» уходил в документацию — ровно провал замера A/B
  30.11.2026. Теперь `ids` отделены от слов и проверяются как **точное имя
  символа** в канале имён, с каноном выше копии.
- **Вид файла вынесен в один модуль** (`src/ragraf/pathclass.py`): его
  используют и выбор канона, и вес в поиске. Каталог `decompiled` добавлен к
  артефактам; код внутри артефакта в поиске по-прежнему не штрафуется — на
  вопрос «чем 1.62 отличается от 1.93» ответ лежит именно там.

### Добавлено

- **Второй набор замера** — `tools/bench_ab_queries.py`: пять запросов, на
  которых индекс провалился 30.11.2026, и свойства, которыми эти провалы
  описывались (канон в выдаче, доля копий, `VER_label`, выдуманные связи).

### Изменено

- **Итог на десяти вопросах:** `search` 9/10 → **10/10**, recall@1 4 → 5,
  @3 5 → 6, @5 9 → **10**, @10 9 → **10**, средний ранг 2,67 → **2,50**;
  ни один вопрос не стал хуже.
- **На пяти запросах A/B:** `search "версия прошивки"` даёт `VER_label`
  рангом 1 вместо документации; остальные четыре свойства подтверждены
  (канон первым, выдуманных связей 0).

## [0.19.0] — 2026-12-09

### Добавлено

- **Канал имён в поиске.** Слияние RRF шло между лексикой, вектором и
  терминами, а имена символов в нём не участвовали — поэтому два вопроса из
  десяти промахивались только в `search`, хотя `symbol` отдавал тот же файл
  первым. Теперь слова запроса и перевода сверяются с именами в графе
  (`_name_channel`), узлы превращаются в обычные хиты (`hits_for_nodes`) и
  входят в то же слияние четвёртым списком. Улика сильная только тогда, когда
  слово есть в имени файла и такой файл один: `limit` → `ComLimitPolicy.cs`,
  `licence` → `LicencePolicy.cs`. В ответе раздел `name_channel` называет
  слова, узлы и причины отказа (`report` есть в десятке имён — не улика).
- **Вес вида файла.** Журнал прогона, дамп и заметка в каталоге артефактов
  больше не вытесняют код: `lexvec.path_class_penalty` даёт множитель
  (журнал 0,35; Markdown/JSON/TXT/XML в каталоге прогона 0,45; JSON/TXT вне
  прогона 0,7) и называет причину в `why`. Код внутри `_work` не штрафуется:
  там лежат распакованные исходники старых версий, и на вопрос «чем 1.62
  отличается от 1.93» ответ именно там.
- **Recall@k и соседство в бенчмарке.** `tools/bench_csharp_queries.py`
  считает `recall_at` (1/3/5/10), средний ранг и два счётчика не-кода: в
  топ-10 и выше правильного ответа. Одна цифра «попаданий в топ-10» скрывала
  и промахи, и регрессию порядка.
- **Пересбор по правкам кода, а не по всем файлам.** Порог полного пересбора
  считается по правкам, которые могут изменить граф (`pending_changes`,
  `count_code_changes`); правка документов больше не запускает CPG. Если
  журнал расхождений пуст или не читается, число считается неизвестным и
  работает прежнее правило — полный пересбор.
- **Обновление без ложной тревоги.** Артефакты клиентов MCP (`.gigatool/**`,
  `.opencode/**`, `opencode.json(c)`) исключены из корпуса, токены MEDIA API
  (`.media-api/**`) — из индекса как секрет.

### Изменено

- **Перевод векторного запроса словарём.** В модель уходит текст с словами
  глоссария: на десяти вопросах CONBAT это 7/10 → 8/10 попаданий. Выученные
  пары в текст не идут — они тянут лишние термины (средний ранг 4,1 против
  3,2). В ответе признак `vector_query_expanded`.
- **Итог этапа на десяти вопросах CONBAT:** recall@1 2 → 4, recall@3 4 → 5,
  recall@5 6 → 9, recall@10 8 → 9, средний ранг 3,62 → 2,67; слотов не-кода
  выше правильного ответа 14 → 10.
- **Раннер наборов разбирает третью форму итога** («N проверок пройдено,
  M провалено»). До этого набор C#-семантики со всеми пройденными свойствами
  попадал в «провал: не назвал проверок».

### Исправлено

- Вставка в `facade.py` и `watch.py` сдвигала адреса документов: 34 ссылки
  `файл:строка` в восьми документах обновлены по признаку из кода, а не на
  глаз; сокращённые ссылки вида `:3231` проверены вручную (правило ремонта
  их путает, это записано в ловушках).
- `tests/test_inheritance.py` ждал имя базы без служебного префикса: цель
  ребра `extends` у C# несёт `cs:t:` (семантический слой 0.17.0), и свойство
  падало на правильном коде.

## [0.18.0] — 2026-12-09

### Добавлено

- **Термины: глоссарий и выученные пары.** Русская формулировка теперь может
  найти английский идентификатор тремя слоями: общее ядро технической лексики,
  языковые разделы (C#, PHP, JS/TS, CSS, HTML, Perl, Python, SQL) и пары,
  выученные из doc-комментариев самого корпуса (`termlearn.py`, таблица
  `term_map`). Расширение фильтруется словарём идентификаторов корпуса: слово,
  которого в коде нет, не добавляется.
- **Прогресс переиндексации.** `status`, `locks` и `index_status` показывают
  стадию, файлов «сделано/всего», процент и оценку остатка: `идёт: ast
  1677/1698 файлов 98.8% осталось ~1 с`. Прогон закрывает прогресс и при
  отказе — с причиной.

### Изменено

- **Вес канала терминов выбран замером, а не на глаз.** С векторами он равен
  нулю (вектор уже несёт перевод, словарь рядом только размывает точное
  совпадение: средний ранг 3,4 против 4,9 при весе 0,8), без векторов — 0,8
  (средний ранг 5,3 → 3,3). Решение применяется автоматически и называется в
  ответе.

### Документация

- `docs/03_implementation/TERMS-AND-GLOSSARY.md` — три слоя словаря, стемминг,
  ограничитель точности, как расширять.
- `docs/03_implementation/INDEX-PROGRESS.md` — контракт прогресса.
- В отчёт добавлены разделы о терминах и прогрессе и **отрицательный
  результат**: структурная связность выдачи (рёбра между хитами) на этом
  корпусе не переранжировала ничего (7/10 до и после) — сигнал не внедрён.

## [0.17.0] — 2026-12-09

### Добавлено

- **Семантический слой C#** (`extract/csharp_sem.py`): таблица типов и членов,
  разрешение ПОЛУЧАТЕЛЯ вызова по типу (`this.M()`, `local.M()`, `field.M()`,
  `Type.M()`, `new T().M()`), наследование и реализация интерфейсов,
  переопределения, создание объектов, обращение к полям с видом доступа
  (`read`/`write`), сводка потока управления (`cf` — счётчики, не блок-схема) и
  doc-описание сущности. Измерено на корпусе CONBAT: доказанные вызовы
  `calls` 7 832 → 50 485, эвристика `calls_heuristic` 51 621 → 7 057.
- **Межфайловая привязка по полному имени** (`indexer._resolve_csharp_members`):
  цель ищется по `Пространство.Тип.Член`; приоритет — объявление в том же файле,
  затем единственный кандидат, затем единственный НЕ-копия. При равноправных
  кандидатах цель не выбирается вовсе — заглушка вместо выдуманной связи.
- **Операция `entity_card`** (community, возможность `graph`): одним вызовом —
  кто сущность, кто над ней (владелец, базы, переопределения), кто под ней
  (члены, наследники), кто её использует (вызовы, создание объектов, чтение и
  запись полей) — с `provenance` и `confidence` у каждой связи. Поверхность:
  103 операции, 109 инструментов MCP.
- **Смысловой ключ чанка** (`semkey.py`): вектор кодирует вид, имя, СЛОВА имени,
  слова имени файла и описание, а не тело функции; лексический поиск по-прежнему
  читает полный текст.
- **Doc-комментарий в чанке**: описание над объявлением попадает в заголовок
  чанка, в `props["doc"]` и в `text_chunk` вида `docblock`.

### Исправлено

- **Утечка процессов JVM Joern.** Замер 09.12.2026: 38 живых `java.exe`,
  33 ГБ заявки на память, исчерпание commit на машине и разрушение репозитория
  WMI. Причина — у дочернего процесса на Windows нет жизненного цикла родителя,
  а уборка зависела от WMI, который ломается ровно этим же исчерпанием. Теперь:
  задание Windows с `KILL_ON_JOB_CLOSE` (`KILL_ON_JOB_CLOSE` убивает JVM при
  любом завершении родителя), дерево читается Toolhelp32 и убивается
  `TerminateProcess` (без `taskkill`, который на этой машине отвечает
  «Out of memory»), `TerminateJobObject` добивает распавшееся дерево, у каждого
  запуска свой `java.io.tmpdir` (JNA и zstd больше не делят каталог), `prune`
  не трогает занятые библиотеки, одновременных JVM не больше одной (`JvmGate`),
  размер кучи по умолчанию — четверть памяти машины (2–8 ГБ), а индексация
  пишет в отчёт `живых JVM после прогона: N`. Разбор —
  `docs/03_implementation/JVM-LIFECYCLE.md`, проверка — `tests/test_jvm_lifecycle.py`
  (27 свойств, включая живой сервер): после прогона `java.exe` — 0.

### Изменено

- **Слияние каналов поиска**: вес вектора 0,6 → 1,0 (ключ стал смысловым, и
  приглушать канал больше не за что) и поправка по РОЛИ документа: план, отчёт,
  changelog и заметки идут ниже кода, документ из выдачи не исчезает.
  Измерено на десяти опорных вопросах CONBAT: `search` 4 → 7 попаданий из 10,
  вместе с карточкой — 10 из 10.
- `LangProfile.semantic_types`: у языка с семантическим слоем общий путь больше
  не строит вызовы и наследование — иначе одно ребро попадало бы в граф дважды.

### Документация

- `docs/03_implementation/ADDING-LANGUAGES.md` — как добавить язык так, чтобы он
  давал точные факты, а не «файл виден, структуры нет».
- `docs/03_implementation/CSHARP-SEMANTICS.md` — контракт слоя.
- `docs/03_implementation/REPORT-CSHARP-SEARCH-UPGRADE.md` — отчёт с тремя
  вариантами замера (без RAGRAF, текущая версия, новая).

## [0.16.0] — 2026-12-09

### Добавлено

- **Навыки поверх MCP (SEP-2640).** Сервер объявляет расширение
  `io.modelcontextprotocol/skills` и отдаёт `skills/list`, `skills/get`,
  `skill://`-ресурсы и `resources/directory/read`. Каждая запись несёт дословный
  frontmatter и ВСЕ файлы навыка с `sha256` и размером; лимиты 512 файлов / 16 МиБ
  проверяются до чтения. Чтение файла не выдаёт себя за активацию навыка.
  Возможность `skills-mcp` (community): `skill_sources`, `skill_entry`.
- **Обмен навыками между харнессами** (`skill-exchange`, pro): бандл с навыками,
  профилем агента, инструкциями и манифестом хэшей; импорт в целевой клиент
  планом (форму агента выбирает по `config-schema.json` сборки — V1 `agent` или
  V2 `agents`), с резервной копией, идемпотентностью и откатом по `operation_id`;
  сверка целостности (`skill_verify`), включая отпечаток содержимого.
- **HTTP-каталог навыков** рядом с бандлом: форма opencode (`index.json`,
  `version` как метка содержимого) и discovery `agent-skills` 0.2.0
  (`/.well-known/agent-skills/index.json`). Клиент со `skills.urls` обновляет
  навыки без повторного импорта.
- **Подпись бандла Ed25519** (`skill-attestation`, enterprise): подпись лежит в
  манифесте, проверяется `skill_verify`; без ключа — отказ, а не «выглядит как
  подписано».
- Пять наборов проверок в группе `core`: `test_skill_pack`, `test_skill_mcp`,
  `test_skill_exchange`, `test_skill_http`, `test_skill_sign` (172 свойства,
  все герметичны).

### Изменено

- Поверхность: 102 операции фасада, 108 инструментов MCP, 28 возможностей
  (18 в Pro). Чекер конвенций — 56 проверок.
- `integrations/index.json` получил блок `skills` у каждого продукта: корни
  навыков, форма конфигурации, нужен ли перезапуск. Это единственное место, где
  объявлены источники — второй список в коде не заводится.

### Исправлено (найдено при реализации)

- `--project` у `query` совпадал по `dest` с глобальным `--project <конфиг>` и
  обнулял выбор корпуса: переименован в `--project-dir`.
- Относительный путь бандла попадал в `skills.paths`; `~` в пути конфигурации
  склеивался с корнем корпуса; политика `skip` применялась к слиянию
  конфигурации (навыки регистрировались, ключ не записывался).


## [0.15.1] — 2026-12-08

### Исправлено

- **Закрытый модуль больше не уезжает в Community-сборку.** Без исключения в
  общем манифесте `src/ragraf/communities.py` и его проверка попадали в
  публикуемое дерево, хотя объявлены закрытыми в Enterprise — то есть граница
  издания была только на бумаге. Проверяльщик поставки поймал это на своей
  же сборке. Заодно возможность `community-hierarchy` названа в инвентаре
  цепочки изданий и в лицензии — без этого проверки отказывали: возможность
  есть, а в документах её нет.
- **Числа поверхности в документах приведены к коду**: 96 операций фасада и
  102 инструмента MCP — в статье, руководствах интеграции, паспорте и
  альт-текстах социального превью шести README. Прежние 95 и 101 остались от
  предыдущего выпуска.
- **Контракт операций подтверждён целиком**: новые `communities` и
  `ragraf_communities` приняты человеком (`contract_pin_approve`), иначе вы-
  пуск останавливался на расхождении контракта.

## [0.15.0] — 2026-12-07

### Добавлено

- **Иерархия сообществ: подсистемы корпуса и отчёт на сообщество.** Операция
  `communities` (инструмент `ragraf_communities`, возможность `community-hierarchy`,
  издание enterprise, важность 10/10). Два режима: `paths` — группа = каталог,
  уровень = число отрезанных сегментов пути (работает на любом корпусе); `graph` —
  кластеры по связям файлов детерминированным распространением меток (не случайный
  Leiden) с отказом, когда доказанных межфайловых рёбер меньше порога. У сообщества:
  файлы, внутренние и внешние рёбра с разделением `proven`/`derived`, сцепление,
  центральный файл, находки и детерминированная сводка; `llm=true` добавляет отчёт
  моделью, негодный ответ отвергается с причиной. Проверка — 24 свойства.
- **Оценочный прогон набора вопросов против индекса.** Операция `bench_run`
  (инструмент `ragraf_bench_run`, возможность `bench-harness`, enterprise,
  важность 10/10): закрытая схема набора, четыре судьи без модели (определение
  символа, путь вызовов, устройство возможности, достаточность контекста),
  `unknown` не входит в знаменатель, уехавший эталон виден как `truth=drift`.
  Адаптер GraphRAG-Bench — `tools/bench/run_ragraf.py` (шаги prepare/run/report).

### Измерено

- **Межфайловые вызовы в индексе почти не разрешены**: 6 доказанных рёбер вида
  `calls` на 1062 файла. Причина в коде: резолвер разбирает только строковые
  заглушки `@ext:method:%`, а языки, где вызов даёт узел `external`, не
  разбираются вовсе (83 305 таких рёбер, 68 189 имён неоднозначны). Поэтому
  кластеризация по вызовам на этом корпусе отказывает с причиной, а иерархия
  строится по раскладке; ремонт резолвера — отдельная работа.

## [0.14.2] — 2026-12-01

### Исправлено

- **Статус больше не объявляет вектор недоступным при живых векторах.**
  `op_index_status` читал ключ `vectors`, которого `lexvec.counts()` не возвращает
  никогда (там `vec_chunk`). Ответ говорил «вектор: НЕДОСТУПЕН» при 22 406 живых
  векторах в собственном корпусе и 31 154 в CONBAT `rev-0013`, а проверка качества
  на том же состоянии печатала `ok` с тем же числом — отчёт расходился сам с
  собой. Проверка — `tests/test_vector_layer.py` (14 свойств, три приманки).
- **Векторный поиск не отдаёт пусто, если ближайшие соседи чужие.** `search_vector`
  брал `limit*3` соседей из `vec0`, где лежат векторы ВСЕХ ревизий: замер 30.11.2026
  на CONBAT `rev-0014` — из 15 соседей ревизии принадлежал 0, из 100 — 14. Теперь
  выборка расширяется шагами до `VECTOR_NEIGHBOUR_CAP = 4096`; выдача проверяется
  приманкой из 60 мёртвых векторов ровно в точке запроса.

### Добавлено

- **Пакет доработок по замеру A/B (W1–W9).** Чтение больше не пересобирает индекс
  (`index.read_reindex: false`, устаревание приходит полем `stale` с причиной;
  `tests/test_read_no_reindex.py` — 14 свойств); `_ab` и копии рабочих каталогов
  объявлены исключениями, а `ensure` называет долю путей-копий (21 свойство);
  модуль `canon.py` различает копию и канон и отдаёт это в хите (`copy_of`,
  `copy_kind`, `rank_penalty`) — 17; `synonyms.yaml` добавляет слова к запросу и
  печатает сработавшие понятия — 10; `callers`/`callees` несут
  `proven`/`cpg`/`proven_reason`, без CPG `proven` ложно всегда — 20;
  `query grep --grep <regex>` даёт исчерпывающий перебор, а не топ — 11;
  `RAGRAF_MEASURE=<jsonl>` пишет замер каждой операции — 18. Сводка раздела —
  внутренний паспорт проекта, §19; прогон 01.12.2026: 111 свойств, 0 провалов.
- **Замер стоимости ответа — три числа вместо формулировки.**
  `tools/measure_token_economy.py` считает токены (`tiktoken`, `o200k_base`)
  вывода четырёх каналов (`rg`, векторный чанк, гибридный `search`, `symbol`) на
  фиксированном наборе вопросов (`tools/data/token_economy_conbat.json`) и рядом
  печатает попадание в ожидаемый путь. Условия, числа и границы —
  `docs/03_implementation/TOKEN-ECONOMY.md`. Замер на CONBAT `rev-0014`: `rg`
  18 995 токенов на вопрос (7 из 7), векторный чанк 275 (0 из 7), гибридный `search`
  878 (4 из 7), `symbol` 1 458 (7 из 7); с фильтром «только код» — 118 (2 из 7),
  237 (1 из 7). Инструмент отказывает, если канал вернул пустой вывод: нулевая
  стоимость без ответа — несостоявшийся замер, а не экономия.

## [0.14.1] — 2026-11-30

### Добавлено

- **Правило уровня лицензии: важность доработки решает издание.** Указание владельца
  30.11.2026: новые доработки делаются только для Pro и Enterprise; в Pro работают
  важностью до 7/10 включительно, в Enterprise — все. Порог объявлен ДАННЫМИ
  (`importance_policy.pro_max` в `src/ragraf/edition_baseline.json`), а не условием в
  коде; у возможности может быть поле `importance` (1..10). `baseline_problems`
  отказывает в загрузке, если возможность важнее порога объявлена в `pro`, а отказ на
  Pro называет важность причиной (`importance_note`). Проверка —
  `tests/test_editions.py`: 132 свойства, три приманки (9/10 в pro, 11, важность без
  объявленного порога).
- **Автопилот очереди идей и проверка git-бота.** `tools/release/check_ci_health.py`
  читает СОСТОЯНИЕ репозитория, а не лог: прогоны CI по коммиту, Dependabot, CodeQL,
  сканирование секретов; коды 0/1/2, «прогон ещё идёт» успехом не считается,
  недоступное по тарифу помечается `[N/A]` и за проверенное не выдаётся. Регламент
  суточного цикла — `docs/03_implementation/IDEAS-AUTOPILOT.md`.

### Изменено

- В приватном репозитории включены Dependabot alerts и automated security fixes
  (30.11.2026); открытых алертов 0. CodeQL и сканирование секретов на приватном
  тарифе недоступны — это названо, а не выдано за «чисто».

## [0.14.0] — 2026-11-29

### Добавлено

- **Возможность `invariant-pin` (Pro): инварианты как факты первого класса.** Ограничение
  теперь записывается ключом, утверждением, машинной пробой и адресом происхождения
  `путь:строка`, который обязан существовать в корпусе. Набор append-only — правка и
  удаление строки падают на триггере базы, а второй пин на тот же ключ отвергается.
  Снятие — две части: `invariant_release` (ограничение убрано из системы, названы причина
  и место), затем `invariant_unpin`; второй без первого отвергается, как и второй при
  ЖИВОМ ограничении (`constraint_present`), и при недоказанном отсутствии
  (`unverifiable_constraint`). `retire` — отдельный факт «это не было инвариантом»:
  запись остаётся в журнале. Проверка `invariant_verify` читает ВЕСЬ набор по текущему
  состоянию (символ, связь с проверкой направления, контрольная сумма, объявленный скрипт,
  честное `manual`), списка изменённых файлов у неё нет; вердикты `hold` / `partial` /
  `broken` / `empty`; два прогона на неизменённом состоянии дают один `digest`. Мутация
  `invariant_mutation` объявляет область шаблонами, снимает копию в `.ragraf/mutations/`
  и на нарушении возвращает ВСЮ область, а не чинит место; файлы вне области называются
  (`outside_scope`), статус становится `partial_rollback`. Шесть операций фасада, шесть
  инструментов MCP, проверка `tests/test_invariants.py` (61 свойство); документ —
  `docs/03_implementation/INVARIANTS.md`.

### Исправлено

- **Фасад читал прежний файл хранилища после переиндексации.** Переиндексация заменяет
  `graph.sqlite`, и соединение, открытое до неё, продолжало читать старый файл: проба
  видела `rev-0001` при активной `rev-0004`, объявляла живую связь нарушенной, и здоровая
  мутация откатывалась. Теперь после пересбора хранилища переоткрываются.
- **`rev_info` не сверял паспорт ревизии на первом чтении после сброса кэша.** Ветка
  холодного кэша отдавала указатель `rev.json` без сверки с запечатанной ревизией, а
  следующий вызов — ещё и прежний `_rev_guard`; это тот же класс, что замер 31.10.2026
  (указатель на удалённую ротацией ревизию), но другая ветка. Сверка применяется и там.
- **Узлы-заглушки удовлетворяли инвариант «символ существует».** Индекс создаёт узел без
  файла и строки для цели, которой в корпусе нет; после удаления символа заглушка
  оставалась, и проверка говорила `hold`. Узлы без `path` отбрасываются: факт без
  `path:line` здесь не факт.

## [0.13.20] — 2026-11-24

### Исправлено

- **Публикация без архива больше не уходит наружу.** Измерено на 0.13.19: `--publish` без
  `--archive` сделал коммит `83b6e75`, поставил и запушил тег `v0.13.19`, и только после этого
  оказалось, что выкладывать нечего — выгрузка релиза пропускалась молча. Теперь архив
  проверяется ПЕРВЫМ шагом публикации: нет архива или файла по указанному пути — отказ
  окружения (код 2), и ни коммит, ни тег не трогаются; режим `--check` архива не требует, потому что ничего не меняет. Проверка — `tests/test_publish_archive.py`
  (8 свойств) в наборе ядра.
- **Блок «Что нового» на /editions перестал быть рукописью.** Он называл 0.13.11 при шапке
  v0.13.19, и ни один гейт этого не видел: версия стояла литералом в коде (`0.3.1` — значение
  по умолчанию) и в семи переводах. Теперь версия, тег, адрес релиза и число пунктов берутся
  из снимка `content/release-notes.php`, который собирает `tools/sync-release-notes.py` из
  верхнего раздела `community/CHANGELOG.md` и `__version__`; страница подставляет версию
  через `%s`, поэтому набрать её в переводе больше нельзя. Расхождение ловит
  `tools/check-release-notes.php` (три негативных прогона: подмена версии, пропавший пункт,
  литерал версии в переводе).
- **Отчёт о поставке 0.13.19 сверен с живым деревом числами и байтами.** Числа совпали:
  тройка README (1 022 файла / 7 596 узлов / 107 099 рёбер), поверхность (87 операций,
  94 инструмента, 26 подкоманд, 29 + 41 язык, 87 форматов, 22 возможности) и вердикт
  `RELEASE-REPORT.md`. Побайтово: из 963 файлов архива 940 совпали с живым деревом, 5
  разошлись и у каждого есть причина (поднятая версия в трёх местах, список наборов раннера
  и защита архива в публикации — правки этого выпуска), 18 лежат только в архиве: это
  обвязка поставки, которую сборка кладёт в корень из `community/`. Различий без причины —
  ноль.

## [0.13.19] — 2026-11-24

### Добавлено

- **`tools/fix_line_refs.py` — ремонт адресов `файл:строка` по правилу.** Измерено в блоке 25:
  правки ядра сдвинули 28 адресов, а автоматический пересчёт «по похожему абзацу» испортил
  документы (104 «исправления», восстановление вручную): в абзаце несколько ссылок на один
  файл, и маркер одного утверждения применялся к соседям. Правило инструмента: одна пара —
  одна ссылка; при равенстве расстояний РАЗНЫХ адресов — отказ; диапазон проверяется
  попаданием (покрывает маркер — править нечего, не покрывает — отказ); признак из отчёта
  обязан встречаться однозначно в пределах ±60 строк. Есть `--dry-run` (по умолчанию),
  `--apply` и идемпотентность: второй прогон на неизменённом дереве не меняет ни байта.
- **53-я проверка чекера** `Test-RefsAreFixedByRule` плюс `tools/check_fix_refs_rule.py`:
  восемь приманок — выбор ближайшей ссылки, отказ при равных расстояниях разных адресов,
  две записи на один адрес (не отказ), диапазон с маркером внутри и мимо, признак дважды.

### Исправлено

- **Повтор публикации после сбоя на выгрузке релиза был невозможен.** Измерено на этом
  выпуске: `publish_release.py --publish` дошёл до коммита и тега (`83b6e75`, `v0.13.19`) и
  упал на выгрузке; повтор дважды отказал «голова таблицы разошлась со сборкой», хотя состояние
  названо возобновляемым. Причина: `tools/release/check_sources_lag.py --mode build` требовал,
  чтобы таблица называла ТЕКУЩУЮ голову клона, а голова уже сдвинулась на релизный коммит.
  Теперь расхождение на один коммит принимается только при побайтовом совпадении сборки с
  рабочим деревом головы (коммитить нечего — это та же сборка); посторонний коммит, отличие
  в байте, отсутствующий файл головы и расстояние в два коммита остаются отказом.
  Проверка — `tests/test_publish_resume.py` (8 свойств) в наборе ядра.

### Измерено

- **Пары адресов: объявлено 332, «объявлено, а не проверяется» — ноль.** У 329 ссылка равна
  строке маркера, у 2 маркер лежит в указанном диапазоне; 97 ссылок объявлены с причиной и
  1 иллюстративная — это не пары.
- **Снят устаревший пункт о пробелах покрытия** («раннера нет»): раннер
  `tools/check_all.py` появился в блоке 20, а адрес `selftest` (`cli.py:906`) не существовал —
  функция объявлена на 2282.

## [0.13.18] — 2026-11-23

### Исправлено

- **Предел прогона `index.budget_seconds` теперь применяется.** Настройка была объявлена и
  читалась, но пути `index`/`reindex` не передавали её индексатору: при `None` предела нет
  вовсе. Замер на копии корпуса (3 129 файлов, предел 60 с): прогон шёл **435 с**.
- **Точки контроля бюджета стоят в тех циклах, где идёт время.** Счётчик групп рос только у
  разрешённых групп, а основное время уходило в цикл привязки ссылок `@ext:<fqn>`, где на
  каждое ребро идёт поиск `fqn LIKE '%<target>'`. Стадии до отказа: `scan` 3,6 с, `ast`
  27,8 с, `load` 9,6 с, остальные ~390 с — там. После правки прогон встаёт за **63,7 с** при
  пределе 60 с.
- **Переключение сбора структуры баз видно в отпечатке конфигурации.** Замер: `config_hash`
  совпадал у `db.enabled: false` и `true` (34329a07e1dda0dd), поэтому включение сбора не
  делало ревизию несопоставимой, и живой слой не собирался бы никогда.
- **Индекс по `node(rev_id, name)`.** Разрешение имён искало кандидатов перебором всех узлов
  ревизии (`EXPLAIN`: `SEARCH node USING INDEX idx_node_kind`); теперь —
  `idx_node_name (rev_id=? AND name=?)`.
- **Набор проверок не имеет права прятать своё падение.** `tests/test_client_report.py`
  заканчивался `finally { …; raise SystemExit }`, а выход из `finally` подавляет исключение:
  набор печатал «провалено 0» и выходил с кодом 0, не дойдя до конца. Новая 52-я проверка
  чекера (`tools/check_test_finally.py`) находит этот класс разбором AST, с приманками.

### Добавлено

- **`partial` называет файлы и время**: «прогон прерван через N с, в незапечатанную ревизию
  попало файлов M» — число файлов считается по графу, потому что запись ревизии не
  заполняется до запечатывания.
- **Живой слой баз у собственного корпуса**: таблиц 382, колонок 2 970, индексов 1 007,
  связей 211; `tests/test_text_from_index.py` — 150 свойств на настоящей схеме.
- `tests/test_budget_ceiling.py`: предел спрашивается внутри `@ext`-ссылок и отказ
  действительно прерывает проход.
- `docs/02_architecture/INSTALL.md` §8.5.1: замеры бюджета и цена порционности вставки
  (65 600 рёбер — +0,03 с при порциях по 5 000).

## [0.13.17] — 2026-11-23

### Исправлено

- **Уборка удаляет и записи прерванных ревизий.** Замер на живом корпусе: `compact --apply`
  удалил 7 130 982 строки и освободил 7,86 ГБ, но 86 записей в таблице `rev` (состояние
  `building`) остались — и план снова и снова обещал удалить «данные 86 прерванных прогонов»,
  которых уже не было. Теперь записи незапечатанных ревизий удаляются отдельным шагом с той
  же защитой: активная (запечатанная) ревизия в список попасть не может.

### Измерено на живом корпусе

| Хранилище | До | После | Освобождено |
|---|---|---|---|
| `graph` | 3 567,7 МБ | 149,2 МБ | 3 418,4 МБ |
| `lexvec` | 1 329,5 МБ | 542,3 МБ | 787,2 МБ |
| артефакты CPG | 3 786,7 МБ | 105,2 МБ | 3 681,4 МБ |

Всего 7,9 ГБ. Активная ревизия при уборке не потеряла ни строки: числа до и после совпали
(1 017 файлов, 7 553 узла, 106 552 ребра). Причина мусора — ревизии, оставшиеся в состоянии
`building` после прерванных прогонов: их данные не удаляло ничто, см. ловушку 64.

## [0.13.16] — 2026-11-23

### Исправлено

- **`partial` называл не ту стадию.** На корпусе из 4 693 файлов с бюджетом 60 с прогон
  шёл 319,6 с и сообщал «бюджет исчерпан на стадии schema», хотя schema ещё не начиналась:
  проверка бюджета стояла только на границах стадий, а тяжёлые проходы (разрешение имён,
  наследование, импорты JS/TS) шли между ними без единой проверки. Теперь проверка стоит
  внутри прохода импортов (каждые 100 файлов) и после каждого тяжёлого прохода, поэтому
  отчёт называет настоящую стадию и число обработанных рёбер (`resolve_names`, 67 743).
- **Исключение бюджета в проходе разрешения больше не всплывает трейсбеком.** Обработчик
  был только у стадии `ast`; теперь тот же путь даёт `partial` с причиной и незакреплённой
  ревизией.

### Добавлено

- **Ответ после `partial` называет объём данных прерванного прогона**: каталог индекса,
  сколько в нём рабочего индекса и сколько оставил прерванный прогон. Замер: прерывание
  оставляло 204,9 МБ без ревизии, и ответ об этом молчал.
- **Мусор прерванного прогона теперь убирается.** Замер: строки прерванной ревизии
  переживают успешный прогон (3 604 строки, индекс 1,5 → 3,1 МБ), потому что удалять их
  было нечем: ротация смотрит только `state='ready'`, а `compact` считал сиротами лишь
  ревизии без записи в `rev`. `storage.plan` теперь называет активной последнюю
  **запечатанную** ревизию и считает незапечатанные подлежащими удалению; проверка —
  `tests/test_partial_cleanup.py`.
- `INSTALL.md`, раздел 8.5: три замера стоимости индексации (500 и 2 000 `.py`;
  345 и 4 693 смешанных файла) и вывод, из которого следует предел 2 000.

### Названо, но не сделано

- Бюджет остаётся **стадийным**, а не жёстким пределом: сам проход разрешения имён —
  один SQL-выбор и массовая вставка, внутри которых время не проверяется (замер:
  319,6 с при бюджете 60 с). Жёсткий предел требует порционной обработки; это записано
  в документе как долг, а не выдано за выполненное.

## [0.13.15] — 2026-11-23

### Изменено

- **Отпечаток сборки переехал ВНУТРЬ дерева** — `BUILD-STAMP.json`, он же уходит в архив.
  Раньше `<каталог>.stamp.json` лежал рядом и не входил в архив, поэтому подменялся вместе
  с деревом. Публикация теперь сверяет: отпечаток описывает именно это дерево (хэш каждого
  файла), голова таблицы в отпечатке равна голове в `RELEASE-SOURCES.md` этого дерева,
  версия в отпечатке равна публикуемой, а в архиве лежит тот же отпечаток.
- **Сетевой отказ при публикации больше не оставляет выпуск половинчатым.** `git push`
  тега и выгрузка релиза повторяются (5/15/45 с, три попытки); отказ, который повтором не
  лечится (`denied`, `protected branch`, `non-fast-forward`), называется сразу.
  `RAGRAF_PUBLISH_FAULT=1` роняет первую попытку — так проверяется возобновляемость.
- **Срок лицензии предупреждает заранее.** Срок проверялся и раньше (`state="expired"`,
  платные возможности отключаются), но о нём узнавали в день истечения. Теперь за 30 дней
  (`EXPIRY_WARN_DAYS`) лицензия действует, а ответ несёт «истекает через N дн.».
- Гейт публикации расширен с трёх порч до пяти: файл изменён с прежним отпечатком; файл
  изменён и отпечаток пересчитан; подменён только отпечаток; в отпечаток вписана чужая
  голова таблицы; файл удалён из архива.

### Проверено

- `tests/test_offline_attest.py`: 97 проверок (было 92) — добавлены «с истёкшей лицензией
  платная операция отказывает», «базовая работает», «за месяц до срока предупреждение есть,
  за 200 дней нет».
- Гейт публикации: пять порч из пяти.

## [0.13.14] — 2026-11-23

### Добавлено

- **Публикация одним проходом** — `publish_release.py --release`: пересчёт таблицы,
  сборка, архив, тег и релиз без ручных действий между шагами. Дерево получает
  отпечаток сборки (`<каталог>.stamp.json`), и публикация отказывает, если дерево
  изменилось после проверки; архив сверяется с `checksums.sha256` внутри дерева, а
  `<архив>.sha256` считается от готового архива. Повторный запуск после сбоя на любом
  шаге доходит до «ровно один»: релиз перезаливается, пустой коммит не отказ.
- **Гейт трёх порч** — `tools/release/gate_publish.py`: подмена дерева после проверки,
  удалённый из архива файл, подменённая голова таблицы. Каждая обязана получить отказ;
  есть контрольный шаг, иначе гейт мерил бы не ту защиту.
- **51-я проверка чекера** — `Test-ReleaseAndStateProperties`: атомарная запись JSON,
  публикация только проверенного дерева, отказ на чужой индекс в проекте
  (`tools/check_release_and_state.py`).
- **Граница Python объявлена один раз** — `$script:MinPython = [version]'3.13'` и
  `MIN_PYTHON="3.13"` вместо регулярки и шаблона `case`; согласие `pyproject.toml`,
  двух установщиков и документа проверяет `tools/check_python_floor.py`.

### Изменено

- **Предел первого запуска стал измеренным: 2 000 файлов вместо 20 000.** Замер
  23.11.2026: 500 файлов — 48 с, 2 000 — 501 с, то есть зависимость ≈ n^1,7, и
  20 000 файлов это около десяти часов. Предел = десятиминутный бюджет; отказ называет
  и число файлов, и причину.
- `INSTALL.md`: раздел «Почему нужна именно граница Python 3.13 и что делать на
  Debian 12» — два барьера (установщик и `pip` по `requires-python`) и оба пути.

### Проверено

- Самопроверка установщика 10 из 10; чекер конвенций — 51 проверка, 0 ошибок,
  0 предупреждений; гейт публикации — три порчи из трёх.

## [0.13.13] — 2026-11-23

### Добавлено

- **Публикация выпуска одним проходом** — `tools/release/publish_release.py`.
  Пересчёт таблицы источников стал шагом публикации, а не действием человека:
  `--stage` ставит в таблицу голову клона публикации, пересчитывает столбец сверки,
  собирает дерево и требует `verify_release` и «таблица называет текущую голову»;
  `--publish` коммитит, ставит тег, выгружает релиз и требует, чтобы после тега
  `check_sources_lag --mode published` сказал «ровно один». Причина: в 0.13.5
  таблица пересчитывалась отдельным коммитом и отставала от тега на два, а правило
  «так нельзя» лежало в документе и не срабатывало. Удаления из публикации
  инструмент не делает: это решение владельца, а не шаг.

### Изменено

- **Первый запуск: три страховки на живом проекте.** Чужой `.ragraf` в каталоге
  проекта отказывает первой же проверкой, до индексации, и называет установку-хозяина;
  проект больше предела в 20 000 файлов не индексируется «мастером» (честный отказ с
  указанием на `ensure`), а не ждёт молча; проект под git без правила `.ragraf/`
  получает предупреждение, что индекс попадёт в `git status`.
- Проверки данных в первом запуске идут ДО проверки окружения: чужий индекс и размер
  каталога — факты о файлах, они не должны зависеть от того, встали ли зависимости.

### Проверено

- Самопроверка установщика: 10 порч из 10 (добавлены «индекс чужой установки в
  проекте» и «`.gitignore` без правила»).

## [0.13.12] — 2026-11-23

### Исправлено

- **Окно недоступности при обновлении было не «миллисекунды», а вся сборка.** Окружение
  (`.venv`) уносилось из живого каталога в НАЧАЛЕ сборки нового дерева, поэтому установка
  не работала всё время копирования: замер на Debian — 88 отказов из 95 обращений за 9 с.
  Теперь `.venv` остаётся на месте до подмены и переезжает из `.bak` третьим
  переименованием; пути внутри него не меняются, поэтому перепривязка `pip install -e`
  больше не нужна и в окно не попадает. После правки: Debian — 5 отказов в полосе 58 мс
  (окно ≈ 60 мс) из 22 обращений, обновление 4 108 мс; Windows — 55 обращений за 7,3 с,
  ни одного отказа.
- **Чужое состояние больше не перезаписывается.** Установщик пишет маркер
  `<каталог>/.ragraf/install.json` (`install_path`, `version`, `written_at`). Запуск в
  каталоге, где маркер называет другой путь, отказывает кодом 2 с названием чужой установки.

### Добавлено

- Восьмая порча самопроверки `tools/installer/selftest.ps1`: чужое состояние не
  перезаписывается (8 из 8).
- В `docs/02_architecture/INSTALL.md` — раздел «Чего установщик не делает» и замеры окна
  на обеих платформах.

### Проверено

- Самопроверка порч 8 из 8; первый запуск на живом проекте (корпус уже был: `actual`,
  `capability=full`, 9 адресов `файл:строка`, 9 с) и на проекте без корпуса (`reindexed`,
  14 с, `capability=degraded` с причиной).

## [0.13.11] — 2026-11-23

Обновление перестало быть окном недоступности; диагностика стала проверкой.

### Fixed

- **Окно недоступности при обновлении — 2 678 мс → миллисекунды.** Прежняя схема
  уносила каталог в `.bak` перед распаковкой; замер: 5 из 5 параллельных обращений к
  `status` падали. Теперь новый каталог собирается рядом, состояние переезжает в него,
  подмена — два переименования.
- **`config/` корпусов терялся при обновлении:** реестр ссылался на конфиг, которого
  уже нет (`конфигурация не найдена`). Теперь конфиги переносятся: новые выигрывают по
  имени, остальные копируются.
- **Editable-установка после переноса показывала прежнюю версию** (путь к `src/`
  запомнен в окружении): установщик падал на собственной проверке. Теперь после переноса
  выполняется `pip install -e . --no-deps` — без сети.
- **Диагностика на заглушке Microsoft Store** печатала абзац текста вместо версии;
  теперь «НЕ ЗАПУСКАЕТСЯ» и 70 символов.

### Added

- **Проверка №7 в `tools/installer/selftest.ps1`:** у установки удаляется `.venv`, и
  диагностика обязана назвать сбой, а не сказать «всё хорошо» (7 из 7).
- **`docs/02_architecture/INSTALL.md`:** раздел обновления переписан с новыми замерами,
  добавлены разделы «Диагностика» и «Без сети» с измеренными кодами.

## [0.13.10] — 2026-11-23

Первый запуск без ложных ошибок, диагностика одним блоком, честное поведение без сети.

### Added

- **`-Diagnose` / `--diagnose`**: версия ОС и оболочки, все найденные интерпретаторы
  с вердиктом по `venv`, состояние установки, свободное место — один блок для письма
  в поддержку. Ничего не меняет на диске, секретоносные пути не читает.
- **`-FirstRun <каталог>` / `--first-run <каталог>`**: мастер первого запуска — `ensure`,
  `status` с честным `capability`, первая выдача `search`. Замер: три адреса `файл:строка`.
- **`tests/test_uninitialized_state.py`** (8 проверок, в группе `core`): первый запуск
  создаёт состояние и работает, недоступный каталог отказывает кодом 3 с причиной,
  текст исключения наружу не выходит.

### Fixed

- **`check`/`reindex` на корпусе без `.ragraf` выносили `OperationalError`** в отчёт
  вместо причины. Замер 23.11.2026: таймер на хосте писал в журнал «control.sqlite
  не существует». Теперь каталог состояния создаётся (первый запуск — не ошибка),
  а отказ остаётся только там, где запись невозможна.
- **Установка из живого дерева копировала его состояние:** `.ragraf`, `.staging`,
  `.work`, `.venv`, `node_modules` попадали в установленный каталог, и он объявлялся
  «чужим корпусом».
- **`$venvCarried` не был объявлен** до ветки «уже установлено»: повторный запуск
  падал с ошибкой StrictMode.

## [0.13.9] — 2026-11-23

Обновление при живом состоянии, таймер проверки вместо выдуманного демона.

### Added

- **Обновление сохраняет состояние.** `-Upgrade` и `--upgrade` переносят `catalog/`,
  `.ragraf`, файлы лицензии и виртуальное окружение из бэкапа в новую установку:
  реестр и лицензия не теряются, индекс не пересобирается заново. Замер: Windows 77 с
  без pip, Debian — 2 с.
- **Служба — таймер проверки свежести.** `--service` ставит `ragraf-refresh.service`
  (`Type=oneshot`, `ragraf -p <конфиг> check`) и `ragraf-refresh.timer`
  (`OnUnitActiveSec`, по умолчанию 15 мин). Флаги `--config`, `--service-user`,
  `--refresh-minutes`. Подкоманды `watch` в CLI не существует — юнит с ней падал.
- **Проверка №6 в `tools/installer/selftest.ps1`:** обновление на копии дерева с
  имитацией живого реестра — состояние и лицензия обязаны остаться на месте.
- **Свойство симлинка:** после установки ссылка обязана указывать на существующий файл;
  при удалении битая ссылка убирается с названной причиной.
- **`docs/02_architecture/INSTALL.md`:** разделы «Обновление», «Служба», «Без сети»
  с измеренными кодами возврата.

### Fixed

- **`203/EXEC` на службе.** `User=nobody` не мог выполнить venv под `/opt`, а юнит
  ссылался на несуществующий конфиг. Теперь свой пользователь, `chown`/`chmod`,
  обязательный `--config` и отказ вместо записи неработающего юнита.
- **Интерпретатор из домашнего каталога не годится для службы:** shebang venv указывает
  в `/home/<кто-то>`. Это теперь отказ с кодом 3 и подсказкой про `--service-user`.
- **Заготовки поставки ломали перенос:** пустые `catalog/` и `.venv` давали «already exists»
  на Windows, а на Linux `mv` клад состояние внутрь каталога (`catalog/catalog`).

## [0.13.8] — 2026-11-23

Установщик: одна команда на Windows 10/11 и на Linux, с самопроверкой на четырёх
заведомых порчах.

### Added

- **`scripts/ragraf-setup.ps1` + `ragraf-setup.cmd`** — установка на Windows:
  выбор и проверка каталога, `bak-<метка>` при замене версии, PATH пользователя,
  три проверки (`--version`, `ensure` на пробном проекте, `check`), отпечаток
  установки. Обёртка `.cmd` — единственный файл в CRLF.
- **`scripts/ragraf-install.sh`** — установка на Linux: режимы `--system` (`/opt/ragraf`)
  и без sudo (`~/.local/share/ragraf`), `venv` + `pip install -e ".[secrets]"`,
  симлинк в PATH, `--service` (systemd unit), `--uninstall`/`--purge`.
- **`tools/installer/selftest.ps1`** — самопроверка: четыре порчи (нет пакета,
  версия расходится, нет Python 3.13+ с venv, каталог внутри проекта) и контроль.
- **`docs/02_architecture/INSTALL.md`** — требования, коды возврата, таблица
  прогонов на обеих платформах и то, что не проверено.

### Fixed

- **Удаление больше не требует интерпретатора.** `--uninstall` отказывал
  «нужен Python 3.13» на Debian 12, хотя удалению Python не нужен: порядок шагов
  был неверен на обеих платформах.
- **Интерпретатор выбирается по пригодности.** App-bundled Python 3.13 проходит
  проверку версии и не имеет `venv` — установка падала после распаковки. Теперь
  кандидаты перебираются, отвергнутые называются.
- **Отставание таблицы: отсутствие клона — не отказ.** Ворота больше не валят
  сборку там, где клон публикации не настроен; вердикт называет это
  предупреждением, а не молчит.

## [0.13.7] — 2026-11-23

Цена ответа и замедление измерены и названы числом; план инсталлятора записан.

### Added

- **`docs/03_implementation/COST-AND-LATENCY.md`** — замер 23.11.2026 на корпусе
  из 1 005 файлов: ответы 1–9 тыс. символов и 1–24 адреса `path:line`; замена
  чтений 98,0 % (341 446 символов вместо 16 788 675); полная пересборка 514,8 с
  (≈ 0,5 с на файл), дешёвый путь `ensure` 0,48 с, `check` 1,66 с; свежесть на
  корпусе из 5 500 файлов без индекса — 265 с. Названо и то, что не доказано:
  `repo_map` 16,4 с (замерено, не объяснено), оценка для корпуса AutoClaw.
- **`docs/00_plan/INSTALLER-PLAN.md`** — план инсталлятора под Windows 10/11 и
  Debian 12: шаги, обязательные прогоны на этой машине и на `192.168.31.31`,
  четыре заведомые порчи, которые установщик обязан поймать.

### Fixed

- Таблица источников пересчитана на голову 0.13.6 (`36fe542`) и уезжает в этот
  релизный коммит — `check_sources_lag.py --mode published` подтверждает
  разницу ровно в один коммит.

## [0.13.6] — 2026-11-23

Два отставания, которые жили на честном слове, стали проверками.

### Added

- **Отставание таблицы источников считается.** `tools/release/check_sources_lag.py`
  читает голову из `docs/03_implementation/RELEASE-SOURCES.md` собранного дерева и
  считает коммиты до головы клона публикации. Режим `build` требует, чтобы таблица
  называла ТЕКУЩУЮ голову (релизный коммит станет следующим), режим `published` —
  ровно один коммит до тега. Вызов встроен в `gate_release`: без свежей таблицы
  ворота не проходятся.

### Fixed

- **В 0.13.5 таблица внутри архива отставала от тега на два коммита.** Причина —
  пересчёт был закоммичен отдельно (`6102b4f`), и он встал между названной головой
  и выпуском. Правило «не коммитить отдельно» лежало в документе и не сработало;
  теперь это отказ гейта с числом коммитов и их списком.

## [0.13.5] — 2026-11-22

Проверка, которая молчит, больше не считается выполненной — и счёт самих правил
стал проверкой.

### Changed

- **Молчащий набор больше не считается пройденным.** `tools/check_all.py` читает
  итог строкой «пройдено N … провалено M»; набор, вышедший с кодом 0 и не
  назвавший ни одной проверки, теперь помечается «МОЛЧИТ» и валит прогон. Формат
  итога приведён у девяти наборов (в том числе `test_contract_pin.py` — 242
  проверки), в сводке появилось 656 проверок, которых раньше не было видно.
- **Счёт ловушек стал свойством проверки.** `tools/check_trap_catalog.py` сверяет
  число в шапке внутреннего документа ловушек, длину его оглавления и указатель
  в правилах проекта; чекер вызывает его 50-й проверкой. Дефект, из которого это
  выросло: шапка говорила 57, оглавление шло до 60, указатель повторял 57.

## [0.13.4] — 2026-11-22

Два набора проверок были невидимы в сводке раннера — и один из них считал итог
неверно.

### Fixed

- **Итог двух наборов не разбирался раннером.** `tests/test_preflight.py` печатал
  «проверок N, успешно N−F, провалов F», `tests/test_provenance.py` — «N пройдено,
  M провалено». `tools/check_all.py` читает «пройдено N … провалено M», поэтому оба
  набора попадали в сводку как «0 пройдено, 0 провалено»: сто проверок (34 + 66)
  выглядели пройденными, ни разу не будучи посчитанными. Формат итога приведён к
  раннеру; разбор проверен тем же шаблоном, которым пользуется сводка.
- **Арифметика итога в `test_preflight.py`.** Счётчик `PASS` считает успехи, а
  итог называл его числом проверок и выводил «успешно» как `PASS − FAIL`: при двух
  провалах отчёт занижал и общее число, и число успехов. Теперь «проверок» — это
  `PASS + FAIL`.
- **Проверка таблицы источников зависела от состояния публикации.**
  `tests/test_documented_numbers.py` требовал, чтобы признак в таблице был «нет»,
  то есть чтобы живое дерево отличалось от опубликованного `main`. Сразу после
  выпуска они совпадают, и проверка падала на исправном генераторе («да» вместо
  «нет» при неизменённом `README.ru.md`). Теперь расхождение создаётся намеренно
  в песочнице, и проверяются оба свойства: признак «нет» и нетронутый столбец
  «sha256 в публичном main».

## [0.13.3] — 2026-11-22

Два дефекта, которые при прогоне группой выглядели как случайность.

### Fixed

- **Проба записи в каталог состояния имела ОБЩЕЕ имя.** `util.dir_blocker` писал
  `.ragraf-write-probe` и удалял его; два одновременных `index` одного корпуса
  мешали друг другу: один удалял пробу раньше второго, и второй получал
  `FileNotFoundError` — исправный каталог объявлялся недоступным. Отсюда 2 провала
  в `tests/test_parallel_index.py` при прогоне группой и «зелено» одиночно. Теперь
  имя пробы своё у каждого процесса (pid + случайный хвост). Набор проверок
  пополнен разделом 3 (8 одновременных проверок одного каталога); негативный
  прогон подтверждает, что с общим именем проверка падает.
- **Согласие версии стало свойством проверки поставки.** Версия повторяется в
  `CITATION.cff`, верхнем разделе `CHANGELOG.md` и — измерено при 0.13.2 — в двух
  манифестах плагина (`plugin/.claude-plugin/plugin.json`,
  `.claude-plugin/marketplace.json`). Первые три сверяла проверка, манифесты —
  только тест интеграции, и то при удачном порядке прогона. Теперь расхождение
  любого из пяти мест — отказ `tools/check_release_manifest.py` с именами мест.

### Changed

- В паспорте проекта §13 — порядок выпуска (пять мест версии) и описание
  состояния лицензии с оговоркой про `RAGRAF_CATALOG_DIR`.

## [0.13.2] — 2026-11-22

Продолжение покупки: проверено на чистой установке из архива 0.13.1, и два шага
оказались неверными в документах.

### Fixed — два дефекта, найденные прогоном пути покупки

- **Выпуск подменял заказанное издание.** У флага `--edition` в
  `tools/offline_license.py` было умолчание `enterprise`, и ветка выпуска
  передавала его как переопределение — заявка не читалась вовсе. Покупатель
  получал не то, что оплатил, а продавец дарил уровень — без единой ошибки в
  выводе. Теперь пустое значение означает «как в заявке».
- **Лицензии нужно три файла, а не один.** Без доверенного `edition.pub` та же
  лицензия читается как `untrusted` («авторство не подтверждено, платное издание
  не действует»). Это названо в README (шесть языков), в
  `docs/03_implementation/LICENSING-AND-BILLING.md` и в документе слоя.

### Documented — привязка к установке сверяется при приёмке, а не при чтении

Измерено: лицензия, выпущенная для песочницы, на живой установке читается как
действующая — отпечаток сравнивает шаг `accept`, а `edition.read_license`
проверяет только подпись и авторство. Значит привязка — учётная запись, а не
защита от копирования; так теперь и сказано в документе слоя и на сайте
(`/docs/buying/`), а граница закреплена проверками в `tests/test_offline_attest.py`
(92 свойства, было 88).

### Changed

- Таблица источников называет голову, её дату и тему одним фактом (было: новый
  хэш рядом с подписью прежней головы).
- В документе ловушек (в поставку не входит) — правило о сдвиге адресов
  `файл:строка` при правке большого файла и о гонке «правка во время прогона чекера».

## [0.13.1] — 2026-11-22

Выпуск покупки: лицензию стало возможно получить тем же продуктом, который её
покупает.

### Fixed — покупка была невыполнима кодом

- **Отпечаток установки считался только в закрытом модуле.** `license_offline.py`
  в сборку Community не поставляетcя, а `ragraf edition license-offline`
  отказывала по изданию — значит покупатель не мог выполнить и первый шаг
  (назвать свою установку), чтобы получить платное издание. Теперь отпечаток
  считает базовый слой: `ragraf edition --fingerprint` работает на любом издании.
  Подпись осталась в закрытом модуле: платное — это подпись, а не имя установки.
- **Гейт решал по имени операции, а не по режиму.** `request` и `accept` —
  сторона покупателя, `issue` и `transfer` — правообладателя. Список режимов
  покупателя объявлен в данных (`buyer_modes` в `edition_baseline.json`),
  позиционный вызов без режима получает строгий отказ.
- **Выпуск принимает ЧУЖОЙ отпечаток только с проверкой:** `--install`
  у инструмента правообладателя, набор полей и сходящийся `digest`; подменённый
  или неполный отвергается с причиной.

### Changed

- `tools/offline_license.py` больше не входит в сборку Community: это вход
  правообладателя, он требует закрытого модуля.
- В README (все шесть языков) путь покупки назван по коду: ключ подтверждает
  оплату, установка называет себя отпечатком, файл лицензии подписывает
  правообладатель. Проверок в `tests/test_offline_attest.py` — 88.

## [0.13.0] — 2026-11-23

Отчёт внешнего разбора на проекте заказчика (Windows-машина не проверялась,
Linux, Community, без модели смыслового поиска): 14 замечаний — 4 важных,
6 средних, 4 мелких. Два замечания клиент исправил сам и в репозиторий не
отправлял; здесь они закреплены проверками. Ниже — что было не так, чем
исправлено и какой проверкой удержано. Все замеры воспроизведены на своём
песочном корпусе (TypeScript + Astro), а не пересказаны по отчёту.

### Fixed — TypeScript и Astro: неверные ответы анализа

- **Стрелочные функции, константы и псевдонимы типов не давали символов.**
  В профиль TypeScript добавлены `function_values` (`arrow_function`,
  `function_expression`, `generator_function`) и `type_aliases`
  (`type_alias_declaration`): объявление `const` становится функцией только
  тогда, когда у него функциональное значение, поэтому `const port = 8080`
  функцией не считается. Замер на пробном корпусе: было 20 функций из ~134,
  стало все, включая псевдоним типа. Проверка — `tests/test_client_report.py`.
- **Вызов из другого файла не связывался с определением.** Новый модуль
  `src/ragraf/imports_js.py` читает строки импорта, а пост-проход индексатора
  заменяет заглушку `@ext:<name>` ребром на настоящее определение:
  `calls`/`derived`, `evidence_kind="import"`, уверенность 0.9, плюс ребро
  `imports` файл→файл. Строка доказательства переносится из заглушки, поэтому
  ответ несёт `path:line`, а не `path:None`. Алиасы `tsconfig.paths` названы,
  но не сделаны.
- **`dead_code` приговаривал живой код.** Рёбра `imports` учитываются как
  входящие ссылки, а файлы с непривязанными вызовами
  (`evidence_kind="external_call"`) больше не попадают в приговор: они уходят
  в `unproven` с именами вызовов и причиной, `limits` и
  `extra["unproven_count"]`. «Связи нет» и «связь не построена» — разные факты.
- **Файлы `.astro` не индексировались вовсе.** Новый извлекатель
  `src/ragraf/extract/astro.py` разбирает frontmatter и `<script>` профилем
  TypeScript с маскированием разметки при сохранении переводов строк, поэтому
  `path:line` указывает на настоящую строку. Формат `astro` внесён в реестр
  `formats.py`, расширение — в `config.LANG_BY_EXT`, `.astro` добавлен в набор
  языков разбора и в резолвер импортов.

### Fixed — честность ответа и состояния

- **Журнал расхождений записывал любое добавление и удаление как `modify`.**
  Вид берётся у самого расхождения (`d.kind`), а не подставляется словарём.
- **`neighbors` падал, если зарегистрировано больше одного корпуса.** Локальный
  `from . import store` внутри функции делал имя локальным на всю функцию и
  ронял `store.connect` выше (`UnboundLocalError`).
- **Запрос схемы базы падал при выключенных базах.** `db.enabled: false` в
  конфиге корпуса теперь спрашивается ПЕРВЫМ и в сборе, и в чтении: шесть
  операций (`db_schema`, `db_table`, `db_relations`, `db_sample`, `db_drift`,
  `db_cross`) отказывают с причиной, а отчёт индексации называет её текстом.
- **Статус писал «векторы доступны», когда векторов нет.** `index_status`
  разделяет `vector_library` (библиотека есть), `vectors_indexed` (сколько
  векторов в ревизии) и `vector_available` (библиотека И векторы), плюс
  `vector_note` с причиной.
- **Предупреждение о расхождении не снималось после возврата файла.** Журнал
  append-only, поэтому возврат пишется новой записью `restored`, а
  `stale_paths` и `drift_summary` читают ПОСЛЕДНЮЮ запись пути. История
  сохраняется: запись об изменении и запись о возврате остаются обе.
- **Индекс всегда пишется внутрь проекта.** Место не изменилось: от корня
  проекта считаются сумма корпуса и самоисключение `**/.ragraf/**`. Изменено
  поведение при недоступном каталоге: вместо `OperationalError:
  ...control.sqlite не существует` — код 3 и текст «индекс не создан: каталог
  недоступен для записи… индексируйте копию проекта». Проверка
  `util.dir_blocker` вызывается и в CLI, и в индексаторе (пути `ensure`,
  сторож, панель).
- **Повреждённый реестр молча обнулялся.** Новый `CatalogError`: при `entries`
  не словарём реестр не перезаписывается, рядом остаётся копия
  `catalog.json.broken-<ts>`, `catalog` отвечает кодом 2 с причиной.

### Changed — реестр форматов

- **Два формата без разборщика были не видны в панели.** Изображения
  (`.bmp`, `.gif`, `.jpeg`, `.jpg`, `.png`, `.tif`, `.tiff`, `.webp`) и архивы
  (`.zip`) числились в карте языков, но ни в одном формате: проверка «каждое
  расширение отнесено к формату» падала. Форматов в реестре стало **87**.

### Tests

- `tests/test_client_report.py` — 30 свойств по десяти замечаниям на песочном
  корпусе TypeScript + Astro.
- `tests/test_drift_restore.py` — 8 свойств: изменение, возврат файла, снятие
  предупреждения, сохранность журнала.
- Обе проверки внесены в группу `core` раннера `tools/check_all.py`.

## [0.12.0] — 2026-11-22

### Added — память фактов (`memory-facts`, уровень pro)

- **Пять операций фасада**: `fact_store`, `fact_recall`, `fact_replace`,
  `fact_forget`, `fact_history`. Факт адресуется тройкой `namespace`, `subject`,
  `predicate`, поэтому повторная запись того же утверждения не плодит строк, а
  добавляет версию.
- **Срок жизни скрывает, а не удаляет**: истёкший факт не виден поиску, но
  остаётся в истории; ни одной команды `DELETE FROM fact` в коде нет. Время
  приходит параметром хранилища, а не берётся из часов — иначе ответ перестал
  бы быть воспроизводимым.
- **Уникальность ключа — частичный индекс** `(namespace, subject, predicate)
  WHERE is_deleted = 0`: вторая живая запись того же утверждения отвергается с
  текущей версией в ответе, а не молча перезаписывает.
- **Причина забвения — в журнал заметок** (`NotesStore.add(task="fact_forget")`),
  отдельного поля и отдельного журнала нет: причина живёт там же, где остальные
  пометки о прогонах.
- **`src/ragraf/secretscan.py` — одна реализация поиска секретов** для всей
  поставки: возвращает имя найденного образца и место, но не значение. Модуль
  остаётся в Community, потому что это базовая безопасность.
- Проверка — `tests/test_facts.py` (37 свойств).

### Added — каталог навыков (`skills-catalog`, уровень pro)

- **Три операции**: `skill_catalog` (цена каждого навыка в байтах — до чтения
  тела), `skill_load` (постраничное тело: `offset`/`limit`, `sha256`,
  `next_offset=0` в конце), `skill_reference` (файл справки по имени).
- **Корень каталога — `<корпус>/docs/skills`**; выход за каталог закрыт двумя
  отказами с причиной: `bad_name` (имя не по шаблону) и `path_jail` (путь с
  каталогами), поэтому `../SKILL.md` не читается ни при каких настройках.
- **Бюджет 65 536 байт в ответе**: агент видит, сколько уже прочитано, и не
  узнаёт размер только после того, как прочитал.
- В командной строке страница задаётся `--chars` и `--offset`, а не `--limit`:
  у `--limit` умолчание 50, и страница в 50 символов была бы тихой обрезкой.
  В фасаде параметр называется `limit` (0 — всё тело), и это разные имена с
  разными умолчаниями намеренно: в CLI умолчание означает «сколько отдать», в
  фасаде — «сколько просят всего».
- Проверка — `tests/test_skills_catalog.py` (32 свойства).

### Fixed — граница издания: `contract_diff.py`

- Модуль сравнения двух подписей (возможность `contract-pin`, издание
  enterprise) лежал в общем дереве и **уезжал в публичную сборку**. Теперь он
  объявлен в `pro_only`, исключён из Community вместе со своим тестом, а
  `pin.py` остался в Community: колонка `observed_hash` в журнале вызовов —
  базовая телеметрия, а не платная часть.
- Дефект закрыт проверкой, а не обещанием: `tools/check_pro_features.py
  --feature contract-pin` и 49-я проверка чекера `Test-ContractPinWiring`.

### Changed — чекер

- 48 → **49 проверок**: три из них — один механизм (`Get-ProFeatureWiring`) для
  трёх платных возможностей. Проверка формулируется через свойство (объявление в
  базовой линии, код в фасаде, инструмент MCP, путь в CLI, файл в `pro_only` и
  отсутствие в Community), а не через написание.

## [0.11.0] — 2026-11-10

### Added — отчёт выпуска внутри поставки (X21)

- **`RELEASE-REPORT.md` — артефакт поставки**: собирается из того же
  `ops_pins.json`, что лежит рядом, поэтому не может ему противоречить;
  версия, состояния пинов, поведение, вердикт и (при `--previous`) раздел
  «что изменилось».
- **`gate_release.check_report_artifact`**: отчёт обязан совпадать с набором
  по байтам; подмена версии или вердикта — блокировка. Отчёт, лежащий в
  сборке без объявления в `artifacts`, — тоже блокировка.
- **`checksums.sha256` покрывает артефакты**: отчёт и `ops_pins.json` входят
  в суммы.
- `build_release.py --previous` — прошлый выпуск для раздела «что изменилось»;
  состояние выпуска считается в одном месте (`tools/release/release_report.py`).
- `tests/test_release_gate.py` — 40 → **51 проверка**.

### Added — что изменилось с выпуска, в машинном виде (X20)

- **Блок `changes` в JSON**: `ops_changed`, `tools_changed`, `samples_changed`
  (имена + места, без значений), `history_since` (число смен и авторы). Ключи
  есть всегда — пустые значения, а не отсутствие ключей.
- **Сводка не длиннее 15 строк**, перечни сокращаются «и ещё N»; полный перечень
  остаётся в JSON.
- **Отчёт выпуска собирается из того же `state`**, что и вердикт ворот:
  `release.py --report <файл>` пишет markdown через `gate.summary_markdown`,
  поэтому расхождение формулировок невозможно.
- `tests/test_release_gate.py` — 24 → **40 проверок**.

### Added — машинный итог выпуска (X19)

- **`--json-out <файл>` и `--json`**: итог ворот в машинном виде — `schema`,
  `version`, `states` (ops / tools / behaviour), `verdict`
  (`allowed` / `allowed_with_warnings` / `stopped`), `verdict_text`,
  `exit_code`, `blocks`, `warnings`, `actions`. Детерминирован: без времени и
  путей машины.
- **Один источник для трёх представлений**: `verdict_of` считает вердикт один раз,
  а `render_summary`, `summary_markdown` и `summary_json` только показывают его.
- **Код возврата — из вердикта**: 0 — разрешено, 1 — остановлено, 2 — ошибка
  вызова; расхождение вердикта и кода ловится набором.
- Новый набор `tests/test_release_gate.py` (24 проверки, группа core) — без
  запуска полного гейта: вердикт ↔ код, схема, детерминизм, совпадение
  markdown и JSON, файл и stdout сразу.

### Added — итог выпуска одной строкой (X18)

- **Ворота печатают итог ВСЕГДА** и заканчиваются одним вердиктом:
  `разрешена` / `разрешена с предупреждениями: …` / `остановлена: <причина>`
  плюс строка действия. Раньше решение собиралось читателем из пяти строк.
- **Три состояния рядом**: описания операций, описания инструментов, поведение.
- **«Поведение не проверено» — отдельный вердикт**: если все пробы
  деградированы или их нет, публикация разрешена, но с этой оговоркой, а не с
  зелёным «всё хорошо» (`gate.behaviour_state`).
- **`--report <файл>`** пишет тот же итог в markdown — без времени сборки и путей
  машины, поэтому два прогона дают одинаковые байты.
- **Отчёт выпуска (`release.py`) знает пробы**: сверено/изменилось/не снималось,
  а с `--previous` — сравнение с прошлым выпуском.
- `tests/test_contract_pin.py` — 225 → **242 проверки**.

### Added — чистый хеш отказа, отбор проб и виды изменений (X17)

- **Хеш отказа больше не зависит от машины**: `pin.clean_text` заменяет
  абсолютный путь последним сегментом, маскирует номер ревизии (`rev-*`) и
  длинный хеш (`<хеш>`). Два корпуса в разных каталогах с одним кодом дают один
  хеш (замерено).
- **Отбор проб**: `contract_pin_sample` получил `only_changed` и `except`
  (`--only-changed`, `--except`), поэтому приём одной правки не подписывает весь
  набор; пустой отбор — отказ с причиной.
- **Виды изменений в отчёте ворот**: «по видам: длина списка 1, значение 1» —
  по тексту пути, без единого значения из ответа.
- **Принятия видны в истории**: `contract_pin_history --contract-kind sample`
  возвращает строки вида `sample` (список видов — `pin.HISTORY_KINDS`).
- `tests/test_contract_pin.py` — 208 → **224 проверки**.

### Added — пробы без индекса, пути в манифесте, приём из сборки (X16)

- **Деградированная проба** (`sampled_degraded`): когда условие не выполнено,
  вызов всё равно делается, и хешируется **ответ-отказ**. «Нет индекса» больше
  не белое пятно: видно, что именно операция отвечает. `not_sampled` остаётся
  только там, где вызов невозможен (нет вызывающего, вызов бросил исключение).
- **Пути в манифесте**: `samples.probes.<операция>.paths` — короткий список мест
  расхождения без значений; детерминирован, два прогона сборки дают одинаковые
  байты (замерено).
- **Ворота называют место**: `поведение с выпуска 0.10.0: изменилось у 1
  (catalog: corpora (длина 1 → 2))` — без вывода значений.
- **`build_release.py --accept-samples --approved-by "<кто>"`**: принять снятые
  пробы как поведение выпуска; без имени — код 2 и причина. Строка истории
  `sample` хранит автора, пометку и прежний хеш.
- `tests/test_contract_pin.py` — 192 → **208 проверок**.

### Added — пробы в выпуске, условия и приём поведения (X15)

- **Пробы попадают в `ops_pins.json`** (`samples.probes`, схема 3) — только хеши
  и итог, без значений и времени; ворота с `--previous` печатают «поведение с
  выпуска X: изменилось у N (имена)».
- **Список проб объявляет метод, аргументы и условие**: `catalog`, `freshness`,
  `index_status`, `route` (единственная с аргументами), `usage`. Имя метода
  берётся из объявления — для `usage` это `usage_summary`, и прежнее `op_usage`
  давало `not_sampled` незаметно.
- **`needs`** (`config` / `index` / `journal`): не готово — `not_sampled` с
  названным условием, а не пустое совпадение.
- **Разница называется путями** (`corpora[1]`, `totals.changed`, `b (появилось)`),
  а не словом «изменилось».
- **`mode=accept`** — принять новое поведение: требует `--approved-by` и пишет
  строку `pin_history` вида `sample` с прежним хешем, поэтому «изменилось»
  нельзя погасить молча.
- `tests/test_contract_pin.py` — 173 → **192 проверки**.

### Added — проба поведения (X14)

- **Операция `contract_pin_sample`** (CLI `query contract_pin_sample`, инструмент
  `ragraf_contract_pin_sample`): вызывает операцию на фиксированном наборе
  аргументов и хеширует ответ без изменчивых полей (ревизия, свежесть,
  длительности, номера сеансов). `mode=take` записывает пробу, `mode=compare`
  сверяет с записанной и называет расхождения.
- **Закрыт названный слепой участок**: правка, не меняющая форму (имя, параметры,
  ключи ответа), больше не проходит молча — проба её видит, пин по-прежнему
  остаётся `agreed` (это разные вопросы, и они названы по отдельности).
- **`not_sampled` вместо пустого совпадения**: вызов, который нельзя сделать
  (нет индекса), назван причиной; «не пробовалось» не считается «совпало».
- **Ворота печатают состояние проб**: расхождение поведения — предупреждение,
  а не отказ; сами пробы ворота не запускают.
- Таблица `pin_sample` в `control.sqlite`; поверхность — **79 операций**,
  **86 инструментов** (отпечаток `5193a7925966`).
- `tests/test_contract_pin.py` — 154 → **173 проверки**.

### Added — журнал смен как операция (X13)

- **Операция `contract_pin_history`** (CLI `query contract_pin_history`, инструмент
  `ragraf_contract_pin_history`): каждая смена описания отдельной строкой —
  имя, вид контракта, автор, отметка, возраст, `previous_hash`; фильтры по виду
  (`op`/`tool`/`all`) и по имени, предел; у последней смены есть адрес в журнале
  (`pin_history#id`). Пустая история названа отдельным состоянием.
- **Срок хранения истории** — 20 последних смен на объект и все за 180 дней;
  чистка выполняется при подтверждении и называет, сколько строк убрала;
  строки, на которые ссылается журнал событий, не удаляются.
- **Сводка «кто менял»** — счётчик смен по авторам и объектам с прямым указанием,
  что это не оценка качества.
- **Ворота выпуска печатают смены с прошлого выпуска** и их авторов.
- Поверхность: **78 операций**, **85 инструментов** (отпечаток `3ea30d784b87`).
- `tests/test_contract_pin.py` — 132 → **154 проверки**.

### Added — выпуск одной командой и разрешённые поломки (X12)

- **`tools/release/release.py`** — весь выпуск по порядку: сборка → ворота →
  подтверждение пинов → отчёт. Отказ сборки или ворот останавливает следующие
  шаги, пины не трогаются.
- **Без `--approved-by` выпуска нет**: имя подтверждающего не берётся ни из
  окружения, ни из git; подстановки нет.
- **`note` пина = версия + причина**, поэтому по `pin_history` видно, какой
  выпуск какой набор принял.
- **`--allow-breaking` + `--break-reason`** в воротах: поимённое разрешение
  ломающего изменения; без причины — отказ (код 2), чужое имя ломающее не
  пропускает.
- **Отчёт выпуска** печатает версию, оба состояния контракта, возраст пина,
  дату последней смены набора, сводку с прошлым выпуском и разрешённое.
- `tests/test_contract_pin.py` — 118 → **132 проверки**.

### Added — история пинов и совместимость по версии (X11)

- **`pin_history`** — история смен набора (`op`, `kind`, `hash`, `approved_at`,
  `approved_by`, `note`, `previous_hash`); строка пишется только при смене хеша,
  повторное подтверждение журнал не растит.
- **`contract_pin_status`** отдаёт `history`, `changed_at` и
  `changed_age_seconds`: «принято давно, менялось вчера» отделено от «принято
  вчера, с тех пор не менялось».
- **Ворота выпуска получили `--previous`** (`gate_release.check_contract_diff`):
  сводка с прошлым выпуском, и решение по версии — ломающее разрешено только
  при смене мажорной версии, иначе публикация останавливается с именами
  объектов и причиной; без `--previous` — предупреждение, а не отказ.
- `tests/test_contract_pin.py` — 106 → **118 проверок**.

### Added — контракт инструментов MCP и сводка изменений (X10)

- **Второй контракт:** пин теперь покрывает и инструменты MCP — имя, схема
  входа целиком (вложенные объекты, `enum`, границы) и пометки безопасности
  (`pin.tool_description`); схема разбирается из `TOOLS`/`_TOOL_META` разбором
  AST (`surface.tools_from_file`), а не регуляркой.
- **Те же таблицы:** `op_pin.kind` и `pin_event.contract` добавлены догоняющей
  миграцией; старые журналы читаются как «всё — операции».
- **Наблюдение на вызове:** каждый вызов известного инструмента пишет свой хеш
  (`mcp_server._observe_pin`); неизвестное имя и ошибка аргументов дают
  `pin_break` вида `tool`.
- **Операция `contract_diff`** (`src/ragraf/contract_diff.py`) — два файла
  `ops_pins.json` → добавленное, исчезнувшее и изменённое, раздельно по трём
  корзинам: `breaking` / `additive` / `changed`; плюс `ragraf_contract_diff`
  и `--before/--after` в CLI.
- **`contract_pin_approve`** получил параметр `kind` (`op`/`tool`/`all`),
  `contract_pin_status` — состояние обоих наборов и сводное `pin_state_all`.
- **`ops_pins.json`** стал форматом 2: разделы `tools`, `details`,
  `tool_details`, `pin_state_ops`/`pin_state_tools`, `tools_total`.
- **Ворота выпуска** проверяют оба контракта: `diverged` по инструменту
  останавливает публикацию так же, как по операции, а при неполноте отчёт
  говорит, какая сторона не подтверждена.
- `tests/test_contract_pin.py` — 87 → **106 проверок**.

### Added — пин на выпуск (X9)

- **Состояние набора** в `contract_pin_status`: `none` / `agreed` / `diverged` /
  `partial` (`pin.state_payload`, `src/ragraf/pin.py:391`); расхождение
  перекрывает неполноту. В ответе операции — `pin_state` и `pin_age_seconds`.
- **Ворота выпуска** (`tools/release/gate_release.py:311`): `diverged` и
  `partial` останавливают публикацию, в отказе — имена операций, возраст пина и
  одна команда подтверждения; `none` — предупреждение и проход.
- **`ops_pins.json` в поставке** (`tools/release/build_release.py:191`):
  операция → хеш описания упакованного кода плюс подтверждённый набор.
  Объявлен артефактом манифеста; после сборки сверяется с КОДОМ сборки
  (`tools/release/gate_release.py:355`).
- **Вид отказа `pin_unaccepted`** в закрытом списке `util.next_action`: одна
  команда подтверждения и для отказа операции, и для ворот выпуска.
- `tests/test_contract_pin.py` — 62 → **87 проверок** (состояния, ворота,
  артефакт, склонение возраста, подсадка на состояние).

### Fixed — контракт операций (Enterprise)

- **Описание берётся у работающего кода, а не у корпуса**
  (`src/ragraf/pin.py:92`, `src/ragraf/surface.py:134`). До правки хеш читался
  только из `<корпус>/src/ragraf/facade.py`: у любого чужого корпуса такого
  файла нет, наблюдение писало пустую строку и расхождение не возникало
  никогда. Замер: `RevoAp` и `AMD` — отказ до правки, 76 операций и одинаковый
  хеш `search` после.
- **`pin_break` — только первый неуспешный вызов после расхождения**
  (`src/ragraf/pin.py:310`): повтор того же вызова записи не добавляет,
  другая операция или другое расхождение — дают свою. Связь идёт сначала на
  расхождение той же операции (`src/ragraf/pin.py:285`), и только если своего
  нет — на последнее, с пометкой в `detail`.

### Added — точка записи в MCP

- **Неизвестный инструмент и ошибка аргументов** через MCP попадают в журнал
  контракта (`src/ragraf/mcp_server.py:2427`, `src/ragraf/mcp_server.py:3313`):
  сценарий «плагин обновился, а клиент работает по старому контракту» приходит
  именно так, а не через командную строку. Классификация: `TypeError` и
  `KeyError` — `bad_arguments`, прочие сбои поводом не считаются.
- `tests/test_contract_pin.py` — 30 → **62 проверки** (чужой корпус, правило
  «первого», точка вызова MCP, подсадка на источник описания).

## [0.10.0] — 2026-11-10

Этапы X7 и X8: закрыты три остатка девяти блоков плана, план закрыт
(восемь блоков закрыты, один частичен — пин на живом корпусе остаётся
подтверждением человека). Числа поверхности:
**76 операций**, **83 инструмента MCP**, **20 возможностей** (Pro 14).

### Added — возможность `provenance` (Pro)

- **Операция `stale_cascade`** (`src/ragraf/provenance.py`): каскад по рёбрам
  факт → факт от изменённых входов, отчёт «что пересчитать» с адресом,
  расстоянием и причиной (`cause_fact_id`, `input_fact_id`), `outside_cap` за
  пределом глубины. `apply` ставит пометки в `fact_stale`, `clear-marks`
  закрывает их после пересчёта. При индексации пометки ставятся автоматически:
  изменение входа доказывается `sha256` версии документа в предыдущей ревизии.
  Проверка — `tests/test_provenance.py` (66 свойств).

### Added — возможность `quality-loop` (Pro)

- **Операция `quality_trace`** (`src/ragraf/quality_traces.py`): подтверждённый
  сбой сохраняется целиком — объявление кейса, шаги сеанса, решения гейта,
  ревизия индекса, отпечаток содержимого. Повтор называет вердикт
  `still_failing` / `fixed` / `other_rev` / `not_reproducible`; «исправлено»
  заявляется только на той же ревизии. Пройденный кейс не пишется, повтор
  сбоя не плодит записей. Проверка — `tests/test_quality_traces.py` (42 свойства).

### Changed — контракт операций (Enterprise)

- `pin_break` пишется не только для неизвестного имени, но и для ошибки
  аргументов (`bad_arguments`): единая точка — разбор командной строки.
  Причина берётся из закрытого списка, вне списка — отказ.

## [0.9.0] — 2026-11-09

Шесть этапов по плану доработки: происхождение фактов, единый счёт поверхности,
якоря замысла, кейсы поведения, осмотр корпуса до индексации и пиннинг подписи
операций. Числа поверхности: **74 операции**, **81 инструмент MCP**,
**20 возможностей** (Pro 14).

### Added — возможность `provenance` (Pro)

- **Операции `doc_asof` и `dependents`** (`src/ragraf/provenance.py`): у факта
  появились время действия (`с 12.03.2026`, `до 2026-06-01`, `бессрочно`) и
  цепочка вывода — из какого документа факт получен и на что он сам влияет.
  Неразобранный интервал даёт названную причину, а не «примерно».
- Слой происхождения живёт в существующем хранилище корпуса, второго
  хранилища фактов нет. Проверка — `tests/test_provenance.py` (42 свойства).

### Added — якоря замысла в `contract-drift` (Enterprise)

- **`src/ragraf/anchors.py`**: контракты и карта модулей читаются из маркеров в
  комментариях (`START_MODULE_CONTRACT`, `START_CONTRACT`, `MODULE_MAP`), код
  остаётся стерильным.
- Видов дрейфа стало 11 (было 6): добавлены `anchor_conflict`, `markup_malformed`,
  `map_mismatch`, `declared_edge_missing`, `computed_edge_unexpected`. Манифест
  главнее якоря; конфликт — находка с двумя адресами, а не тихий выбор.
- У операции `contract_drift` появилось поле `source` (`manifest` / `anchors` /
  `both`). Проверка — `tests/test_contracts_anchors.py` (35 свойств).

### Added — кейсы поведения и парные прогоны `quality_pair` (Pro)

- **`src/ragraf/quality_cases.py`**: фиксированные кейсы «вопрос → ожидаемая
  находка», оценка набора и сравнение двух прогонов; в отчёт качества добавлен
  блок `cases`.
- **Операция `quality_pair`** и инструмент `ragraf_quality_pair`: сравнение на
  тех же кейсах. Это не `quality_diff`, который по-прежнему отказывается
  выносить вердикт между ревизиями, — разница названа в самом ответе.
- Решения гейта читаются, а не дублируются. Проверка —
  `tests/test_quality_cases.py` (49 свойств).

### Added — возможность `preflight` (Pro)

- **Операция `preflight`**: до построения индекса отвечает, чего он будет
  стоить и что не покроется — сгенерированные файлы, динамические места,
  миграции; оценка времени с названной погрешностью. Ничего не создаёт.
- **Единый текст отказа**: закрытый список из девяти видов, у каждого —
  `problem` / `why` / `action` / `action_note` / `possible`. Вид вне списка
  поднимает исключение: опечатка не должна давать пустой совет.
- Проверка — `tests/test_preflight.py` (34 свойства).

### Added — возможность `contract-pin` (Enterprise)

- **Операции `contract_pin_status` и `contract_pin_approve`**: канонический хеш
  описания операции (имя, параметры с умолчаниями, ключи ответа) берётся из
  `surface` — второго описания нет; пин ставит человек, автоподтверждения нет.
- Наблюдение на каждом вызове: колонка `observed_hash` в журнале вызовов
  (догоняющая миграция; у старых записей NULL — «не наблюдалось»).
- События: `pin_mismatch` (описание разошлось с пином; оба хеша и возраст) и
  `pin_break` (вызов имени, которого уже нет в описании, — только после
  расхождения и со ссылкой на него). Проверка — `tests/test_contract_pin.py`
  (30 свойств).

### Changed — числа поверхности считаются в одном месте

- **`src/ragraf/surface.py` и `tools/surface_gen.py`**: число операций,
  инструментов, подкоманд, языков, форматов и возможностей берётся из кода
  (разбор AST, а не регулярка), документы содержат маркеры
  `<!-- surface:slot -->`, русские формы числительных выбирает код.
- Отпечаток поверхности (`digest`) считается без ревизии: иначе гейт краснел бы
  на неизменном коде.
- Числа в документации, расходящиеся с кодом, — провал
  `tests/test_documented_numbers.py` (76 свойств).

### Changed — навигация по документации

- Новые документы поставки: `docs/03_implementation/DOC-PROVENANCE.md`,
  `CONTRACT-ANCHORS.md`, `QUALITY-CASES.md`, `PREFLIGHT.md`,
  `CONTRACT-PIN.md`, `SURFACE-NUMBERS.md`, сводка `STAGES-X1-X6.md`.
- Оглавление `docs/index.md` дополнено строками «якоря замысла», «кейсы
  поведения», «подготовка корпуса», «пиннинг подписи», «сводка этапов».

## [0.8.0] — 2026-11-07

### Added — возможность `contract-drift` (Enterprise)

- **Операция `contract_drift`** (`src/ragraf/contracts.py`,
  `Facade.op_contract_drift`): сверяет внешний декларативный манифест (модули,
  зависимости, контракты, привязка по FQN) с вычисленным графом и возвращает
  расхождения с адресом `файл:строка`: `unbound_fqn`, `stale_crosslink`,
  `contract_violation`, `module_without_code`, `code_without_module`,
  `missing_verification`. Код остаётся стерильным: замысел живёт в манифесте,
  а не в комментариях-маркерах.
- **Инструмент MCP `ragraf_contract_drift`** и команда CLI
  `query contract_drift --manifest`.
- Возможность объявлена в `edition_baseline.json` (enterprise, shipped) и
  `enterprise/inventory.toml`; закрытый модуль исключён из Community-сборки.
- **Замер пользы** `tools/measure_contract_drift.py`: 40 привязок разрешены,
  precision/recall 1.0 на поставленных порчах, 77.8 мс на прогон.

### Changed — CI пригоден для собранного дерева и приватных изданий

- `ci.yml`: проверки сборки (`build_release --dry-run`, состав, запуск, подсадка)
  выполняются только на дереве разработки — собранное дерево не содержит
  `community/`, и прежние шаги падали «нет источника community/…». Тип раскладки
  определяется отдельным шагом и называется в логе.
- `codeql.yml`, `pages.yml`: на приватном репозитории без GitHub Advanced
  Security и включённого Pages джоба пропускается явно (`if`), а не падает
  «Code scanning is not enabled» / «Get Pages site failed».

### Fixed — числа в документах

- `EDITIONS-PRO.md`: свойства `test_editions` 114→118, `test_quality_loop` 153→158.
- `EDITIONS.md`: «семь платных возможностей» → «одиннадцать» с перечислением
  всех (включая `exclude-management`, `doc-ocr`, `doc-graph`, `contract-drift`).

## [0.7.0] — 2026-11-06

### Added — замки как наблюдаемый ресурс

- **Команда `locks`** (`src/ragraf/cli.py`): состояние всех файлов-замков —
  индексации корпуса и записи реестра. Каждый замок получает вердикт:
  `alive` (держится живым процессом), `silent` (процесс жив, но признак живости
  не обновлялся дольше порога), `dead` (процесса нет), `unknown` (файл не
  читается). `--clear` снимает только мёртвые и нечитаемые, `--force` требует
  `--reason`: снять замок работающего прогона — вторжение, а не уборка.
- **`Catalog.lock_report()` и `Catalog.clear_abandoned_locks()`** — тот же
  вердикт машинно, для панели, проверок и расписания.
- **Периодическая проверка** `tools/check_locks.py` (код 0 — чисто, 1 — есть
  `silent`, 2 — проверить не удалось) со своим `--log`; ставится в планировщик
  Windows (`Register-ScheduledTask`, раз в час).

### Added — видимость состояния в ответе

- **`freshness_limitation`** (`src/ragraf/watch.py`): если индекс принадлежит
  другому каталогу состояния (`RAGRAF_CATALOG_DIR`), свежесть не проверяется —
  и это называется отдельным полем, а не `stale`. `stale: false` при этом
  остаётся честным: «не проверено» и «устарело» — разные утверждения.
- **`code_stale`** (`src/ragraf/mcp_server.py`): отпечаток сборки считается по
  всем модулям пакета, живой процесс сравнивает его с диском (раз в 30 с) и при
  расхождении отвечает `code_stale: true` с обоими отпечатками и подсказкой
  «перезапустите сервер». Раньше отпечаток считался по одному файлу, и правки в
  `watch.py`, `catalog.py`, `ensure.py` живой сервер не замечал.
- **`registry_note`** в конверте ответа: итог записи прогона в реестр виден
  агенту, а не только в логе.

### Fixed — потеря ревизии и потеря замка

- **Захват замка был двумя шагами** (`exists` → `write_json`): два процесса
  одновременно видели «файла нет» и оба считали замок взятым. Теперь создание
  атомарное (`O_CREAT|O_EXCL`) с меткой владельца; снять или обновить можно
  только свой замок.
- **Возраст замка считался смертью владельца**: замок старше 15 минут
  захватывался независимо от живости процесса, то есть живой полный прогон
  (700 с на этом корпусе, 8,3 ч у зависшего корпуса HARNESS) отбирался вторым
  процессом. Теперь возраст ничего не решает: признак живости обновляет сам
  прогон на каждой стадии индексатора и раз в 32 файла (`Indexer.beat`).
- **Ревизия без записи в реестр**: прогон с отведённым каталогом состояния
  строил настоящую ревизию в живом индексе, а запись клал в копию реестра,
  которая умирала вместе с песочницей. Теперь корпус помнит свой каталог
  состояния (`registry_owner_dir` в журнале корпуса), сторож не пересобирает
  чужой корпус, а запись подтверждается чтением файла реестра: несовпадение
  `rev_id` — отказ, а не успех.
- **Проверка меняла то, на чём проверяет**: проверочные инструменты поднимали
  фасад со сторожем и пересобирали живой корпус при каждом прогоне доктрины
  (+1 ревизия и ~30 с). Теперь они читатели (`Facade(cfg, watch=False)`).

### Changed — числа и документы

- Подкоманд CLI — **25** (добавлена `locks`), операций фасада — 67,
  инструментов MCP — 74, проверок чекера — 46.
- Ловушки 54–57 в документе ловушек проекта: ревизия без записи, замки,
  проверка-писатель,
  старый код в живом процессе.

### Tests

- `tests/test_locks.py` — 13 свойств, включая гонку двух процессов на один замок.
- `tests/test_code_drift.py` — 5 свойств: отпечаток покрывает пакет, расхождение
  называется обоими отпечатками.
- `tests/test_registry_owner.py` — 14 свойств: чужой каталог состояния не даёт
  ревизии, запись подтверждается чтением, отказ виден в ответе.

## [0.6.0] — 2026-11-05

### Added — документный граф, темы и двухуровневый поиск

- **Документный граф** (`src/ragraf/docgraph.py`, `docgraph_extract.py`,
  `docgraph_ops.py`): слой фактов о документах — сущности, упоминания,
  отношения. Факт адресуется `path:line`, как и остальное в ответе.
- **Темы** (`src/ragraf/themes.py`): детерминированные кластеры сущностей и
  сводки по цитатам — один и тот же корпус не может дать два разных ответа.
- **Двухуровневый поиск** (`src/ragraf/duallevel.py`): «тема» и «конкретика»
  одним запросом; лексика ловит термин и не видит понятия, уровни их различают.
- **Единственный клиент LLM** (`src/ragraf/llm.py`): провайдер, ключ, отказ,
  кэш и счётчик вызовов в одном месте — у двух копий разошлись бы температура,
  таймаут и обращение с ключом.
- Новые инструменты: `doc_search`, `doc_search_levels`, `doc_get`, `doc_status`,
  `doc_ocr`, `doc_validate`, `themes`, `entity_neighbors`, `doc_relations`,
  `global_overview`. Всего инструментов MCP — **74**.

### Added — агентские интеграции и плагины

- Каталог `integrations/` — двенадцать клиентов с шаблонами MCP и объявленными
  уровнями: OpenClaw, Hermes Agent, Claude Code, OpenAI Codex CLI, OpenCode,
  Cline, Pi, DeepSeek Harness, AutoClaw, Cursor, Manus, LangChain. Сводная
  проверка — `tools/check_integrations.py`.
- Плагин Claude Code: `.claude-plugin/`, `plugin/`, `tools/package_plugin.py`,
  `tools/make_plugin_icon.py`, `tools/install_claude_code.py`.
- Плагин DeepSeek Harness: `tools/install_dsh_plugin.py`,
  `build_dsh_market_index.py`, `make_dsh_sandbox.ps1` и `src/ragraf/harness.py`.
  Причина отдельного модуля измерена: в HARNESS 44.7.0 мост хуков
  (`@deepseek-ai/dsh-hooks-claude-code`) больше не входит в сборку, поэтому мост
  и протокол разворачивает установщик, а не клиент.
- Замеры и гигиена: `tools/measure_usefulness.py`, `measure_answer_cost.py`,
  `check_secret_leaks.py`, `text_hygiene.py`.

### Changed

- Базовый список исключений индексатора — 33 правила: добавлены `.work`,
  `.claude`, `.venvs`, `*.egg-info`, `*.bak-*`.
- `config/*.yaml` исключён из корпуса RAGRAF: это настройки, а не код (тот же
  довод, что у `catalog/**`). Замер: 979 → **927** файлов, из индекса не ушёл ни
  один файл вне `config/`. Причина: `ensure` пишет конфиг НОВОГО корпуса именно
  сюда, поэтому регистрация любого проекта сдвигала сумму своего же корпуса.
- Статусы возможностей издания (`shipped` / `declared`) в
  `src/ragraf/edition_baseline.json` и их согласие с кодом.

### Fixed

- **Конфигурация корпуса перечитывается по отпечатку файла.** MCP-сервер держал
  `ProjectConfig` в памяти от первого вызова, поэтому правка исключений не
  действовала до перезапуска: переиндексация от сервера построила ревизию с
  прежним списком — 979 файлов вместо 927.
- **Отсутствующий индекс отвечает причиной, а не падением.** `Facade` проверяет
  файлы хранилищ до их открытия (`IndexNotBuilt`), CLI отдаёт код 3 и текст
  «индекс не создан: нет файла …», MCP — причину вместо имени класса
  исключения (`OperationalError` ничего не говорил ни агенту, ни человеку).
- **`tests/test_mcp.py` снимает сервер по таймауту вместе с потомками.**
  Раньше `communicate(timeout=…)` оставлял дочерний процесс жить: он держал
  `catalog/catalog.lock`, и следующая операция ждала замок до 120 с.

### Числа

Активная ревизия `rev-1403`: **927 файлов, 6 655 узлов, 91 912 рёбер**;
реестр — **49 корпусов, 38 проиндексированы**. Числа в README остаются
датированным снимком 03.11.2026 и обновляются отдельным публикационным проходом:
они меняются от любой правки корпуса, и подставлять сегодняшнее значение в
историческую таблицу значило бы выдавать замер за константу.

## [0.5.6] — 2026-10-31

### Fixed — честность вида доказательства и самих проверок (этап 11)

Дополнение того же дня: работа шла после закрытия этапа 10, поэтому
изменения ниже относятся к этапу 11, а не к 0.5.6-исходному.

### Fixed — честность ответа целиком, а не только вызовов (этап 10)

- **Рёбра, ведущие в никуда (249 → 0).** Замер 30.10.2026 на rev-0925: из
  **78 996** рёбер **249** вели в узел, которого в ревизии нет, — все на адреса
  `@ext:` (230), `@file:` (12), `@table:` (4), `@php:` (3), и ни одного такого
  узла не было ни в одной ревизии хранилища. Такое ребро нельзя открыть по
  адресу, а ответ, показавший его, выдаёт вывод за связь: у связи нет ни
  определения, ни места. Теперь после сборки рёбер заводится узел-заглушка
  (`kind = 'external'`, файла и строки нет), поэтому каждый адрес ребра —
  существующий узел. Причина потери цели названа замером
  (`tools/measure_dangling_edges.py`): 235 рёбер — заглушка не создавалась,
  10 — цель есть, но имя неоднозначно, 2 — выдуманные рёбра, 2 — цель была в
  корпусе, и резолвер её не привязал.
- **Выдуманные рёбра к таблицам.** Два ребра `queries` из четырёх были
  выдуманы: литерал перевода «…No installation, no delivery update and no data
  migration» содержит слово `update`, и разбор таблиц читал следующее слово как
  имя таблицы — так в графе появились таблицы `and` (en_US) и `der` (de_DE),
  которых нет ни в одной базе. Теперь таблицы читаются только из литерала,
  который НАЧИНАЕТСЯ с операции SQL (`extract/php_ast.looks_like_sql_statement`);
  ведущие пробелы, скобки и SQL-комментарии допускаются.
- **Снимок `index_status` отдавал устаревший объём хранилища.** Отпечаток, по
  которому снимок признаётся годным, содержал только `graph` и `lexvec`: третье
  хранилище `control.sqlite` (этап 9) в него не входило, а записи SQLite сначала
  ложатся в `-wal`, не меняя ни mtime, ни размер основного файла. Следствие
  (замер 31.10.2026): ответ называл `control` **6 541 312** байт при фактических
  **6 586 368** — 45 056 байт расхождения, поймано
  `tools/check_storage_disclosure.py`. Теперь отпечаток включает все три
  хранилища и оба файла каждого (`*.sqlite` и `*.sqlite-wal`), сравнивая время И
  размер; снимок, отставший по объёму, не отдаётся. Свойство закреплено в
  `tests/test_storage_policy.py` (33 проверки).
- **Тесты оставляли мусор в живом дереве.** `tests/test_ensure.py` создавал
  корпус пробы в профиле пользователя, но конфигурацию продукт кладёт в
  `config/` проекта RAGRAF — и файл оставался в дереве; `test_cli_agent_env.py`
  убирал основной файл копии журнала, но не `-wal` и `-shm`. Замер 31.10.2026:
  **31** конфигурация пробы в `config/` (имя `_ragraf_ensure_probe_<pid>`) и
  **3** файла копии журнала в служебном каталоге `.staging` (663 КБ) накопились
  прогонами; каталоги индексируются, поэтому число файлов корпуса уехало
  961 → 967, а гейт публикации отказал «числа README не совпадают с активной
  ревизией». Оба набора теперь убирают за собой, остаток снят по явному списку
  (34 файла).
- **Сторож живого состояния обвинял набор за чужую работу.** Два прогона подряд
  назвали разных виновников, а поодиночке ни один живой реестр не трогал: на том
  же реестре работают долгоживущие процессы (MCP-сервер со сторожем), и их
  переиндексация законно меняет `updated_at`, `rev_id` и `indexed_at`. Сторож
  сравнивал байты; теперь сравнивает состав реестра (имена разработок), сдвиг
  отметки времени называет отдельной строкой, а появление тестовой разработки
  остаётся находкой. Та же правка в `tests/test_ensure.py`: он падал на байтах
  живого `catalog.json` примерно в одном прогоне из трёх-шести.
- **Набор проверок менял живое состояние и молчал о своих числах.** Два дефекта
  честности самих проверок, найденные первым прогоном `check_all`:
  `tests/test_mcp_http.py` удалял свои токены, но не строки журнала, которые
  сервер дописывал в `catalog/access_tokens.json`, поэтому раннер завершался
  кодом 1 с сообщением «ЖИВОЕ СОСТОЯНИЕ ИЗМЕНЕНО наборами»; теперь тест снимает
  файл до работы и возвращает его побайтово, а факт возврата проверяется
  свойством. `tests/test_mcp.py` печатал `[OK ]`/`[FAIL]` без сводки, и раннер
  писал «0 пройдено, 0 провалено» при двадцати выполненных проверках — добавлен
  счётчик и строка `ИТОГ`. В `test_graph_honesty.py` добавлены свойства «сторож
  живого состояния не видит изменений там, где их нет» и «замечает правку
  набора» (47 свойств). Итог группы `core`: 58 наборов, 1 684 проверки,
  0 провалов, два прогона подряд.
- **Счётчик выводов противоречил примечанию.** `evidence.edge_evidence` называло
  выводом `signature_match` и `name_inference`, а `DERIVED_KINDS` считал только
  `name_inference` — доля выводов была занижена более чем вдвое (7 % вместо 16 %).
  `signature_match` добавлен в список выводов: привязка по имени и месту
  объявления остаётся выводом. Сводка печатает три величины раздельно —
  подтверждено CPG, выведено, внешних вызовов.
- **«77 % выводов» описывали внешние вызовы, а не догадки о проекте.** Все
  **55 632** ребра с видом `name_inference` вели в узлы `external`
  (`python:print`, `python:get`, `javascript:push`) — то есть в символы, которых
  в корпусе нет; привязок по одному имени к определениям проекта было **ноль**.
  Добавлен вид `external_call` («цель вне корпуса»): он вычисляется при записи
  по таблице узлов ревизии и при чтении для старых ревизий, не причисляется к
  «выведенным» и называется отдельной строкой в `callers`/`callees`. После
  разделения (rev-0988): `external_call` 55 823, `signature_match` 11 617,
  `cpg_call` 5 068, `name_inference` **0**.
- **Мёртвая ветка привязки по имени класса.** В `indexer._resolve_external_names`
  `cls_part` вычислялся, но поиск выполнялся только при `cls_part is None` — то
  есть для имён БЕЗ `::` не выполнялся никогда. `use App\Pipeline\Engine`
  (2 ребра `imports`) не привязывался, хотя класс с таким полным именем в
  ревизии ровно один. Ветка реализована, привязка требуется только при РОВНО
  ОДНОМ объявлении.

### Added — порог достоверности как решение, а не как тайна

- **Параметр `min_confidence`** у операций `callers`, `callees`, `impact`,
  `slice`, `references` и ключ `--min-confidence` в CLI, `min_confidence` в MCP.
  Значение по умолчанию (0,5) не изменилось: менять его можно только замером.
- **Ответ называет правило отсечения ВСЕГДА**, а не только при пустом
  результате: «порог достоверности 0.5 (по умолчанию): отсечено связей 774;
  доказанные связи (stated) не отсекаются ни при каком пороге». `confidence_floor`
  и `confidence_floor_source` (`default` | `min_confidence`) — в результате.
- **Сводка вида доказательства в `references`:** у каждой связи `evidence_kind`,
  `evidence_label`, `evidence_how`; сводка — в поле `evidence`.

### Added — вид доказательства за пределами `callers`

- `db_relations`, `dead_code`, `entrypoints`, `doc_search`, `doc_get` теперь
  прямо говорят, что вопрос «чем подтверждён вызов» к ним **не применяется**
  (поле `evidence.applies_to_calls = false`) и называют свою природу
  доказательства: объявленный внешний ключ против вывода по имени колонки,
  две независимые проверки вердикта, ребро против литерального упоминания,
  текст документа.
- Метрики целостности в покрытии ревизии: `refs_dangling_edges` (ноль пишется
  явно: «проверено, дефекта нет» — это не то же, что «проверки не было») и
  `refs_stub_nodes`. Стадия `refs` видна в `stage_timing`.

### Added — CPG по полному имени: измеримое число вместо нуля

- `by_fullname_norm` — привязка по полному имени, приведённому к нашей форме
  `путь:метод`. Замер на rev-0931: **5 053** ребра привязано так, `by_fullname`
  (буквальное имя Joern) — по-прежнему 0, и причина названа числом: **44 819**
  записей из 45 491 приходят с заглушкой `<unknownFullName>`, то есть полного
  имени у CPG для Python просто нет. Единственная измеренная альтернатива —
  добавить класс в наш `fqn` (сейчас метод записан как `путь:метод`), и это
  отдельная правка экстрактора, а не настройка.
- Строка отчёта о способах привязки собирается одной функцией
  (`indexer._cpg_how_note`) вместо трёх копий на трёх путях получения вызовов:
  копии разошлись бы молча.

### Tests

- **`tests/test_graph_honesty.py` — 47 свойств** в группе `core`: ни одно
  ребро не ведёт в отсутствующий узел; заглушка не выглядит объявлением (нет
  файла); текст со словом `update` не даёт таблицы; подсадка «ребро в никуда»
  видна аудиту и закрывается повторной материализацией (идемпотентно);
  каждая операция со связями называет вид доказательства либо говорит, что
  вопрос к ней не применяется (включая `policy_trace`, где ветви — текст, а
  вызывающие — рёбра); порог из вызова попадает в ответ и отвергается вне
  диапазона 0..1.

### Fixed — прогон проверок больше не делает корпус устаревшим

- **Журналы прогонов наборов лежали внутри корпуса.** `tests/test_mcp_http.py`
  пишет журнал прогона в `tests/test_mcp_http_out.txt`, а корпус индексирует
  `**/*.txt`. Замер 31.10.2026: прогон набора переписал файл (2 193 -> 1 160
  байт, другой sha256), сумма корпуса изменилась, и следующая операция
  заплатила переиндексацией **47,3 с** — при том что содержимое файла (журнал
  запуска сервера) коду не нужно. Правка: `**/*_out.txt` в исключениях корпуса,
  рядом с `.staging` и `catalog`, с причиной и замером в самом конфиге.
- **Замер до и после пересбором корпуса:** выпадает ровно **2** файла
  (`tests/test_access_live_out.txt`, `tests/test_mcp_http_out.txt`), файлов
  кода среди них **0**, других изменений нет. Состав корпуса **936 -> 934**
  файла; узлы и рёбра не изменились (5 895 / 80 363), потому что оба файла
  текстовые и узлов не давали.
- **Приёмка:** прогон `tests/test_mcp_http.py` (20 проверок, 0 провалов)
  переписал журнал, а `ragraf check` после него ответил «переиндексация не
  требуется» — до правки в этом месте была переиндексация на 47,3 с.
- **Свойство закреплено проверкой:** `tests/test_exclude_configs.py`, раздел 5
  (24 проверки вместо 21) — правило есть в конфиге; в скане корпуса нет ни одного
  пути `*_out.txt`; и есть отрицательный контроль «скан не пуст», иначе проверка
  проходила бы на пустоте. Подсадка (правило испорчено) даёт ровно 2 провала.
- Файлы уже были исключены из git (`.gitignore`, строка `tests/*_out.txt`) и из
  поставки (манифест с причиной: журнал содержит выданный токен панели).
  Теперь они не попадают и в индекс — по той же причине: это результат прогона,
  а не исходник.

### Fixed — проверка манифеста убирает песочницу до выхода

- **Плавающий провал чекера: `ragraf-manifest-check-<случайное>` в `%TEMP%`.**
  Чекер сравнивает список каталогов `%TEMP%` до и после запуска
  `tools/check_release_manifest.py`; уборка висела только на `atexit`, и один
  прогон из нескольких оставлял каталог в окне измерения (Windows держит
  удаляемые файлы открытыми ещё мгновение после выхода дочернего процесса).
  Следствие: полный прогон чекера заканчивался `44 из 45` и «FAIL», хотя дерево
  и поставка были целы.
- **Правка:** уборка идёт явно перед `return report()` с пятью повторами и
  растущей паузой; `atexit` остался запасным путём. Если каталог всё же не
  убран, печатается `NOTE: песочница проверки не убрана: <путь>` — остаток
  виден, а не выясняется чекером задним числом.
- **Замер:** прогон проверки руками — 436 каталогов `ragraf-manifest-check-*`
  в `%TEMP%` до и 436 после (уборка состоялась), выход 0, осмотрено 422 объекта.
- **Проверка отдельной проверкой чекера:** `-Only ReleaseManifest` — PASS,
  и полный прогон после правки даёт `45 проверок, 0 ошибок`.

### Fixed — уборка фикстуры переживает блокировку файла

- **`tests/test_drift_e2e.py` падал на уборке, а не на проверке.** Полный прогон
  core 31.10.2026: `shutil.rmtree(PROJ)` →
  `PermissionError: [WinError 5]` на
  `tests/fixtures/proj/.ragraf/cpg/tmp/jna-…/jna….dll` — файл держал процесс
  Joern, поднятый СОСЕДНИМ набором, и отпускал его через мгновение. Итог прогона
  был **57 из 58** при 0 проваленных проверках: набор, чьё дело — проверять
  дрейф, не дошёл до своих проверок.
- **Правка:** уборка идёт через `_rmtree_locked` — шесть попыток с растущей
  паузой; на последней отказ поднимается, чтобы настоящая блокировка была видна.
- **Замер после правки:** набор проходит дважды подряд (103,9 с), полный прогон
  core — **58 наборов, 1 684 проверки, 0 провалов** (1 712,3 с), живое состояние
  не изменено, `ragraf check` после прогона — «переиндексация не требуется».
- **Замечено отдельно (не исправлено):** `test_drift_e2e.py` печатает «все
  проверки пройдены» без сводки, поэтому раннер пишет `0 пройдено, 0 провалено` —
  тот же класс, что закрывали у `test_mcp.py` (этап 11): набор, скрывающий свои
  числа, выглядит как набор без проверок.

### Fixed — ответ не идёт по ревизии, удалённой ротацией

- **`rev.json` называл ротированную ревизию, и фасад ей верил.** Замер
  31.10.2026: указатель `.ragraf/index/rev.json` содержал `rev-1083`, у которой в
  `control.rev_history` стоит `state=rotated`, а данные удалены ротацией; активной
  была `rev-1087`. Следствие: `index_status` отвечал «ревизия без данных: файлов 0,
  узлов 0, чанков 0», чекер осматривал **ноль** рёбер и объявлял находкой пустоту
  (`edge kinds and heuristic share are disclosed`, `edition layer refuses gated
  operations`), а сторож свежести сравнивал сумму корпуса с суммой из устаревшего
  паспорта и запускал переиндексацию на каждом обращении.
- **Правка:** паспорт сверяется с ЗАПЕЧАТАННОЙ ревизией хранилища
  (`store.active_revision`, единый выбор с этапа 11). Расхождение не скрывается:
  ответ называет `pointer_rev_id` и `pointer_note`. Правило вынесено в
  `facade.rev_pointer_guard(data, active)` — проверяется без сборки фасада.
- **Замер после правки:** `index_status` отдаёт ревизию с данными
  (934 файла / 5 907 узлов / 80 364 ребра), `edge kinds` осматривает 80 364 ребра
  вместо нуля; `ragraf check` два раза подряд отвечает «переиндексация не
  требуется» — до правки переиндексация шла на каждом обращении.
- **Свойства:** `tests/test_active_revision.py` +5 (указатель на ротированную
  ревизию не побеждает запечатанную; расхождение названо; причина названа;
  совпадающий паспорт не переписывается; без запечатанной — как есть).
- **Граница:** причина, по которой указатель отстал (запись `rev.json` при
  ротации/позднем запечатывании), не установлена — исправлено следствие (вера
  указателю), а источник записан открытой находкой.

### Changed — снимки строк БД не собираются в быстрой переиндексации

- **Снимок строк — это КОНТЕНТ, а структура стоит на порядок дешевле.** Замер
  31.10.2026 на корпусе RAGRAF: стадия `databases` **10,24–11,90 с** со снимками
  против **2,41 с** без них; изолированно `db_collect.collect` — 8,43–8,65 с
  против 0,70–0,78 с (порядок вызовов менялся, чтобы холодный старт MySQL не
  выдавался за стоимость снимков). При этом `db_schema`, `db_table`, `db_cross`
  работают по структуре и собираются в обоих случаях.
- **Новая настройка `db_samples_in_fast`** (переключатель, умолчание — `False`).
  Полный пересбор собирает снимки всегда; быстрый — только если включено. Правило
  вынесено в `indexer.want_db_samples(mode, values)` и проверяется без СУБД.
- **Ответ перестал выдавать отсутствие снимка за снимок.** `db_sample` отвечал
  `found=True` и советовал читать текст по адресу `db://<база>/<таблица>#sample`,
  хотя в активной ревизии (rev-1074) таких чанков не было вовсе — последняя
  ревизия со снимками `rev-0996`. Теперь при отсутствии чанков ответ говорит
  `found=False` и называет причину: «снимок не собран в этой ревизии (быстрая
  переиндексация, db_samples_in_fast=false), структура — в db_table/db_schema»
  либо «снимка для этой таблицы нет».
- **Свойства:** `tests/test_db_marks.py` +7 (полный прогон собирает всегда;
  быстрый по умолчанию нет; включение работает; умолчание и тип настройки
  объявлены). Подсадка «умолчание перевёрнуто» даёт ровно 1 провал, возврат
  файла побайтово — 55/0.
- **Чего замер НЕ показал.** Сравнение полного прогона «со снимками / без»
  по двум прогонам на плечо разницы не выявило (медианы 50,0 с и 51,1 с): разброс
  прогона (лексика 17,7–19,1 с, ротация 4,6–7,6 с) больше эффекта при таком числе
  повторов. Решение принято по стадийному замеру, который стабилен и приведён выше.

### Fixed — стадия слоя баз перестала объявлять себя бесплатной

- **`stage_timing` писал литерал `0.0` для стадии `databases`.** Учёт стоял в
  другом месте кода, чем сама работа: сбор шёл до записи стадии, а в отчёт
  уходил ноль. Следствие измерено профилем быстрой переиндексации 31.10.2026:
  стадия **9,827 с** факта против **0,000 с** в ответе — расхождение больше, чем
  всё остальное необъяснённое время (224 запуска клиента СУБД: структура
  8,4 с + примеры строк 7,7 с под профилем). Ответ «сколько стоит индексация»
  был неполным ровно там, где работа самая дорогая после лексики.
- **Правка:** время стадии берётся вокруг `_collect_databases`, а не литералом.
  Замер после правки (тот же корпус): `databases 9,827 с`, сумма стадий
  **43,3 с** при фактических **49,9 с** внутрипрогонных; остаток ≈6,6 с —
  ротация (`_purge_rev_data` 4,3 с под профилем), повторные сканы корпуса
  (3 вызова `corpus.scan`, 3,1 с) и запечатывание ревизии.

### Fixed — корпус больше не «устаревает» от собственных проверок

- **Настоящая причина бесконечной переиндексации: конфигурация пробы в живом
  `config/`.** `ensure(create=True)` кладёт конфигурацию нового корпуса в
  `config/` установленного RAGRAF, а `config/**` входит в корпус самого RAGRAF,
  и имя файла содержит pid (`_ragraf_ensure_probe_<pid>.yaml`). Замер
  31.10.2026: **две проверки подряд обе запускали переиндексацию** (49,6 с и
  42,8 с) — корпус считался изменённым сразу после успешной индексации, и
  каждая операция платила 43–63 с. За сутки в истории оказалось 92 ревизии.
- **Правка продукта, а не теста.** Путь вынесен в `paths` рядом с каталогом
  состояния (этап 7): новая переменная `RAGRAF_CONFIG_DIR` и `paths.config_dir()`;
  `init_corpus.create_config` больше не собирает путь из `parents[2]` сам.
  Без переменной поведение прежнее — `config/` рядом с установкой.
- **Правка проверки.** `tests/test_ensure.py` отводит каталог конфигурации в своё
  состояние и проверяет два свойства: живой `config/` не получил файл пробы;
  конфигурация создана именно в отведённом каталоге (отрицательный контроль —
  иначе первое свойство проходило бы и без отвода).
- **Замер после правки.** Прогон `test_ensure.py` дважды подряд: 22 проверки,
  0 провалов в каждом, и `ragraf check` после них отвечает «переиндексация не
  требуется». Скан корпуса до и после прогона совпал побайтово: 934 файла,
  ни одного добавленного, исчезшего или изменённого пути.
- Свойства закреплены: `tests/test_state_isolation.py` (+3: переменная
  принимается, её источник назван, `init_corpus` берёт путь из `paths`) и
  `tests/test_exclude_configs.py` (+1: конфигураций пробы в скане корпуса нет).
- Побочное наблюдение: один прогон `test_ensure.py` во время этой работы упал с
  `FileNotFoundError` на `alpha.py` (каталог пробы исчез под работающим
  прогоном — остаток прежнего прогона снимался в тот же момент); повторные
  прогоны (пять подряд) прошли 22/0. Причина не воспроизведена, поведение
  записано как наблюдение, а не списано.

### Fixed — пересчёт хэшей покрывает всю таблицу источников

- **`tools/registry_line.py --write` пересчитывал шесть README, а сторож
  `tools/check_community_wrapper.py` требует хэш для КАЖДОГО файла обвязки.**
  Следствие измерено 31.10.2026: правка `community/CHANGELOG.md` оставила в
  таблице источников хэш `0787468225d6…` при фактическом `48423ee65c07…`, и
  сборка поставки была забракована собственной проверкой — то есть привести
  дерево в согласие штатным инструментом было нечем. Теперь `--write`
  пересчитывает все объявленные строки, у которых файл существует (строка-образец
  «файл в дереве» пропускается: хэшировать нечего). Столбец «sha256 в публичном
  main» по-прежнему не трогается — это утверждение о внешнем репозитории.
- Замер после правки: `--verify --strict` — 8 документов, 0 ошибок,
  0 предупреждений; `check_community_wrapper.py` — 230 объектов, 0 нарушений.

## [0.5.5] — 2026-10-30

### Added — доказательность графа вызовов (этап 8)

- **`src/ragraf/evidence.py` — чем именно подтверждена связь.** У ребра было
  `provenance` (stated/derived) и `confidence`, но не было признака СПОСОБА
  получения. Один и тот же `stated` означал «CPG связал вызов с методом по
  полному имени», «цель найдена по имени и файлу владельца» и «вызов встроенной
  функции языка». Замер 30.10.2026 на rev-0896: из **11 621** ребра `calls`
  подтверждение CPG имели **3 941** (треть) — остальные **7 680** попадали в
  ответ `callers` как связи, хотя CPG их не подтверждала.
- **Колонка `edge.evidence_kind`** (`cpg_call` | `signature_match` |
  `name_inference` | `structural` | `unknown`), догоняющая миграция и
  `SCHEMA_VERSION = 2`. Изменение аддитивное: у рёбер, построенных раньше,
  значение пустое, и вид **восстанавливается по полям самого ребра** — ответ
  перестаёт выдавать вывод за факт без переиндексации.
- **Один вход записи рёбер `store.insert_edges`:** рёбра пишут три места (разбор
  деревом, разрешение имён, слияние CPG), и правило классификации теперь одно на
  всех. Строка из 11 полей дополняется видом, из 12 — пишется как есть; схема без
  колонки (своя DDL в проверках) по-прежнему принимает запись.
- **Ответы называют вид доказательства у каждого ребра:** `callers`, `callees`,
  `impact`, `slice` отдают `evidence_kind`, `evidence_label`, `evidence_how`
  (способ привязки: `fullname`, `name_file`, `own_class`, `name_only`) и сводку
  `evidence` (сколько подтверждено, сколько выведено, какая доля). Доля выводов
  названа в `limits`, а не только в документации.
- **Операция `edge_evidence`**, команда **`ragraf edges --fqn … --evidence`** и
  инструмент MCP **`ragraf_edge_evidence`**: рёбра символа в обе стороны с
  доказательством, способом привязки и координатой `path:line`, **сверенной с
  файлом ревизии** (`evidence_ok`).
- **Доказательство без координаты доказательством не считается.** Ребро с
  признаком CPG, но без `path:line`, получает `unknown` и в подтверждённые не
  попадает: связь, которую нельзя открыть и посмотреть, проверяемой не является.
- **`index_status` показывает виды доказательства** (`edge_kinds.evidence`):
  распределение по видам, число подтверждённых рёбер вызова и доля выводов.
- **`tools/measure_edge_evidence.py`** — повторяемый замер: рёбра по видам,
  наличие координат, целостность целей, распределение доказательств и число
  записанных/восстановленных значений. Числа отчёта берутся этой командой.
- **`tools/measure_impact_precision.py` расширен до `callers`** и отдаёт два
  среза: что видит агент в ответе (выше порога достоверности) и что лежит в
  графе. Разница существенна: по ответу выведенных 0 %, по графу — большинство.
- **`tests/test_edge_evidence.py`** — 38 проверок в группе `core` (56 наборов
  вместо 55): правила классификатора; миграция на базе без колонки; запись 11 и
  12 полей; ответы называют вид; подсадка «ребро без доказательства выдано за
  подтверждённое» ловится и в ответе, и в сводке.
- **`docs/03_implementation/EDGE-EVIDENCE.md`** — что считается доказательством,
  замеры до/после, что осталось выводом и почему.

### Fixed — вывод больше не выглядит фактом

- `callers` печатал `stated=5 derived=0` и знак «=» у каждой связи; теперь знак
  «=» ставится только у `cpg_call`, а вид назван у каждого ребра.
- `impact` показывал `derived: 55 034`, не говоря, что именно выведено; теперь
  рядом стоит разбивка по видам доказательства и доля выводов.
- Слияние CPG и разрешение имён больше не пишут рёбра «в никуда» без признака
  способа: `resolved_by` заполняется (`fqn-name`, `name_file`, `own_class`, …),
  и вид ребра выводится из него, а не угадывается по достоверности.

## [0.5.4] — 2026-10-30

### Added — политика хранения `.ragraf` (этап 9)

- **`src/ragraf/storage.py` — политика как модуль, а не как магия.** План и
  выполнение очистки, объёмы трёх хранилищ и каталога `cpg`, разбор артефактов
  CPG по ревизиям, `VACUUM` по порогу свободных страниц, защита активной ревизии.
  Замер, ради которого модуль появился: `.ragraf` занимал **26 829 МБ** при
  **8 808 МБ** данных индекса.
- **`ragraf compact`** — `--plan` (поведение по умолчанию, ничего не меняет),
  `--apply --yes`, `--vacuum/--no-vacuum`, `--retain N`. `--apply` без `--yes`
  отказывает и называет порядок: план → бэкап → применение.
- **Операция фасада `op_compact` и инструмент MCP `ragraf_compact`** — те же
  числа для агентов; по умолчанию план, выполнение только по явному `apply`.
- **Пять настроек с границами и объяснением умолчания замером:**
  `storage_keep_cpg_revs` (1), `storage_tmp_max_mb` (512),
  `storage_tmp_age_hours` (24), `storage_vacuum_free_percent` (20),
  `storage_auto_compact` (`False` — см. ниже).
- **`index_status` называет объём, которого раньше не называл:** три хранилища
  (`graph`, `lexvec`, `control`), свободные страницы, каталог `cpg` (файлы CPG,
  распакованные каталоги Joern, выгрузки, временные каталоги), число ревизий и
  остаток хвоста ротации. До этого ответ говорил «8,6 ГБ» там, где на диске
  лежало 26,8 ГБ.
- **`tests/test_storage_policy.py`** — 30 проверок в группе `core` (55 наборов
  вместо 54): план ничего не пишет; удаляется только хвост; активная ревизия
  цела по числам и по строкам таблиц; повторный прогон идемпотентен; удалённая
  ревизия не находится поиском; подсадки «удалили лишнее» и «хвост попал в
  список хранения» ловятся.

### Fixed — ротация не удаляла то, что обязана была

- **Документный слой и слой живых баз жили вне политики.** Список таблиц в
  `Revisions._purge_rev_data` был рукописным и не пополнялся: в лексике
  накопилось **7 729 196 строк** `document_chunk`/`document_node`/`document` от
  265 ревизий, которых в истории нет, в графе — **3 594 860 строк** слоя живых
  баз. Ротация «работала» и не освобождала ничего: удалять было нечего из её
  списка. Теперь список таблиц ВЫЧИСЛЯЕТСЯ по схеме — по наличию колонки
  `rev_id`, поэтому новая таблица попадает под политику в день появления.
- **Артефакты CPG переживали ротацию.** 473 файла `.cpg.bin` (5,65 ГБ) и 452
  распакованных каталога Joern (11,5 ГБ) принадлежали ревизиям, данных которых
  в хранилищах уже нет. Артефакт восстанавливается переиндексацией, поэтому
  хранить его для ротированной ревизии нечего; удаляются файл, каталог и
  выгрузка `neo4jcsv` — вместе с ревизией.
- **`VACUUM` после удаления строк.** Удаление место не возвращает: файл
  уменьшает только `VACUUM`. Замер боевого прогона: граф 965,2 → **174,9 МБ**,
  лексика 7 843,3 → **872,5 МБ**, всего освобождено **7 761,0 МБ** за 140,7 с,
  активная ревизия цела поштучно (946 файлов / 5 780 узлов / 77 710 рёбер).

### Changed — автоочистка выключена по умолчанию

- **`storage_auto_compact` = `False`, и это вывод из случая 30.10.2026.**
  Автоочистка была задумана включённой и вызывалась индексатором после ротации.
  Правка исходников сделала корпус неактуальным, ближайший вызов фасада запустил
  автоматическую переиндексацию → ротацию → автоочистку: 473 файла CPG (5,65 ГБ)
  и 452 каталога Joern (11,5 ГБ) исчезли без `--plan`, без бэкапа и без решения
  владельца. Строки хранилищ при этом не удалялись, активная ревизия цела,
  `check_corpus_revision.py` совпадал, все удалённые артефакты относились к
  ревизиям вне истории. Правило, записанное в код: политика хранения — это ПЛАН и
  явная команда, автоматизм — осознанный выбор владельца.

## [0.5.3] — 2026-10-30

### Fixed — прогон проверок больше не меняет живое состояние

- **Путь состояния выбирается, а не зашит.** `catalog/` собирался независимо в семи
  модулях, и все семь указывали на каталог установки: прогон проверок писал в живой
  `catalog/settings.json` и в живой реестр разработок, то есть менял состояние, на
  котором сам же проверяет. Теперь путь даёт один модуль `src/ragraf/paths.py`:
  `RAGRAF_CATALOG_DIR` отводит весь каталог состояния, `RAGRAF_SETTINGS_PATH` — только
  файл настроек; без переменных поведение прежнее. Замер: `tests/test_state_isolation.py`
  22 проверки, 0 провалов.
- **Плавающий провал `test_ensure` (3 из 17) воспроизведён и закрыт.** Причина — не
  гонка и не Joern: проверка переиспользовала общий каталог `~/_ragraf_ensure_probe`,
  и остаток прошлого прогона давал ответ `actual` вместо `created`, после чего ветка
  `created` не исполнялась и 12 проверок не запускались. Воспроизведено красной пробой
  30.10.2026 (`3 из 17`), после правки та же проба даёт `20 из 20`: каталог пробы
  уникален для прогона (`_ragraf_ensure_probe_<pid>`), остатки снимаются и называются
  в выводе, состояние прогона лежит в своём каталоге.
- **Каждому набору — свой каталог состояния.** Первый прогон ядра показал
  одиннадцать наборов, писавших в живой `catalog/`: они запускают CLI, MCP-сервер и
  админ-панель, а те наследуют окружение процесса. Раннер теперь копирует реестр в
  отдельный каталог набора и передаёт его переменной `RAGRAF_CATALOG_DIR`; каталог
  убирается вместе с набором. Отдельная находка: `tests/test_mcp_compat.py` передавал
  дочернему MCP-серверу УРЕЗАННОЕ окружение (список `SDK_INHERITED_ENV`) без переменной
  состояния — сервер писал в живой реестр в обход изоляции.
- **Раннер измеряет живое состояние.** `tools/check_all.py` снимает контрольные суммы
  живого `catalog/*` до и после КАЖДОГО набора и называет наборы, изменившие состояние;
  при находке прогон завершается ненулевым кодом. Проверка отвечает на вопрос «кто
  именно испортил состояние», а не только «состояние изменилось».
- **Набор документного слоя больше не правит живой `catalog/`.** Прежняя редакция
  записывала живые настройки и реестр и возвращала в них байты через `atexit`;
  возврат — лечение последствия, при падении процесса след оставался. Теперь состояние
  прогона в своём каталоге, а живой файл только сверяется (неизменность — проверка).

## [0.5.2] — 2026-10-30

### Fixed — пусковой файл активации ничего не делал при двойном клике

- **`Activate-RAGRAF.bat` без аргументов не выполнял ни одной команды** и при этом
  печатал `[OK] activation finished, edition is active`. Причина — вложенное условие
  `if not "%~1"=="" if exist "%~1" ( … ) else ( … )`: `else` привязывается к
  ВНУТРЕННЕМУ `if`, поэтому при отсутствии аргументов не срабатывала ни одна ветвь, а
  код возврата оставался нулевым. Замер 30.10.2026 на копии поставки: `bat` печатал
  «[OK]», а `ragraf edition` отвечал `community`, 6 возможностей — то есть ровно
  молчаливый отказ, который комплект и должен был исключить.
- **Исправление:** имя перетащенного файла собирается в переменную `DROP`, ветвление
  идёт по `if defined DROP`. Проверено в четырёх режимах на копии поставки: без
  аргументов (активация), `--status`, лицензия аргументом (перетаскивание),
  `--request`. Метки и `goto` не используются намеренно: договор проекта держит все
  файлы поставки в LF, а в LF-батниках ломаются именно метки и `goto`.
- **Код возврата теперь приходит от скрипта активации**, а не от последней команды,
  которая ничего не сделала: `0` — издание действует, иначе bat печатает `[FAIL]`.

## [0.5.1] — 2026-10-30

### Added — активация поставки: комплект и доверенный ключ

- **Комплект активации едет в поставке:** `enterprise/activation/` — `activate_ragraf.py`,
  `Activate-RAGRAF.bat`, `Activate-RAGRAF.ps1`, `ACTIVATION.md`. Активация — не «вписать
  ключ»: продукт читает ПОДПИСАННЫЙ файл лицензии, проверяет подпись Ed25519 и сверяет
  автора подписи с доверенным открытым ключом. Поэтому комплект раскладывает три вещи
  (лицензию, файл подписи и ключ `catalog/edition.pub`) и проверяет результат вызовом
  `ragraf edition`, а не обещанием. Замер 30.10.2026 на копии поставки: активация с нуля
  дала `издание: enterprise` и 15 возможностей; строгая сверка `--bind` по заявке
  установки — `accepted`.
- **Открытый ключ лицензии входит в поставку** (`catalog/edition.pub`). Раньше его не
  было ни в одной сборке, и подписанная лицензия читалась как `untrusted`: платное
  издание молча оставалось закрытым, без единой ошибки на экране. Замер: та же лицензия
  с ключом даёт `enterprise` и 15 возможностей, без ключа — `community` и 6 при коде
  возврата 0. Ключ публичный; закрытый ключ подписи (`catalog/audit-signing.key`) в
  поставку не входит ни при каком расширении манифеста.

### Changed

- Версия 0.5.1 меняет только состав поставки и способ активации. Поведение операций,
  схема хранилищ и нумерация ревизий не менялись — обновление не требует переиндексации.

## [0.5.0] — 2026-10-29

### Added — документный слой: документ как узел индекса, а не как текст рядом

- **Разбор документов стал отдельным слоем того же индекса.** Формат решает читателя,
  а не расширение: содержимое определяет семейство (`OLE`, `zip`, `RTF`, `HTML`), и
  каждая подмена названа в провенансе. Форматы: Word (`.docx`, `.docm`, `.dotx`,
  `.doc` через собственный разбор OLE), Excel (`.xlsx`, `.xlsm`, `.xls` BIFF8),
  PowerPoint, PDF, OpenDocument, EPUB, RTF, почта `.eml`/`.msg`, HTML, архивы, данные
  (CSV/TSV/JSON/JSONL/XML/YAML/TOML).
- **Адрес чанка разрешается обратно.** Раздел — `путь#заголовок/часть`, блок ячеек —
  `путь#лист:Лист1!A1:C20`, цитата письма — `путь#msg-id/часть`, вложенный файл
  архива — `архив!внутри.md`. `doc_get` принимает адрес и возвращает текст, поэтому
  ссылка проверяема, а не принимается на веру.
- **Валидатор как гейт запечатывания ревизии.** Восемь проверок идут между
  `finish_rev` и `seal_rev`; при нарушении ревизия не запечатывается, а прежний
  индекс остаётся рабочим. Проверки найдены замером, а не придуманы: имена листов с
  пробелом, NUL в тексте (FTS считает строку кончившейся), части над бюджетом.
- **Бюджет чанка обязателен при любом статусе разбора**: 1200 токенов, 950 для
  листов и длинных процедурных документов; последняя гарантия — обрезка по символам.
- **Новые операции:** `doc_search`, `doc_get`, `doc_status`, `doc_validate` (издание
  Community) и `doc_ocr` (Pro).
- **Запасной разбор PDF.** Зашифрованные AES файлы (2 из 626 в массовом замере)
  основной извлекатель не открывает, запасной (PyMuPDF) открывает и читает 15 057 и
  27 696 символов. Обычные PDF оба читают одинаково (3,5 % мусорных букв на 40
  файлах), поэтому замена не делалась — только запасной путь, и он назван полем
  `converter` (`pypdf`, `pypdf+ocr`, `pymupdf`).
- **Распознавание сканов — возможность Pro, выключена по умолчанию.** Русский
  языковой пакет ставится в каталог пользователя, каталог задаётся настройкой
  `documents_ocr_tessdata`; точность измерена по настоящему текстовому слою: 74,3 %
  верных слов в среднем на пяти файлах, разброс 21–95 %. Поэтому по умолчанию
  `documents_ocr_enabled` = false, а состояние `missing_language` называет пакет.

### Fixed — девять дефектов, которые нашлись только на реальных файлах

- Имя листа с пробелом («О выгрузке») не разбиралось грамматикой адреса: валидатор
  завернул всю ревизию (123 нарушения). Форма `sheet` расширена до любых символов,
  кроме `:` и `!`.
- NUL в тексте делал чанк невидимым для FTS: 932 914 символов выглядели как 7304
  (22 чанка). Текст очищается при создании узла.
- Узлы в состоянии `degraded` не резались вовсе (чанк 190 303 «токена»): бюджет теперь
  применяется при любом статусе, статус переносится на части.
- Повторяемый заголовок приклеивался после упаковки (1204 при бюджете 1200): добавлен
  резерв `reserve_tokens`.
- Заголовок сам больше бюджета у широкого листа (часть 55 919): усечение до четверти
  бюджета и флаг `header_truncated`.
- HTML под расширением `.doc` в cp1251 падал с `UnicodeDecodeError` (10 файлов):
  цепочка `utf-8 → cp1251 → windows-1252` с названием выбора.
- Заголовки DOCX искались только по имени стиля: добавлен `w:outlineLvl` (3 документа
  дали 42 раздела).
- Семь «документов» оказались указателями Git LFS: состояние `lfs` с причиной
  «содержимого на диске нет» вместо пустого текста.
- Настройки слоя нельзя было сохранить через хранилище («принимает только целое
  число»): добавлены строковые ключи и проверка списка агентов.

### Fixed — что нашлось при закрытии этапа

- Помощник тестов писал настройки на верхнем уровне файла, тогда как хранилище пишет
  внутрь секции `settings`: файл получал две формы, и тест незаметно менял настройки
  инструмента для последующих прогонов. Помощник пишет через хранилище; свойство
  «файл настроек имеет одну форму» добавлено в набор.
- Проверка объявленных чисел в чекере считала операции и инструменты и ни с чем их не
  сравнивала: массив документов был объявлен и не использован. Сверка восстановлена —
  проверяются все совпадения образца, включая alt-текст и пять переводов; отсутствие
  образца в документе стало находкой. Первый прогон дал 31 расхождение в 10 файлах
  (54 и 59 операций, 61 и 66 инструментов), все исправлены.

### Changed — числа, снятые замером

- Массовый замер: 626 документов, 19 897 675 символов; чанков сверх бюджета 3188 → 0,
  NUL 22 → 0, частичные векторы 59,7 % → 0,9 %, попадание в раздел 8 из 10.
- Чужой корпус (`z.batteryservice.ru`, 524 документа): `ok` 95,2 %, `degraded` 4,2 %,
  `failed` 0,6 % — расхождение с массовым замером объясняется составом выборки.

## [0.4.1] — 2026-10-28

### Added — строка реестра и размеры индекса пишутся генератором
- `tools/registry_line.py` — одна сверка строки «по реестру на <дата>: N корпусов,
  M проиндексированы» с ТРЕМЯ исходами: «совпал» (молчание), «отстал»
  (предупреждение с датой), «врёт» (ошибка). Режим `--write` переписывает ровно
  три куска — дату, число корпусов, число проиндексированных — во всех шести
  документах (`README.md` и пять переводов), сохраняя формулировку каждого языка;
  повторный прогон не меняет ни байта. Тем же прогоном обновляются столбцы
  «sha256 в дереве» и «совпадает» таблицы источников; столбец
  «sha256 в публичном main» не трогается никогда — это утверждение об
  опубликованной копии, и генератор её не видит.
- `src/ragraf/registry_facts.py` — единственное правило счёта («проиндексирован»
  = непустой `rev_id`). Его вызывают `Catalog.save` при записи журнала и
  инструмент сверки, поэтому второй редакции правила не существует.
- `catalog/registry_history.jsonl` — журнал прежних состояний реестра,
  append-only: пополняется только сменой состава корпусов, а не датой
  обновления. Лежит вне корпуса индексации (`**/catalog/**` исключён в конфиге
  корпуса), иначе его рост сдвигал бы контрольную сумму и зацикливал сторожа.

### Changed — дата и размеры перестали быть подвижным литералом
- Сменён класс утверждения: дата реестра и размеры индекса пишутся генератором;
  отставание — предупреждение, на публикации — отказ (ворота поставки вызывают
  `tools/registry_line.py --strict`). Прежде строка сверялась точным равенством
  с датой обновления `catalog/catalog.json`, а эта дата двигается при индексации
  ЛЮБОГО корпуса: честный документ с вчерашней датой валил прогон наравне
  с выдуманными числами. Замер до правки: `checks: 40, errors: 2, warnings: 0`,
  и обе ошибки — про одну и ту же дату.
- Размеры индекса в тех же шести документах берутся из записи активной ревизии
  (`rev_history`), а не из документа и не из памяти: правка любой строки README
  сдвигает корпус, и переписывать числа руками — тот же источник расхождения.
- Чекер (шестнадцатая запись реестра, `Test-DocumentedNumbers`) и сторож цикла
  качества (`tests/test_quality_loop.py`, раздел 12.7) больше не повторяют сверку
  каждый по-своему: оба вызывают инструмент, а чекер раскладывает его ответ на
  находки и предупреждения и ничего не решает заново.
- Номер ревизии (`rev-NNNN`) заменён в README и пяти переводах словами «по записи
  активной ревизии». Документы входят в корпус: литерал порождает следующую
  ревизию и сдвигается сам. Замер на момент начала работы: README называл
  `rev-0424`, активной была `rev-0426`.
- Схема хранилища не менялась (`SCHEMA_VERSION` прежний), число операций фасада
  и инструментов MCP не менялось: обновление — замена файлов, миграции нет.

### Fixed — тест трёх исходов не работал вовсе
- `tests/test_documented_numbers.py` останавливался на «подменять нечего»:
  образец размеров индекса был записан по-русски, а `README.md` с 27.10.2026
  написан по-английски. Свойства не проверялись ни разу — при зелёном гейте по
  остальным проверкам. Образец приведён к форме README, песочница дополнена
  объявлением состояния переводов и манифестом поставки, добавлены свойства
  строки реестра: отставание — предупреждение, вымысел — ошибка, шесть
  документов согласованы между собой, генератор идемпотентен и пишет только
  в свои шесть файлов. Прогон: 61 проверка, 0 провалов.

## [0.4.0] — 2026-10-26

### Added — брокер секретов: выдача по запросу и плановая смена значения
- `secret-broker` стал **написанной** возможностью уровня Pro: `src/ragraf/broker.py`
  плюс две операции (`broker_issue` — аренда значения со сроком, распорядителем и
  причиной; `broker_rotate` — плановая смена значения). Свойств проверки — 44
  (`tests/test_broker.py`).
- Схема хранилища секретов **не менялась**: аренда и ротация работают поверх
  записей, которые уже ведутся, `SCHEMA_VERSION` прежний. Обновление — замена
  файлов, миграции нет.
- В Community-сборке брокера нет: `broker.py` исключён манифестом, импорт
  `ragraf.broker` невозможен, а `broker_issue` и `broker_rotate` отвечают отказом
  с названной причиной. Отказ приходит двумя путями, и путать их нельзя:
  `EditionRefusal` — когда действует лицензия `community` (право проверяется
  раньше наличия файла); `FeatureUnavailable` с названием отсутствующего модуля —
  когда уровень лицензии открыт, а кода в сборке нет. Граница держится
  отсутствием файла, а не проверкой права.

### Changed — уровень Pro перечисляет три написанные возможности
- `quality-loop`, `shared-index`, `secret-broker` — все три написаны и проверены.
  Объявленных и не написанных возможностей в сборке не осталось ни одной.
- `enterprise/README.md` приведён к факту: брокер больше не «объявлен, не написан»,
  и уровень Pro назван тремя возможностями, а не двумя.

### Removed — `connectors` и `fleet` сняты из предмета уровней
- Решение 26.10.2026: обе позиции перенесены в раздел `roadmap` файла
  `src/ragraf/edition_baseline.json` — с причиной и датой. Они не продаются,
  не обещаются и в ответе уровня не появляются.
- Условия возврата названы прямо: коннектору нужен контракт запуска (адрес, права,
  повторы) и живая внешняя система, на которой поведение можно доказать; управлению
  парком — канал доставки настроек и парк зарегистрированных установок.
- Снятое не удалено: перечень операций, которые понадобятся при возврате
  (`connector_list`, `connector_run`, `fleet_status`, `fleet_apply`), остался в
  `roadmap`, а формулировки — в `community/ROADMAP.md` (R-VIS-6, R-VIS-7).

## [0.3.1] — 2026-10-26

### Changed — одна закрытая поставка вместо двух
- Решение владельца: переход с Pro на Enterprise не требует установки. Поставка
  одна — Enterprise; Pro остаётся **уровнем лицензии** внутри неё. Активация
  лицензии открывает написанные возможности, ничего не устанавливая.
- Манифест один: `tools/release/manifest-enterprise.toml` наследует Community
  (`inherit_chain = 1`), объявляет закрытые модули и папку `enterprise/`.
  `tools/release/manifest-pro.toml` и папка `pro/` сняты по §8.23 и лежат в
  `archive/20261026-195355-i15-single-delivery` с sha256 каждого файла.
- Инвентарь прав один (`enterprise/inventory.toml`): девять возможностей, у
  каждой поле `edition` — уровень лицензии, а не отдельный пакет.
- `enterprise/PRO-TIER.md` — документ уровня Pro (бывший `pro/PRO-DELIVERY.md`).

### Fixed — числа и адреса, разошедшиеся с фактом
- README называл размеры индекса прошлой ревизии и числа реестра от 25.10.
  Теперь числа индекса сверяются с активной записью ревизии, а реестр — с
  `catalog/catalog.json` (число корпусов, проиндексированных и дата обновления).
- `EDITIONS-PRO.md` держал `shared-index` в статусе `declared` («ничего в сборке»)
  при `shipped` в базовой линии и называл 10 и 6 возможностей при фактических 11
  и 7; раздел проверок называл 73 и 83 свойства при 95 и 154.
- `AGENTS.md` занимал 64 711 Б при бюджете 65 536 (запас 825 вместо ≥ 2 000):
  три места, дублировавшие другие файлы, сжаты; бюджет не поднимался.
- Проверка адресов документов: ссылка `AGENTS.md → pyproject.toml:64` объявлена
  парой «утверждение → объект» вместо непроверенной.

## [0.3.0] — 2026-10-25

### Changed — граница изданий стала границей кода
- Закрытые модули платных изданий исключены из сборки Community манифестом:
  `sso.py`, `siem.py`, `attest.py`, `license_offline.py`, `shared_index.py`
  и их проверки. Граница держится отсутствием файла, а не проверкой права.
- Контур качества вынесен в `src/ragraf/quality_loop.py` (Pro и Enterprise).
  Измерение индекса осталось в `quality.py`: его читает базовая операция
  `index_status` (`facade.py:2175-2198`), поэтому оно не может быть платным.
- Константы предела журнала читаются платным модулем через модуль, а не
  копируются при импорте: иначе смена предела не влияла бы на умолчание
  прореживания (измеренный регресс первой попытки разделения).

### Added
- `EULA.md` — условия использования платных изданий (Pro, Enterprise).
- Проверки слоя изданий изолированы от лицензии, выпущенной на машине
  разработчика: раньше действующая Enterprise-лицензия отменяла проверки отказа.

### Changed — история публикации
- История репозитория схлопнута, прежние теги и релизы сняты с публикации.
  Права, выданные ранее, не отозваны; копия истории сохранена в архиве
  правообладателя. Ссылки на снятые теги из этого файла убраны.

## Предрелизные заметки — этапы X1–X6 (2026-11-09)

### Added — пиннинг подписи операций (этап X6, 2026-11-09)
- **Возможность `contract-pin`** (enterprise): канонический хеш описания
  операции (имя, параметры с умолчаниями, ключи ответа) берётся из
  `surface` — второго описания поверхности нет. Пин ставится человеком
  (`contract_pin_approve`), автоматического подтверждения нет.
- **Наблюдение на каждом вызове:** колонка `observed_hash` в журнале
  вызовов (догоняющая миграция; у старых записей NULL — «не наблюдалось»).
- **События в `control.sqlite`:** `pin_mismatch` (описание разошлось с
  пином; оба хеша и возраст пина) и `pin_break` (вызов имени, которого уже
  нет в описании, — только после расхождения и со ссылкой на него).
- **Операции** `contract_pin_status` и `contract_pin_approve`, инструменты
  `ragraf_contract_pin_status`, `ragraf_contract_pin_approve`; проверка
  `tests/test_contract_pin.py` (30 свойств); документ —
  `docs/03_implementation/CONTRACT-PIN.md`.

### Added — цена и границы до старта (этап X5, 2026-11-09)
- **Возможность `preflight`** (pro) и операция `preflight`: осмотр
  каталога ДО индексации, который ничего не создаёт (проверяется снимком
  каталога до и после). Ответ: распределение по расширениям и число
  файлов, доля сгенерированного кода, найденные миграции, ожидаемое время
  разбора (замер на выборке тем же парсером с погрешностью по расхождению
  половин), слепые зоны динамики по языкам с адресами `файл:строка`,
  готовность векторов и Joern, эффект исключений.
- **Единый текст отказа.** Один помощник `util.next_action(operation,
  arg)` даёт четыре обязательные части: что не так, почему, ОДНА команда,
  возможно ли это вообще. Подключён в отказах «индекса нет», «возможность
  не в сборке», «издание закрыто», «лицензия недействительна», «режим ниже
  full» и в исключении `IndexNotBuilt`. Виды отказа — закрытый список;
  отказ не превращается в трассировку при неполном совете.
- Инструмент MCP `ragraf_preflight`; проверки — `tests/test_preflight.py`
  (34 свойства); документ — `docs/03_implementation/PREFLIGHT.md`.

### Added — кейсы поведения и парный прогон (этап X4, 2026-11-09)
- **Формат кейса** `quality-cases.yaml` (закрытая схема): `id`, `kind`
  (`index` | `trace` | `bench`), `expected`, `required_steps`, `forbidden`,
  `rev`, `note`. Лишний ключ и дубль идентификатора — отказ с причиной.
- **Трасса кейса** читается по фактам: шаги — из журнала вызовов
  (`usage_call`), обход — из решений гейта (`GateState.decisions`, вердикты
  `deny`/`ask`). Верный ответ, полученный обходным путём, кейс не проходит.
- **`quality_pair`** (новая операция, инструмент `ragraf_quality_pair`):
  сравнение двух прогонов по кейсам, `better`/`worse`/`not_sure`;
  блокирующее правило — упавший ранее проходивший кейс не даёт вердикта
  «не хуже». `quality_diff` не менялся: он по-прежнему не выносит вердикт
  между ревизиями.
- **Бенчмарк без модели:** задачи `bench/tasks.yaml` становятся машинной
  проверкой путей при `machine: true`; задача без пути получает `unknown`
  с причиной `not_machine_checkable`, а не «ok».
- **Отпечаток индекса от кейсов не зависит** (C7): `digest` считается без
  блока `cases`, поэтому правка файла кейсов не искажает сравнение прогонов.
- Проверки: `tests/test_quality_cases.py` (49 свойств); документ —
  `docs/03_implementation/QUALITY-CASES.md`.

### Added — якоря замысла в коде (этап X3, 2026-11-09)
- **Якоря как проверяемый вход.** `src/ragraf/anchors.py` разбирает
  `START_MODULE_CONTRACT` (`PURPOSE`, `SCOPE`, `DEPENDS`, `LINKS`, `ROLE`,
  `MAP_MODE`), `START_CONTRACT: имя` (`INPUTS`, `OUTPUTS`, `SIDE_EFFECTS`),
  `MODULE_MAP` и парность `START_BLOCK_*`. Списки ключей закрыты, у каждой
  находки адрес `путь:строка`.
- **Операция `contract_drift` получила `source`** (`manifest` по умолчанию,
  `anchors`, `both`). При `source=manifest` поведение не меняется ни на бит;
  в ответ добавлены разделы `declared` и `anchors`.
- **Пять новых видов расхождения** (`DRIFT_KINDS` 6 → 11):
  `declared_edge_missing`, `computed_edge_unexpected`, `anchor_conflict`,
  `markup_malformed`, `map_mismatch`. Список остаётся закрытым.
- **Манифест главнее якоря:** расхождение даёт находку с двумя адресами,
  действует манифест. Исходники не переписываются — sha256 до и после
  вызова совпадают.
- Проверки: `tests/test_contracts_anchors.py` (35 свойств), прежние 44
  свойства `tests/test_contracts.py` остаются зелёными. Документ:
  `docs/03_implementation/CONTRACT-ANCHORS.md`.

### Shared index for a team (stage И15, 2026-10-25)
- **New Pro capability `shared-index`** — `src/ragraf/shared_index.py`: one RAGRAF
  index now answers other machines. The owner opens the corpus for reading
  (`open`), admits clients (`token`, `grant`) and serves read-only operations over
  HTTP (`serve`); the client (`query`) gets the same envelope as a local facade call
  plus remote `freshness`. Measured live on loopback: `index_status`, `search`,
  `symbol`, `code`, `impact` and `freshness` return `index_rev`, `capability` and
  `freshness.reason`.
- **Read-only by construction.** The whitelist is eight read operations; `ensure`,
  `reindex`, `watch` and any write are refused with a reason and the list of what is
  allowed, and vault operations are refused as a separate class. Freshness is checked
  with `auto_reindex=False`, so a client request can never trigger reindexing on the
  owner's machine; `changed_since_index: null` plus a reason is used when it cannot
  be checked at all.
- **Access** uses the existing named tokens and scopes from `src/ragraf/access.py`
  (`read`); admission is a separate row in `pro_share_acl` — an empty list means
  nobody. Binding is loopback unless `--allow-network` is passed explicitly.
- **Delivery.** `shared-index` moved from `declared` to `shipped` in
  `edition_baseline.json`, with facade operations `shared_index_status`,
  `shared_index_publish`, `shared_index_query` (facade count 49 → 52). The module is
  a closed Pro file: the Community manifest excludes it and
  `manifest-pro.toml` declares it in `pro_only`, which `check_pro_delivery.py`
  verifies in both directions (present in Pro, absent in Community). Community build
  682 files, Pro 687 — both verified with nine rules, zero findings.

### Security and delivery (stage 5, 2026-10-24)
- **C-01 closed.** The admin panel now refuses a request whose `Host` is not a
  loopback name on the panel's own port, and whose `Origin` is not
  `http://<loopback>:<panel port>` — the check runs in `parse_request`, before any
  route is dispatched, so the static handler that overrides `do_GET` is covered
  too. Measured before the fix: a request with `Host: evil.example:<port>` received
  **200** on `/api/health`; now **403** with the reason in the body. Absent
  `Origin` stays allowed (curl, scripts, local tools); `Origin: null` is refused.
  Verified by behaviour, not by reading source: `tests/test_admin_origin.py`
  (38 properties) and checker rule `Test-AdminPanelOrigin` (26th check).
- **C-04 closed.** Joern's `.bat` is launched as `cmd.exe /d /s /v:off /c` with every
  argument quoted by `util.cmd_command`. Measured before the fix on a live wrapper:
  `a&b` **split the command** (`probe.bat a` plus an attempt to run `b`, exit 1),
  `a^b` arrived as `ab`, `%TEMP%\x` expanded to a real path. `%` and `"` cannot be
  passed through `cmd.exe` at all, so such a path is refused with a named reason and
  the index degrades to no code-property graph instead of running a different
  command. Verified by `tests/test_cmd_quoting.py` (18 properties).
- **Audit chain and signed export.** Vault audit rows now carry `prev_hash` and
  `row_hash`, so editing or deleting a row breaks the chain;
  `ragraf.py secrets audit --verify` reports every break and counts pre-chain rows
  separately (they are never claimed intact); `secrets audit --export <file>` writes
  JSONL with a summary line and an Ed25519 signature (`src/ragraf/signing.py`, key
  `catalog/audit-signing.key`, separate from the secrets master key). Verified by
  `tests/test_vault_audit.py` (20 properties).
- **SBOM (CycloneDX 1.5)** — `tools/release/sbom.py`, built from installed
  distributions (fact) rather than from `pyproject.toml` (intent), transitive
  closure included, signable. Measured while building it: `PyNaCl` was used by the
  vault and **not declared** in `pyproject.toml`; the set is now declared
  (`secrets` extra) and appears in the SBOM. A stale `src/ragraf.egg-info` claiming
  version `0.1.0` / `MIT` is reported as `ragraf:metadata_conflict` instead of being
  taken for the truth.
- **Offline (air-gapped) set** — `tools/release/airgap.py` +
  `scripts/install-airgap.ps1` (`install.ps1 -Offline <set>` delegates to it):
  wheels, release tree, embedding-model cache, optional Joern; `airgap.json` +
  `checksums.sha256` + signature; installs with `pip --no-index --find-links`.
  Measured: a 692-file / 296 MB set installed into an empty prefix and completed the
  cycle *create corpus → index → search* with `capability=degraded` (no Joern in the
  set), the found hit naming `alpha.py:1-3`. The manifest separates "composition is
  complete" from "full capability" — a set without Joern used to claim
  `полный набор: да`, which promised a `full` capability it did not have.
- **Commercial wrapper drafts** — `docs/03_implementation/legal/{EULA,SLA,DPA}.md`.
  They are drafts with explicit owner-decision placeholders; every capability they
  mention is checked against the code, and they state what remains outside the
  threat model instead of implying coverage.

## [0.2.1] — 2026-10-24

### Fixed (documentation site and machine paths, 2026-10-24)
- The documentation site navigation now names the pages that are actually shipped.
  The previous `nav` still described the pre-0.2.0 layout: 20 entries, 17 of them
  pointing at files the release does not contain (`docs/index.md`, `docs/DEFECTS.md`,
  `docs/architecture/**`, `docs/implementation/**`, `docs/article/**`, `docs/ru/**`).
  `mkdocs build --strict` failed with 17 navigation warnings, so GitHub Pages was
  never published. The navigation is rebuilt from the measured `docs/` tree
  (59 targets, all present), and `docs/index.md` was added as the site's home page.
  The Russian `docs/ru/**` branch no longer exists — the Russian originals *are*
  `docs/02_architecture/**`, `docs/03_implementation/**` and `docs/05_article/**`
  since 0.2.0 — so the navigation names those files directly instead of dropping
  the section silently.
- Six documentation links pointed outside the documentation tree (the contribution
  agreement at the repository root and two source modules) and two anchors used
  GitHub-style slugs;
  all eight are now absolute repository links or the anchors MkDocs actually
  generates. With them the build is clean: `mkdocs build --strict` exits 0.
- Machine paths of the author's workstation are gone from the shipped tree. The
  measured state was 86 files — 25 with a path into a home directory, 70 with a path
  into the private working tree (9 files counted in both). Documentation now uses
  paths relative to the released tree, scripts derive their root from their own
  location, and one-off historical scripts keep an explicit `<полигон>` stand-in
  instead of someone else's absolute path.
- The release checker gained a ninth rule, `paths`, and the gate a fifth corruption:
  a home-directory path written into a shipped `.md` file has to fail the checker.
  The rule repeats the wording already used by the community-wrapper check
  (`tools/check_community_wrapper.py`): a violation is a path *into* a directory,
  that is, one with a segment after the name. Stand-ins such as
  `C:\Users\<пользователь>` are allowed by a closed list with a reason each.

## [0.2.0] — 2026-10-24

### Changed (version and delivery, 2026-10-24)
- The version is declared **once**, in `src/ragraf/__init__.py` (`__version__`):
  `pyproject.toml` reads it through `dynamic = ["version"]` and
  `[tool.setuptools.dynamic]`, so the package metadata can no longer drift from the
  code. `CITATION.cff` restates it because CFF requires the field, and the 25th
  doctrine check now asserts the two agree instead of trusting them.
- The shipped tree is rebuilt from the working tree by the pipeline and carries no
  machine-local configuration: the live corpus config was in the build and is out,
  `examples/ragraf.example.yaml` — the documented example — is in.
- `tests/test_db_index.py` no longer carries a live database password. The value comes
  from `RAGRAF_DB_PASSWORD` or from the machine's own access store, which is never
  shipped. Two negative-test placeholder values are declared as placeholders in the
  release checker rather than those files being dropped from the shipment.
- The docs site navigation still names the pre-0.2.0 page paths. The shipped tree uses
  the numbered chapters (`docs/02_architecture/…`), so `mkdocs build --strict` fails
  until the navigation is rewritten; this is stated here rather than fixed silently.

### Changed (licence metadata, 2026-10-24)
- Licence moved from PolyForm Noncommercial 1.0.0 to **Business Source License 1.1**
  (Community). `pyproject.toml` carries the SPDX expression `BUSL-1.1`, and the tree
  ships `LICENSE` (official SPDX text plus the BSL parameters), `NOTICE` (third-party
  components), `CLA.md` (relicensing rights) and `SUPPORT.md`.
- `CITATION.cff`, `mkdocs.yml`, `README.ru.md`, `CONTRIBUTING.md` now point at the
  licence file instead of restating its terms. Restating them is exactly how this tree
  ended up publishing PolyForm terms while `pyproject.toml` said MIT.
- History is **not rewritten**: MIT (until 2026-10-15) → PolyForm Noncommercial 1.0.0
  (2026-10-15) → BUSL-1.1 (2026-10-24). Rights granted under earlier licences are not
  revoked.
- The delivery tree is now built from the working tree by `tools/release/build_release.py`
  against `tools/release/manifest.toml`, checked by `verify_release.py` and gated by
  `gate_release.py`. The wrapper documents in this directory are inputs of that build,
  not a hand-kept copy.

### Added (anonymised polygon measurement, 2026-10-16)
- `README.md`, `README.ru.md` and the wiki's [Benchmarks and Limits](https://github.com/paulmann/RAGRAF/wiki/11-Benchmarks-and-Limits) now publish the **measured polygon**: **28 registered corpora, 25 indexed** (10 with the Joern CPG layer, 15 degraded) and an anonymised table of the 16 whose revision record was read — **7 527 files, 94 528 symbols, 791 871 edges, 86 790 chunks**. Project names, paths, domains and hashes are withheld: the rows are labelled `C-01`…`C-28` by size, `Kind` is derived from each corpus's file-extension profile, and the private label map is kept outside the repository (in the working tree's git-ignored `.staging/`).
- A **counting discrepancy** was recorded rather than smoothed over: for the *same* revision the corpus registry and the revision record disagree — one corpus reports 8 721 symbols / 41 201 edges against the revision's 4 498 / 56 106, another 13 800 / 45 361 against 3 620 / 46 296. Registered as **E-10** in [`docs/DEFECTS.md`](docs/DEFECTS.md); the published tables quote the **revision record**, because that is what the answer envelope reports, and corpus-level counts taken from the registry are provisional until the two aggregation paths are reconciled.
- The public site (`ragraf.ru`; its source is maintained outside this repository) had its **licence statements corrected** from MIT to PolyForm Noncommercial 1.0.0 in all four locales — page footer, hero eyebrow, FAQ answer and the meta description that carries into search results — and received an absolute `og:image` (1200×630) plus `twitter:card: summary_large_image`. Verified by rendering all four locales locally: `php -l` clean, the site's own i18n gate PASS (809/809 per locale).

### Changed (repository presentation, 2026-10-16)
- `.github/workflows/ci.yml`: the doctrine step no longer comments a fixed baseline («2 known pre-existing errors»); it states that the checker prints its own verdict and that the baseline differs between the published subset and the private working tree (`R-REL-1`). The same file was placed in the working tree together with the rest of `.github/`, `LICENSE`, `.gitattributes` and `.editorconfig`, so the publication source carries them instead of losing them on the next pass.
- Working tree (not published as such): `README.md` licence section corrected from MIT to PolyForm Noncommercial 1.0.0 with the same note as the published Russian README, and a «Проект в числах и измеренный полигон» section added. The working tree's doctrine checker still reports **19 checks, 0 errors, 0 warnings**.

### Changed (statistics re-measured from the sources, 2026-10-16)
- **Every count in the documentation was re-measured, not copied from earlier prose.** Measured on the published tree: **38** facade operations, **40** MCP tools (6 of them the live-database layer), 3 MCP resources + 1 URI template and 2 prompts, **14** CLI subcommands and **39** `query` operations, **16** tree-parsed languages (13 generic profiles + dedicated PHP/CSS/HTML extractors), **11** text-attached languages — Rust had been missing from the list — 55 mapped extensions, 32 admin-panel API routes, 7 runtime dependencies; `src/` is 50 files / 37 592 lines, PowerShell 5 files / 3 423 lines, the shipped tree 136 files / 3.5 MB; the portable suites are 6 with **164 checks, 0 failures**, and the defect register holds **61 findings** (43 of them counted by severity in the audited revision).
- `README.md`, `README.ru.md`: new **By the numbers** / **Проект в числах** section naming, for every count, the file it was measured from; the text-attached language list corrected to eleven; the benchmark section now says what actually ships — the navigation run's raw artifacts are *not* in the public tree (`R-REL-1`), while `bench/results/M2_rev-0012.json` and `M2_rev-0025.json` **are** the shipped artifacts of the graph metric (mean recall 0.771 → 0.917, median 1.0, precision 0.072 → 0.020, naive baseline 0.0); the checker's behaviour on the published subset is stated plainly (14 checks: 11 pass, 3 report files that are deliberately absent).
- `src/ragraf/facade.py`, `src/ragraf/mcp_server.py`: stale docstrings corrected — the facade announced «17 операций» where the file defines **38** (roadmap `R-DOC-1`), and the server listed 5 protocol methods where **12** are handled, with the tool/resource/prompt surface now named.
- Sync of the remaining documents: `docs/architecture/SPECIFICATION.md` (22 → **38** facade operations, **39** CLI ops), `docs/architecture/ACCEPTANCE.md` and `docs/ru/02_architecture/ACCEPTANCE.md` (M4-T1: the 17-operation scope is labelled as release 1), `docs/ru/02_architecture/TZ.md` (sync note), `docs/ru/skills/ragraf-core/SKILL.md` («39 инструментов и 37 операций» → **40 и 38** with the date), `docs/skills/ragraf-core/SKILL.md` and `reference/repair.md` (checker baseline), `docs/DEFECTS.md` (the register has grown to 60 findings; the 43-finding summary describes the audited revision), `ROADMAP.md` (`R-DOC-1` progress, `R-T1` 23 → **40**), and `tools/Invoke-ProjectDoctrine.ps1` (the rule's own description).
- The wiki was re-synced to the same numbers and gained the shipped-artifact benchmark plus the dogfooding measurement (RAGRAF indexing its own working tree).

### Added (repository presentation, 2026-10-16)
- `CITATION.cff` — machine-readable citation metadata (GitHub's «Cite this repository»), with the SPDX identifier `PolyForm-Noncommercial-1.0.0` verified against the SPDX licence list on 2026-10-16.
- `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1, enforcement contact shared with `SECURITY.md`).
- `.github/PULL_REQUEST_TEMPLATE.md` — the PR template that `CONTRIBUTING.md` and the previous changelog entry already promised while the tree did not carry it.
- `.github/ISSUE_TEMPLATE/config.yml` — the issue chooser: free-form reports are off, questions go to Discussions, benchmarks to the website, vulnerabilities to a private advisory.
- `.github/workflows/pages.yml` — builds `docs/` with MkDocs Material (pinned 1.6.1 / 9.7.7) and deploys it to GitHub Pages through the `github-pages` environment; `docs/index.md` is that site's landing page. Verified locally with the same command CI runs (`mkdocs build --strict`): 20 pages, no warnings, `sitemap.xml`, `404.html` and the search index present.
- `.github/workflows/codeql.yml` — CodeQL `security-and-quality` analysis of the Python sources, published to the code-scanning tab. Mechanical counterpart to the threat model already published in `SECURITY.md`.
- `.github/dependabot.yml`, `.github/release.yml` — pip and Actions updates as reviewable pull requests; release notes mapped onto the labels this repository uses.
- `.editorconfig`, `.gitattributes` — LF and UTF-8-without-BOM declared at repository level, and language statistics that describe the product (Python) rather than the prose around it.
- `assets/social-preview.png` (1280×640), `assets/og-image.png` (1200×630) — social preview and Open Graph artwork in the site's dark graphite/aurora palette.

### Changed (repository presentation, 2026-10-16)
- `README.md`, `README.ru.md`: the licence badge and the licence section said **MIT** while `LICENSE` and `pyproject.toml` had been PolyForm Noncommercial 1.0.0 since 2026-10-15 — corrected, with an explicit note that GitHub's licence badge reads «Other» because PolyForm is not in the catalogue GitHub detects. CI, release, docs-site and star badges added; navigation to the website, wiki and docs site; a «Use cases» table; the offline promise stated in the abstract.
- `README.ru.md` additionally: the abstract was still the English paragraph, and the documentation table pointed at `docs/02_architecture/…` and `AGENTS.md` — paths that do not exist in the published tree. Now it links `docs/ru/…` and `docs/DEFECTS.md`, and carries a table of contents like the English README.
- `pyproject.toml`: `Homepage` now points at the website; `Documentation`, `Wiki` and `Changelog` URLs added; keywords expanded from 6 to 18; classifiers include Python 3.14 and Windows.
- `CONTRIBUTING.md`: licence reference corrected to PolyForm; Discussions, the Code of Conduct and the security channel linked from the quick-links table.
- `mkdocs.yml`: `slugify_unicode` for the table of contents. With the default ASCII slugify every Cyrillic anchor is dropped and the Russian pages' own tables of contents break — measured: `mkdocs build --strict` aborted with 14 broken anchors in `ru/05_article`.

### Added (publication pass, 2026-10-16)
- Root `install.ps1` — deployment installer: fetches the package from `github.com/paulmann/RAGRAF` (or deploys from a local copy with `-SourceDir`), asks for the target directory (default `C:\RAGRAF`), delegates the virtual environment and dependencies to `scripts/install.ps1`, offers to locate AutoClaw and DeepSeek Harness and to configure the connection, and finishes with admin-panel instructions and an access warning. An existing installation is never overwritten silently, `-SkipDeps` runs a rehearsal, exit codes follow the documented 0/1/2/3 contract, and a transcript is written to `~/.ragraf/logs/`.
- `install.ps1` shows AutoClaw values obtained from the product itself (`client_setup.state()`) instead of hardcoding them, and says plainly why it does not write them: AutoClaw accepts MCP servers only through its own interface, and its store belongs to the product. The Harness profile block is written for real — with a backup and a parse check.
- `docs/ru/**` refreshed from the current Russian originals; `README.ru.md` follows the current code.

### Changed
- `src/ragraf/client_setup.py`, `src/ragraf/probes.py`: the hardcoded SagaAI project path is gone; the location comes from `RAGRAF_SAGA_ROOT`, and an unset value is reported as «not found» instead of being guessed.
- `pyproject.toml`: license expression `MIT` → `PolyForm-Noncommercial-1.0.0`, matching `LICENSE` since 2026-10-15.
- `.gitignore`: the whole `/catalog/` directory is ignored — it holds `db_access.json` with a database secret, which the previous per-file rules left uncovered.
- English documentation counts brought back in line with the code (38 facade operations, 40 MCP tools); the tool list and the capability table were regenerated from the sources.

### Added
- English documentation tree (`README.md`, `docs/architecture/`, `docs/implementation/`, `docs/article/`, `docs/skills/`) — full translation of the Russian originals with doc↔code sync notes; Russian originals preserved as `README.ru.md` and `docs/ru/`.
- `ROADMAP.md` with stable improvement IDs (R-*) derived from the 2026-10 production revision.
- `docs/DEFECTS.md` — the full defect register of the revision (43 findings, `file:line` evidence).
- `CONTRIBUTING.md`, `SECURITY.md` (with an honest threat model and known-open items), issue templates (defect report, doc divergence), PR template.
- GitHub Actions CI (`ci.yml`): hygiene (syntax, BOM/CRLF, doctrine), PowerShell parser + PSScriptAnalyzer, install + 6 portable suites + synthetic-corpus smoke on Windows/Ubuntu × Python 3.13/3.14, package build with PEP 639 verification.

### Changed (installer refactor — production pass)
- `scripts/install.ps1`: concurrent stdout/stderr drain (fixes pipe deadlock); per-step timeouts with `-TimeoutScale`; free-disk-space gate (`-MinFreeGb`); Microsoft Store Python stub detection; `selftest`/`index` parsed from `--json` instead of localized text; transcript log to `~/.ragraf/logs/`; `-SummaryJson` for CI; guarded `-Force` venv removal; «venv inside repo» warning for new venvs; usage-vs-environment exit codes fixed; cross-platform activation hints. **(Defects D-01…D-12.)**
- `scripts/install-joern.ps1`: opt-in `-Download` (official GitHub release + Adoptium API) with streaming download, size sanity and **SHA-256 verification before unpacking**; disk-space gate; `JAVA_HOME`/`PATH` restored in `finally`; platform-aware launcher discovery + `--help` smoke test with timeout; PHP-frontend confirmation via `--list-languages`; documented exit codes. **(D-13…D-15.)**
- `scripts/ragraf.ps1`: interpreter resolution (`-Python` → install venv → local `.venv` → PATH), Python ≥3.13 version gate, Store-stub skip, `[IO.Path]::PathSeparator`, `PYTHONIOENCODING` save/restore. **(D-16, F-03.)**
- `scripts/PSScriptAnalyzerSettings.psd1`: shipped analyzer baseline — 0 errors / 0 warnings with four justified rule exclusions.

## [0.1.0] — 2026-10-12

First public release («Публикация RAGRAF: установщик, README, обезличенное дерево», `df7c1be`).

### Added
- Core: 22 facade operations, 23 MCP tools, three SQLite stores (graph / lexvec / control), immutable revisions with an append-only drift ledger, checksum guard with auto-reindex and locking (pid-liveness aware).
- Indexing pipeline: scan → tree-sitter AST (16 languages) → name resolution → schema from migrations → optional Joern CPG → FTS5 + 384-dim vectors (`fastembed`, no torch), embedding reuse by `chunk_sha256`.
- Optional CPG layer: Joern 4.0.99 + JDK 21 integration with 12 run-verified workarounds documented (`docs/03_implementation/CPG_INTEGRATION.md` §8); honest `capability=degraded` mode.
- Entry points: `ragraf` CLI (exit-code contract 0/1/2/3), `tools/ragraf-mcp.py` (MCP stdio server), `tools/ragraf-admin.py` (loopback admin panel), `scripts/ragraf.ps1`.
- Telemetry: `usage_call` journal with per-agent/per-task statistics and savings estimates (estimates labeled).
- Installer with step-by-step verification and summary table; 10 test suites on synthetic fixtures (6 portable, 164 checks).
- Measurement artifacts: M2 rev-0012 (20 commits) and rev-0025 (8 commits) in `bench/results/`.

### Fixed (found during installation checks, before publication)
- `tools/ragraf.py` crashed after `pip install` — the file name shadowed the package (`'ragraf' is not a package`); the wrapper now strips `tools/` from `sys.path`.
- `pyproject.toml`: removed the legacy license classifier — incompatible with `license = "MIT"` under PEP 639 and broke the whole build.
- Added `ijson` to dependencies (needed by the CPG export parser) and the optional `tls` extra for `truststore`.

### Found by
- Installation-verification runs of the maintainer environment (see the release commit message for the full protocol: clean-environment install, synthetic-project init→index→search→symbol→code, 6 portable suites, syntax of 49 files, BOM/CRLF clean).

[Unreleased]: сравнение ведётся по коммитам; теги прежних выпусков сняты с публикации
[0.12.0]: https://github.com/paulmann/RAGRAF/releases/tag/v0.12.0
[0.11.0]: https://github.com/paulmann/RAGRAF/releases/tag/v0.11.0
[0.10.0]: https://github.com/paulmann/RAGRAF/releases/tag/v0.10.0
[0.4.1]: https://github.com/paulmann/RAGRAF/compare/v0.4.0...main
[0.2.0]: выпуск снят с публикации, история в архиве
[0.1.0]: выпуск снят с публикации, история в архиве
