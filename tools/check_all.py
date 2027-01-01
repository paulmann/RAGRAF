"""Раннер проверок проекта: один запуск, один вердикт.

Зачем. Единого раннера в проекте не было: 77 файлов в `tests/` — самостоятельные
скрипты, и запускать их приходилось по одному (в инструкции AGENTS.md так и
написано). Из-за этого «прогнать проверки» на практике значило «прогнать те,
которые вспомнил», и часть проверок не запускалась месяцами.

Что делает:
  * запускает каждый файл ОТДЕЛЬНЫМ процессом (у проверок свои фикстуры и свои
    коды возврата) с ограничением времени;
  * печатает вердикт по каждой и итог, а в конце — строку для отчёта;
  * делит проверки на группы, потому что не все они равны по требованиям:
      `core`      — ядро индекса, чужие проекты и сервисы не нужны (по умолчанию);
      `external`  — нужны другие корпуса на этой машине (z.batteryservice.ru,
                    SagaAI, RDP-Diagnostic-Tool и т.п.);
      `service`   — нужен запущенный сервис (админ-панель, MCP по HTTP, Joern,
                    модель эмбеддингов, видеокарта);
      `all`       — всё подряд (может включать заведомо красные проверки чужих
                    проектов — см. `--list`).

Почему группы заданы списком, а не «угаданы» по имени файла: угадывание
ошибается молча (проверка попадёт в `core`, потребует чужой корпус и упадёт по
чужой причине). Список видно в `--list`, и его можно поправить одной строкой.

Границы: раннер НЕ заменяет `tools/Invoke-ProjectDoctrine.ps1` (чекер конвенций
по исходникам) — он запускает проверки `tests/`. Для полного вердикта нужно и
то, и другое; в конце раннер об этом напоминает.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable

#: Ядро: проверки, которым не нужны ни другие проекты, ни запущенные сервисы.
CORE = [
    "test_lang_routing.py", "test_generic_extract.py", "test_inheritance.py",
    # 09.12.2026: семантика C# и жизненный цикл JVM (сироты не должны копиться),
    # термины (глоссарий + выученные пары) и прогресс переиндексации.
    "test_csharp_semantics.py", "test_jvm_lifecycle.py",
    "test_glossary_terms.py", "test_index_progress.py",
    # 11.12.2026: телеметрия стадии CPG (журнал, снимки процесса, признак
    # зависания). Набор герметичен: реальный Joern не нужен, дочерние процессы —
    # python, каталоги — во временном.
    "test_cpg_telemetry.py",
    "test_cpg_call_names.py", "test_graph_algo.py", "test_capability_consistency.py",
    "test_text_from_index.py", "test_dedupe.py", "test_ensure.py", "test_ensure_entry_config.py", "test_outline_passages.py",
    "test_mcp.py", "test_mcp_compat.py", "test_access_live.py", "test_mcp_http.py",
    # 13.12.2026: `-p` на КАТАЛОГ корпуса. На Windows открытие каталога как файла
    # даёт «Permission denied», и ошибка читается как проблема прав (отчёт клиента
    # MultiTool). Теперь каталог разрешается в конфиг, а загрузчик говорит правду.
    "test_project_arg.py",
    "test_db_index.py", "test_db_marks.py", "test_db_cross.py",
    # Enterprise: сверка замысла и кода по FQN (contract-drift). Набор
    # герметичен: песочный корпус строится сам, векторы и CPG выключены,
    # чужой индекс сверяется по sha256 до и после вызова.
    "test_contracts.py",
    # Инварианты (возможность invariant-pin, уровень pro): append-only набор,
    # две части снятия, проверка по состоянию и откат всей мутации. Набор
    # герметичен: песочный корпус в %TEMP%, реестр прогонов — в песочнице,
    # лицензия подписана ключом песочницы.
    "test_invariants.py",
    # Оценочный прогон (bench-harness) и иерархия сообществ (community-hierarchy):
    # судьи без модели, закрытая схема набора, детерминизм разбиения и честная
    # пометка выведенных связей. Оба набора герметичны (граф в памяти, sqlite).
    "test_bench_harness.py", "test_communities.py",
    # Порог доказательства на пассаж (evidence-floor): улики, отказ без них,
    # косинус как запасная улика, границы настройки. Набор герметичен.
    "test_evidence_floor.py",
    # Резолвер заглушек-узлов external (Python и др.): уникальное имя, derived,
    # ничьё имя не разрешается. Набор герметичен (sqlite в памяти).
    "test_resolve_external_nodes.py",
    # Слой ответа (answer-generation): промпт из пассажей, проверка цитат,
    # отказ без опоры и без модели. Набор герметичен (клиент-заглушка).
    "test_generate.py", "test_answer_cache.py", "test_answer_budget.py", "test_answer_passages.py", "test_redundancy_context.py", "test_visual_crop.py", "test_embedding_parity.py",
    # Маршрут вопроса (query-router): правила режимов, ключи, план из операций
    # фасада. Набор герметичен (только чистая функция).
    "test_routing.py", "test_graph_gate.py", "test_search_code_fetch.py",
    # Провенанс факта (fact-provenance): вид источника, отказ без ссылки,
    # аддитивная миграция. Набор герметичен (sqlite в памяти).
    "test_fact_provenance.py",
    # Recheck перед записью (recheck-against-source): живой файл против ревизии.
    "test_recheck.py",
    # Покрытие графа кода (graph-coverage-report): доля разрешённых вызовов,
    # внешние заглушки, кэш по ревизии. Набор герметичен (sqlite в памяти).
    "test_graph_coverage.py",
    "test_embedding_drift.py",
    "test_gguf_embedder_manifest.py",
    "test_gguf_embedder.py",
    "test_embedding_contract.py",
    "test_named_doc_boost.py",
    "test_doc_chunk_budget.py",
    "test_channel_weights.py",
    "test_doc_only_reuse.py",
    # 28.12.2026: замеры пяти карточек (rewrite, rerank, section ablation,
    # vector precision) и аудит отказа denied-name. Наборы герметичны.
    "test_query_rewrite_gate.py", "test_rerank_depth.py",
    "test_section_search_eval.py", "test_vector_precision.py",
    "test_denied_name_audit.py",
    "test_ann_threshold.py", "test_contextual_embedding_eval.py",
    "test_evidence_gate_ablation.py", "test_embedder_memory.py",
    "test_fact_quarantine.py",
    "test_fact_scope.py",
    "test_rerank_second_pass.py",
    "test_fact_edge_graph.py",
    # Консолидация фактов (fact-consolidation, 28.12.2026): fact_consolidate
    # принимает готовые выводы (без модели в ядре), проверяет because_of, запрет
    # самоподтверждения, лимит 1..3, derived_depth > 1; пишет только pending;
    # вывод отзывается вместе с основанием (forget/reject/erase). В памяти.
    "test_fact_consolidation.py",
    # Отзыв по живому основанию (revocation-residue-facts, 29.12.2026): вывод
    # с двумя основаниями не теряется при отзыве одного (over-redaction = 0),
    # fact_erase стирает рёбра (включая :vN) и производные (over-retention = 0),
    # kept_dependents/basis_removed/edges_removed в ответе. В памяти.
    "test_fact_revocation.py",
    "test_fact_import_sources.py",
    "test_surface_gate_coverage.py",
    # PageRank/PPR по графу кода (graph-ranking-ppr): PPR от семян, reverse,
    # висячие узлы, согласие torch/python. Набор герметичен.
    "test_graph_rank.py",
    # Запись с предусловием версии (toctou): compare-and-swap на replace и
    # forget, отказ гонки за ключ от индекса. Набор герметичен.
    "test_fact_cas.py",
    # Временная модель факта (fact-temporal-model): интервалы действия,
    # fact_asof, fact_timeline, миграция старой базы. Герметичный (sqlite в памяти).
    "test_fact_temporal.py",
    # Поиск по фактам (fact-recall-ranking): FTS5, порядок, балл, as_of.
    # Набор герметичен (sqlite в памяти).
    "test_fact_recall_ranking.py",
    # Классы срока жизни факта (fact-ttl-classes): TTL_CLASSES, явный ttl_days
    # переопределяет, истечение только скрывает. Набор герметичен.
    "test_fact_ttl_classes.py", "test_fact_quality_bench.py", "test_fact_supersession.py", "test_fact_export_erase.py", "test_fact_observations.py", "test_ab_journal_v2.py", "test_ab_metrics.py", "test_dead_code_candidates.py", "test_symbol_multi_hit.py", "test_cpg_reason.py", "test_csharp_partial.py", "test_task_stats_gate_isolation.py", "test_freshness_read_only.py", "test_replaces_chars_names.py", "test_revision_counters.py", "test_fact_count_vs_span.py", "test_index_light_profile.py", "test_skill_help_sync.py", "test_usage_agent_filter.py", "test_input_source_journal.py", "test_fact_source_stale.py",
    # Входы корпуса «код»/«документы» (code-docs-split): суммы входов по
    # формату, doc-only правка — быстрый режим без CPG даже при пустом журнале
    # расхождений. Набор на временном корпусе, реестр подменён.
    "test_inlet_split.py",
    # Две ревизии входа и два замка записи (code-docs-split, срез 5): замки
    # code/docs независимы, rev_history.inlet и rev.json.inlets, правка только
    # кода переносит документный слой без чтения документов. Временный корпус.
    "test_inlet_revisions.py",
    # Составной index_rev `code:rev-N/docs:rev-M` (code-docs-split, срез 6):
    # конверт и index_status несут составную ревизию рядом с одиночной;
    # doc-only пересборка расходится по входам. Временный корпус.
    "test_index_rev_composite.py",
    # Пин контракта отдельно от формы данных (contract-data-split, 28.12.2026):
    # result_shape/shape_hash/split_hashes — значения и порядок не влияют,
    # добавление/удаление поля и смена типа меняют форму. Герметичный.
    "test_contract_data_split.py",
    # Сверка разобранной таблицы с картинкой региона (table-region-check):
    # структурные проверки (ragged/empty/header), промпт и разбор ответа
    # модели, честная граница vision_unavailable, живой кроп XLSX docvisual.
    "test_table_region_check.py",
    # Мутационное тестирование RAG-пайплайна (mutation-testing-rag-pipeline,
    # 29.12.2026): операторы четырёх стадий (query/retrieval/context/generation
    # и конфиг), заглушка модели, rubric без allowed_sources. Герметичный.
    "test_rag_mutations.py",
    # Скрытые позитивы code-QA наборов (hidden-positives-code-bench,
    # 29.12.2026): эвристика релевантности кандидата, строгий и рыхлый recall,
    # эталоны не меняются. Герметичный.
    "test_hidden_positives.py",
    # Канал редких идентификаторов (imprint-rare-identifier-recall,
    # 29.12.2026): IDF-взвешенное точное совпадение, RRF, замер без модели.
    "test_rare_identifier.py",
    # Тихий отказ инструмента и абстиненция по доказательству
    # (silent-tool-failure-abstain, 29.12.2026): удалённое свидетель,
    # приманки, ворота evidence.judge, доля тихих ответов. Герметичный.
    "test_silent_failure_abstain.py",
    # Form bias в ранжировании (form-bias-ranking, 30.12.2026): связь скора и
    # ранга с длиной, позицией термина, долей слов вопроса и стилем; контроли
    # формы (нормировка длины, обрезка) на выданных хитах — без правки поиска.
    # Герметичный (FakeFacade/FakeLexvec).
    "test_form_bias.py",
    # Провенанс и структура документа в op_doc_search
    # (doclayout-provenance-bench, 29.12.2026): locator/heading_chain/level,
    # recall@k и Evidence@k на bench/eval_docs.yaml. Герметичный.
    "test_doc_structure_provenance.py",
    # Пост-фильтрация абзацев после RRF (longrag-postretrieval-filtering,
    # 29.12.2026): абзацы, адаптивный порог τ(q), косинусная дедупликация,
    # фильтр cross-encoder на подменном скорере. Герметичный.
    "test_postretrieval_filter.py",
    # Квантование эмбеддера (quantized-embedder-repair, 29.12.2026): граница
    # GGUF (рантайма нет — причина названа), симметричная int8-квантизация
    # вектора и весов, cosine и topk_flips. Герметичный.
    "test_quantized_embedder.py",
    # Временное направление в фактах (temporal-direction-rerank, 29.12.2026):
    # date-swap на песочнице FactStore — recall/asof/history/timeline.
    "test_temporal_direction.py",
    # Версионированная память (versioned-memory-superseded, 29.12.2026): старый
    # идентификатор поднимает преемника, ссылка на преемника, старая версия
    # доступна, recall — только текущая. Песочница FactStore. Герметичный.
    "test_versioned_memory.py",
    # Штатный перезапуск MCP-сервера: реестр PID, статус и restart. Набор
    # песочный (реестр в .ragraf/tmp) и не трогает живой реестр корпуса.
    "test_server_control.py",
    "test_cli_ops_dispatch.py", "test_task_stats.py", "test_telemetry_facts.py", "test_memory_telemetry_fields.py",
    "test_catalog_state.py", "test_budget_stage.py", "test_budget_ceiling.py", "test_partial_cleanup.py", "test_evidence_lines.py", "test_publish_resume.py", "test_publish_archive.py",
    # Массовый провал разбора обязан называть причину: замер 03.12.2026 —
    # ensure отрапортовал успех при 710 неразобранных файлах из 958.
    "test_parse_health.py",
    "test_structure_p1.py", "test_polyglot_p13.py", "test_p2_features.py",
    # W1–W7 замера A/B 30.11.2026: чтение не пересобирает индекс, служебные
    # каталоги замера вне корпуса, канон впереди копии, доказанность связей,
    # исчерпывающий перебор, журнал замера, словарь понятий. Наборы герметичны
    # (корпус в %TEMP%, векторы и CPG выключены, реестр — в песочнице): иначе
    # они мерили бы состояние чужих корпусов и мешали бы друг другу.
    "test_read_no_reindex.py", "test_excludes_service_dirs.py",
    "test_coordination_exclude.py", "test_coordination.py", "test_gate_claims.py",
    "test_canon_copies.py", "test_callers_proven.py", "test_grep_all.py",
    # Паритет каналов: `ragraf_grep` в MCP и `--brief` в CLI — обещание
    # политики «CLI первым» проверяется, а не подразумевается.
    "test_cli_parity.py", "test_evidence_floor.py", "test_pathclass.py",
    "test_measure.py", "test_synonyms.py",
    "test_docrole.py", "test_exclude_defaults.py", "test_auto_thresholds.py",
    "test_audit_report.py", "test_dedupe_prompt.py",
    # Проверки ядра, которым не нужны ни чужие корпуса, ни сервисы.
    "test_cli_agent_env.py", "test_codes_in_index.py", "test_csharp_records.py",
    "test_dedupe_stability.py", "test_doc_role_index.py", "test_drift_e2e.py",
    "test_exclude_configs.py", "test_excludes_summary.py", "test_exclude_agent_dirs.py", "test_duplicate_paths_share.py", "test_init_project.py",
    "test_mcp_agent.py", "test_node_accounting.py", "test_ragraf_interpreter.py",
    "test_ragraf_mode.py", "test_script_extract.py", "test_signature_cut.py",
    "test_doc_layer.py",
    "test_doc_layer_office.py",
    "test_doc_layer_data.py",
    "test_doc_layer_archive.py",
    "test_doc_layer_mass.py",
    # X1, 09.11.2026: провенанс документа и вывода (версии, интервалы, рёбра
    # деривации). Набор герметичен (песочный корпус в %TEMP%, векторы выключены)
    # и проверяет то, что нельзя увидеть чтением: редакция на дату, скрытие
    # заменённой, транзитивный обход с outside_cap и чистку при ротации.
    "test_provenance.py",
    # X3, 09.11.2026: якоря замысла в комментариях (объявление модулей и
    # контрактов рядом с кодом). Набор герметичен (песочный корпус в %TEMP%,
    # векторы выключены) и проверяет то, ради чего блок 2 затевался: разметка
    # проверяема (закрытые ключи, адрес файл:строка), манифест главнее якоря,
    # а source=manifest не читает якоря вовсе.
    "test_contracts_anchors.py",
    # X4, 09.11.2026: кейсы поведения (шаги, запрет обхода, пин ревизии)
    # и парный прогон по кейсам. Набор герметичен: песочный корпус в
    # %TEMP%, векторы выключены, журнал и состояние гейта свои.
    "test_quality_cases.py", "test_retrieval_metrics.py",
    # X5, 09.11.2026: подготовка корпуса к индексации (preflight: время,
    # слепые зоны, готовность) и единый текст отказа. Набор герметичен:
    # песочный каталог в %TEMP%, индекс строится только для проверки отказа.
    "test_preflight.py",
    "test_contract_pin.py",
    # stale-tool-authority-mcp (30.12.2026): пин хранит форму подтверждённого
    # описания; расхождение инструмента называет, ЧТО расширилось (новый
    # аргумент, снятое обязательное, расширенный enum) и даёт в limits
    # «одобрение устарело»; сужение и смена пометок — другими классами; старый
    # пин без формы — unknown с причиной. Песочница в %TEMP%.
    "test_stale_tool_authority.py",
    # X19: итог выпуска — вердикт, код и три представления одного состояния.
    # Набор не запускает полный гейт (он собирает поставку и портит её пять раз);
    # проверяется представление: state → строки / markdown / JSON.
    "test_release_gate.py",
    # X7: трассы подтверждённых сбоев. Набор песочный: свой журнал в %TEMP%,
    # живой индекс не открывается.
    "test_quality_traces.py",
    "test_telemetry_agent.py", "test_threshold.py", "test_watch.py",
    "test_state_isolation.py",
    # Этап 9: политика хранения. Набор герметичен (песочный корпус в %TEMP%,
    # векторы выключены, 27 с), поэтому идёт в ядро: удаление данных — это
    # то, что нельзя проверять «когда-нибудь потом».
    "test_storage_policy.py",
    # Этап 11: числа в документах. Набор был вне ВСЕХ групп, поэтому его краснота
    # никого не останавливала: он падал на неполной песочнице (не копировались
    # assets, файлы поставки и tools/surface_counts.py) и на литерале «54
    # operations», устаревшем после этапа 10. Проверка, которую никто не
    # запускает, — это проверка, которая врёт о состоянии проекта.
    "test_documented_numbers.py",
    # Этап 8: доказательность графа. Набор герметичен (песочный корпус в %TEMP%,
    # векторы выключены) и проверяет ровно то, ради чего этап затевался: вывод
    # не должен выглядеть фактом НИ В ОДНОМ ответе.
    "test_edge_evidence.py",
    # Этап 10: честность графа целиком. Набор герметичен (песочный корпус в
    # %TEMP%, векторы и CPG выключены, 33 свойства) и проверяет то, что нельзя
    # увидеть чтением: ни одно ребро не ведёт в отсутствующий узел, каждая
    # операция со связями называет вид доказательства либо прямо говорит, что
    # вопрос к ней не применяется, а порог достоверности задаётся вызовом.
    "test_graph_honesty.py",
    # Этап 12, 31.10.2026: механизм чистоты текста. Набор герметичен (песочница
    # в %TEMP%, реальный прогон инструмента только при его наличии) и проверяет
    # то, чего прежняя проверка не видела: двоичный файл и UTF-16 не считаются
    # «грязными», CRLF функциональных расширений не меняется, записи archive/**
    # и копии community/** не подаются инструменту, каталог отклоняется. Причина
    # — измеренный вред: нормализация ломала сверку по sha256 и RFC 4180 csv.
    "test_text_hygiene.py",
    # Этап 12, 31.10.2026: переиспользование векторов. Набор герметичен (временное
    # хранилище в %TEMP%) и закрепляет то, что нельзя увидеть чтением: строка vec0
    # не переписывается, если вектор уже посчитан, покрытие считается по chunk_id,
    # а не по метке ревизии, перенос вектора идёт запросом INSERT…SELECT, уборка
    # ревизии не удаляет векторы живых ревизий. Плюс страховка от возврата
    # соединения `vec_meta` с `vec_chunk` — оно стоило 16,98 с против 0,17 с.
    "test_vector_reuse.py",
    # Проверка git-бота: короткий sha приводится к полному, а не даёт ложный
    # «0 прогонов» (измерено 04.12.2026); сеть не трогается — gh_api подменён.
    "test_ci_health_sha.py",
    # Векторный слой: число векторов ревизии в контракте ответа и выдача при
    # ближайших соседях, принадлежащих другим ревизиям. Модель эмбеддингов
    # подменяется детерминированной заглушкой — проверяется хранилище, а не ONNX.
    "test_vector_layer.py",
    # Этап 12, находка 2: брошенная ревизия закрывается по признаку живости.
    # Набор герметичен (журнал в %TEMP%) и проверяет ровно то, что нельзя
    # проверить чтением кода: живая запись не закрывается, устаревшая —
    # закрывается однократно и с событием, запечатанная не трогается.
    "test_stale_revision.py",
    # Этап 13, 01.11.2026: одна сверка корпуса вместо трёх + лечение отпечатка.
    # Набор герметичен (временный корпус в %TEMP%) и закрепляет то, что нельзя
    # увидеть чтением: полная сверка даёт отпечаток без второго обхода дерева,
    # после доказанного равенства сумм отпечаток ЛЕЧИТСЯ (иначе дешёвый путь
    # умирает навсегда и каждая операция читает весь корпус), прогон, не
    # закрепивший ревизию, в реестр не пишется.
    "test_watch_single_scan.py",
    # Этап 13: контракт замера пользы. Проверяется не «поиск работает», а то, что
    # замер считает ТО ЖЕ, что продукт: материал хита из реестра форматов, микс
    # равен сумме, подсказка code_candidate — только при отсутствии кода в выдаче,
    # арифметика метрик на синтетике и отказ наборе, противоречащем корпусу.
    "test_usefulness_contract.py",
    # Этап 14: границы безопасности. Набор герметичен (хранилище и реестр в
    # %TEMP%) и проверяет отрицательные утверждения — их нельзя подтвердить
    # чтением: уровень доступа отказывает ДО обработчика, значение секрета не
    # уходит в list/show, каждая выдача и каждый отказ попадают в аудит.
    "test_secret_isolation.py",
    # Этап 15: установка с нуля. Состояние не пишется внутрь каталога
    # интерпретатора (проверяется на воспроизведённом раскладе установки),
    # `ensure --no-vectors` доходит до индексатора, а команды `ragraf-mcp`
    # и `ragraf-admin` объявлены и ведут в пакет, а не в `tools/`.
    "test_install_layout.py",
    "test_install_from_scratch.py", "test_bootstrap.py",  # запуск «не тем» python
    "test_backups.py",  # копии хранилища: структура, сроки, дедупликация, restore
    # Этап 18: первый запуск на корпусе без состояния не выносит OperationalError.
    # Замер 23.11.2026 (192.168.31.31): таймер вызывал check на корпусе без .ragraf,
    # и в журнал/systemd уходил текст исключения вместо причины.
    "test_uninitialized_state.py",
    # Этап 15, находка из вопроса этапа 14. Набор герметичен (песочный корпус
    # и свой каталог состояния в %TEMP%) и закрепляет то, что нельзя увидеть
    # чтением: ревизия без живого слоя баз НАЗЫВАЕТ причину в своей записи.
    # Замер 01.11.2026: rev-1193, rev-1195, rev-1204, rev-1221 показывали
    # `databases items=0` без объяснения, и разбирать их пришлось вручную.
    "test_db_layer_visibility.py",
    # Этап 1 плана «Агентские интеграции» (01.11.2026): фундамент LLM-слоя.
    # Набор герметичен (песочный корпус и свой каталог состояния в %TEMP%,
    # поддельный транспорт вместо сети) и закрепляет пять утверждений, которые
    # нельзя проверить чтением: отказ вместо пустого ответа, устойчивый
    # отпечаток, отсутствие второго платного вызова, факт без упоминания
    # отвергается, ключ не попадает ни в ответ, ни в файл настроек.
    "test_docgraph_foundation.py",
    # Этап 2 (01.11.2026): извлечение фактов из документов. Набор герметичен
    # (песочный корпус и свой каталог состояния в %TEMP%, поддельный транспорт
    # вместо сети) и закрепляет то, что нельзя увидеть чтением: повторный прогон
    # не делает ни одного платного вызова и оставляет слой побайтово тем же,
    # цитата вне чанка отвергается кодом, смена версии промпта инвалидирует кэш,
    # отказ провайдера на середине не оставляет полузаписанного слоя.
    "test_docgraph_extract.py",
    # Этап 3 (01.11.2026): две операции чтения документного графа и гейт изданий.
    # Набор закрепляет то, чего не видно чтением: у каждого факта в ответе есть
    # адрес (у пары документов — с обеих сторон), факт без адреса считается в
    # rejected_no_citation, а не теряется молча; под Community обе операции
    # отвечают EditionRefusal с названием издания, под разрешённой возможностью —
    # исполняются; depth/limit вне диапазона дают код ошибки вызова; набор
    # инструментов MCP, их описания и обработчики совпадают; проход извлечения
    # закрыт той же возможностью, что и чтение.
    "test_docgraph_ops.py",
    # neighbor-hop-discount (28.12.2026): сосед входит с весом 0.85 за хоп и
    # только если его собственный пассаж (document_chunk.text) называет его имя;
    # сосед без пассажа не входит и не раскрывается, отказ — rejected_no_evidence.
    "test_docgraph_hop_discount.py",
    # Межкорпусные соседи (neighbor-hop-discount, срез 28.12.2026): один хоп —
    # вес хита × 0.85 и порог собственного доказательства (сниппет или symbol);
    # хит без доказательства не входит и считается в rejected_no_evidence.
    "test_neighbors_hop_discount.py",
    # Этап 3.1 (01.11.2026): числа навыка сверяются с кодом. Набор появился из
    # измеренного дефекта: навык заявлял «39 операций / 41 инструмент» при 64 и 71,
    # а правило чисел в check_skill_variants.py применялось только к копиям файлов
    # с режимом declared — файлы identical сравнивались лишь побайтово, и копии
    # сходились в неверном числе. Плюс шаблон не видел формы «проверок».
    # Набор работает на песочнице (--root) и подсадками доказывает оба случая.
    "test_skill_numbers.py",
    # Этап 4 (01.11.2026): dual-level поиск — `mode` у `search`, уровень «тема» из
    # документного графа. Набор закрепляет то, чего не видно чтением: `auto`
    # остаётся прежним поведением (те же хиты, те же оценки), уровень «тема» только
    # ДОБАВЛЯЕТ хиты с адресами и не переставляет лексические, ключи запроса
    # кэшируются (второй запрос не платит), а деградация названа полем `degraded` с
    # причиной: нет модели, нет слоя, нет издания, темы не собраны.
    "test_docgraph_search.py",
    # Этап 5 (02.11.2026): темы и карта документного графа. Набор герметичен
    # (песочный корпус, свой каталог состояния, поддельные провайдеры) и закрепляет
    # то, чего не видно чтением: theme_id вычислим и стабилен, у каждого участника
    # адрес, сводка без цитат не выдаётся и не пишется, «тем нет» отличается от
    # «слой не собран», а обе операции закрыты возможностью doc-graph.
    "test_docgraph_themes.py",
    # HARNESS 44.7.0 (02.11.2026): поддержка моста хуков.
    # Набор закрепляет три измеренных дефекта: команда хука начиналась с кавычки
    # (PowerShell: ParserError, код 1), вывод падал UnicodeEncodeError на cp1252
    # (и fail-open сообщал «вызов разрешён»), а DEFAULT_MODE расходился с ядром.
    # Плюс то, что нельзя увидеть чтением: моста и протокола нет в сборке, установка
    # идёт командой клиента и требует хранилища pnpm профиля.
    "test_harness_bridge.py",
    # Интеграция Claude Code (02.11.2026): установка, идемпотентность, откат, хуки.
    # Набор герметичен (свой каталог настроек в %TEMP%, `--home`) и закрепляет то,
    # чего не видно чтением: второй запуск не меняет файл продукта и не плодит
    # копии, чужие хуки и правила остаются целыми, откат снимает только наше,
    # `SessionStart` отвечает по протоколу клиента, метка задачи ставится первым
    # запросом и не меняется вторым. Подсадки (пропало событие, снята
    # дедупликация, раздел дописывается всегда) обязаны давать отклонение.
    "test_claude_code_integration.py",
    # CLI-плагин Claude Code: та же упаковка без MCP-сервера, вызовы через
    # scripts/ragraf.py и CLI RAGRAF; валидатор клиента и хук без модели.
    "test_claude_cli_plugin.py",
    # Реестр и граф: три набора, закрывающие класс «ревизия есть, записи нет».
    # До этого они не входили ни в одну группу, то есть существовали, но не
    # запускались: `test_registry_counts` (числа из запечатанной ревизии),
    # `test_parallel_index` (два прогона одного и разных корпусов) и
    # `test_registry_owner` (замер 06.11.2026: rev-1442/1443/1446/1448/1449
    # закреплены в графе, а в реестре нет — сторож с отведённым каталогом
    # состояния пересобирал ЖИВОЙ корпус). Наборы герметичны: корпус и оба
    # реестра в %TEMP%, векторы выключены.
    "test_registry_counts.py",
    "test_parallel_index.py",
    "test_registry_owner.py",
    # Замки (06.11.2026): захват атомарный, возраст не отбирает живой замок,
    # брошенные снимаются, чужой замок не снимается. Набор герметичен (свой
    # каталог состояния в %TEMP%) и запускает два процесса на гонку.
    "test_locks.py",
    # Старый код в живом процессе (06.11.2026): отпечаток сборки покрывает
    # пакет целиком, и расхождение с диском называется в ответе.
    "test_code_drift.py",
    # 22.11.2026: замечания внешнего разбора на проекте заказчика. Каждая
    # проверка воспроизводит наблюдение на своём песочном корпусе: TypeScript
    # (стрелочные функции, псевдонимы типов), связывание вызовов по импорту,
    # честность `dead_code`, разбор `.astro`, разделение «библиотека» и
    # «векторы» в `index_status`, выключение слоя баз настройкой корпуса,
    # вид изменения в журнале расхождений, `neighbors` при двух корпусах,
    # громкий отказ на повреждённом реестре, доступность каталога состояния.
    "test_client_report.py",
    "test_drift_restore.py",
    # 09.12.2026: навыки поверх MCP (SEP-2640) и обмен между харнессами.
    # Пять наборов: модель навыка (манифест, лимиты, границы), проводной слой
    # (skills/list, skills/get, skill://, directory/read), обмен (бандл, сверка,
    # импорт, откат, V1/V2), HTTP-каталог (opencode + agent-skills), подпись.
    # Все герметичны: корпус, конфигурации клиентов и ключи — во временном
    # каталоге, живые харнессы не читаются и не меняются.
    "test_skill_pack.py",
    "test_skill_mcp.py",
    "test_skill_exchange.py",
    "test_skill_http.py",
    "test_skill_sign.py", "test_embedder_shared.py", "test_status_snapshot_cheap.py", "test_facade_pool.py", "test_corpus_param.py", "test_fanout.py", "test_corpora_map.py", "test_index_queue.py", "test_mcp_concurrent.py", "test_index_read_parallel.py",
    # 13.12.2026: страж цикла не должен видеть СВОЙ прогон (на собственном
    # запуске отвечал «идёт и движется»), но обязан видеть чужой.
    "test_cycle_guard.py",
    # 20.12.2026: отчёты сообществ верхнего уровня в глобальном поиске
    # (hierarchical-communities, срез 1): песочница, свой индекс, без сети.
    "test_communities_global.py",
    # 22.12.2026: флип кейса — блок, затем классификация flaky/regression.
    "test_flaky_classification.py",
    # 23.12.2026: ensure после исчезновения .ragraf не говорит «индекс актуален».
    "test_ensure_missing_index.py",
    # 25.12.2026: реестр сверяется с фактическим индексом (catalog_mismatch).
    "test_registry_index_consistency.py",
    # 28.12.2026: период из вопроса (прошлый месяц/квартал, Q3 2025, год, недавно)
    # фильтрует doc_search по интервалу действия документа.
    "test_question_period.py",
]

#: Нужны другие корпуса на этой машине (путь и наличие — не наша зона).
EXTERNAL = [
    "test_css_layer.py", "test_class_usage.py", "test_report_facts.py",
    "test_dedupe_effect.py", "test_rdpmon_ops.py", "test_sagaai_catalog.py",
    "test_sagaai_function.py", "test_sagaai_instruction.py",
    "test_sagaai_page_loads.py", "test_sagaai_skill.py", "test_task_stats_sagaai.py",
    "test_watch_live.py", "test_agents_prompt.py", "test_excludes_prompt.py",
    "test_dangerous_fix_final.py", "test_new_langs_indexed.py",
    "test_slash_ragraf.py", "test_fixes_package.py",
]

#: Нужен запущенный сервис, внешний процесс или устройство.
SERVICE = [
    "check_admin_agents.py", "check_admin_dedupe.py", "test_gpu_backend.py",
    "test_gpu_settings.py", "test_gpu_threshold.py", "test_joern_names.py",
    "test_joern_server.py", "test_joern_speed.py", "test_server_reuse.py",
    "test_server_settings.py", "test_server_speed.py", "test_agent_stats_live.py",
    "test_cpg_carry.py", "test_sagaai_child_output_encoding.py",
]


def discover() -> list[str]:
    return sorted(p.name for p in (ROOT / "tests").glob("*.py"))


def group_of(name: str) -> str:
    if name in CORE:
        return "core"
    if name in EXTERNAL:
        return "external"
    if name in SERVICE:
        return "service"
    return "other"


#: Файлы живого состояния, за которыми следит раннер: прогон проверок не
#: должен менять состояние, на котором сам же и проверяет (этап 7).
LIVE_STATE = ("settings.json", "catalog.json", "registry_history.jsonl",
              "sources.json", "access_tokens.json", "db_access.json",
              # Лицензия копируется вместе с реестром: без неё набор видит
              # Community и Pro-операции отказывают, хотя в дереве разработчика
              # они разрешены. Тогда «набор упал» означало бы «нет лицензии в
              # песочнице», а не дефект кода. Замер 09.11.2026 (X7):
              # test_provenance краснел только под раннером.
              "edition.license", "edition.license.sig")


#: Что в файле живого состояния СОДЕРЖАТЕЛЬНО, без подвижных отметок времени.
#: `Catalog.save()` двигает `updated_at` при каждом сохранении — в том числе
#: когда сохраняет ДРУГОЙ процесс (индексируется другой корпус, отвечает
#: долгоживущий MCP-сервер на том же реестре). Замер 31.10.2026: два прогона
#: подряд назвали разных виновников (`test_mcp_compat`, `test_doc_layer_archive`),
#: а поодиночке ни один из них живой реестр не трогал. Обвинять набор за чужую
#: запись — ложная улика: сторож должен называть смену СОСТАВА (появилась
#: тестовая разработка, изменился признак индексации), а сдвиг даты называть
#: отдельно и не валить прогон.
VOLATILE_KEYS = ("updated_at",)


def live_state_semantics(path: Path) -> str | None:
    """Содержательная часть файла состояния: без подвижных отметок времени.

    У реестра разработок сравнивается СОСТАВ (имена записей), а не подробности
    каждой: чужой процесс, переиндексировавший свой корпус, законно меняет
    `rev_id`, `indexed_at` и `runs` — и это не дело набора. Что набором
    действительно считается нарушением — появление или исчезновение
    разработки (например, тестовой пробы) в живом реестре.
    """
    import hashlib
    import json

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(data, dict):
        for key in VOLATILE_KEYS:
            data.pop(key, None)
        entries = data.get("entries")
        if isinstance(entries, dict):
            # Только имена: подробности записи двигает тот, кто её индексирует.
            data["entries"] = sorted(entries)
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def live_state_digest() -> dict[str, str]:
    """Контрольные суммы живого `catalog/`: снимок до и после каждого набора."""
    import hashlib

    base = ROOT / "catalog"
    out: dict[str, str] = {}
    for name in LIVE_STATE:
        path = base / name
        if path.exists():
            out[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def live_state_semantic_digest() -> dict[str, str]:
    """Содержательные отпечатки живого `catalog/`: без подвижных отметок."""
    base = ROOT / "catalog"
    out: dict[str, str] = {}
    for name in LIVE_STATE:
        path = base / name
        if path.exists():
            value = live_state_semantics(path)
            if value is not None:
                out[name] = value
    return out


def suite_temp_base() -> Path:
    """Каталог временных файлов для наборов: вне корпуса, но записываемый.

    Замер 03.12.2026: `TEMP` в этой среде указывает в профиль, куда запись
    запрещена, а `tempfile.gettempdir()` в таком случае ОТКАТЫВАЕТСЯ на
    рабочий каталог. Следствие: песочные корпуса наборов появлялись в корне
    проекта и попадали в скан — число файлов корпуса 1055 → 1109 за один
    прогон, а числа README переставали совпадать с ревизией. База выбирается
    явно: `.ragraf/tmp/suites` внутри дерева, но вне корпуса (`.ragraf`
    исключён сканером и не входит в git).
    """
    import tempfile

    explicit = os.environ.get("RAGRAF_SUITE_TMP", "").strip()
    candidates = ([Path(explicit)] if explicit else []) + [ROOT / ".ragraf" / "tmp" / "suites"]
    for path in candidates:
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / f".write-probe-{os.getpid()}"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return path
        except OSError:
            continue
    return Path(tempfile.mkdtemp(prefix="ragraf-suite-"))


def clean_suite_temp() -> tuple[int, int, float]:
    """Убрать каталоги наборов во временной базе. Возвращает (убрано, осталось, МБ).

    Почему отдельная уборка: `run_one` убирает свой каталог, но SQLite держит
    `-wal`/`-shm` до выхода процесса, и удаление молча не удаётся — каталог
    остаётся жить. Здесь повторная попытка на всю базу сразу и честный счёт
    того, что осталось.
    """
    base = suite_temp_base()
    removed = 0
    for path in sorted(base.glob("ragraf-state-*"), reverse=True):
        shutil.rmtree(path, ignore_errors=True)
        if path.exists():
            continue
        removed += 1
    left = [p for p in base.glob("ragraf-state-*") if p.exists()]
    size = 0
    for path in left:
        for item in path.rglob("*"):
            try:
                if item.is_file():
                    size += item.stat().st_size
            except OSError:
                continue
    return removed, len(left), round(size / 1_048_576, 1)


def suite_state_dir(name: str) -> Path:
    """Каталог состояния ОДНОГО набора: копия реестра, а не живой файл.

    Замер 30.10.2026: одиннадцать наборов из пятидесяти четырёх писали в живой
    `catalog/` — через CLI, MCP-сервер и админ-панель, которые наследуют
    окружение процесса. Поэтому раннер даёт каждому набору свой каталог
    состояния: содержимое живого реестра копируется туда (набор видит те же
    разработки), а записи уходят в копию и убираются вместе с ней.
    """
    import tempfile

    base = Path(tempfile.mkdtemp(prefix=f"ragraf-state-{name.replace('.py', '')}-",
                                 dir=str(suite_temp_base())))
    live = ROOT / "catalog"
    for fname in LIVE_STATE:
        source = live / fname
        if source.exists():
            try:
                shutil.copy2(source, base / fname)
            except OSError:
                pass
    return base


#: Наборы, которым общего предела мало (см. `run_one`). Замер 01.11.2026:
#: test_cli_ops_dispatch — 27 проверок за ≈540 с при общем пределе 300 с, то есть
#: исправный набор получал вердикт «провалено».
SLOW_TIMEOUTS: dict[str, int] = {"test_cli_ops_dispatch.py": 1200}
# 1200 с (09.11.2026, X7): набор запускает CLI по каждой операции, а операций
# стало 76; при пределе 900 с он упирался в предел, а не в дефект.


def failure_excerpt(out: str, marks: int = 40, tail: int = 40) -> str:
    """Выжимка провала: строки-признаки отказа плюс хвост вывода.

    Зачем не только хвост. Замер 23.11.2026: `test_contract_pin` в групповом
    прогоне дал «241 пройдено, 1 провалено», а в хвосте из 40 строк оказались
    дампы справки argparse — названной проверки в отчёте не было, и разбор
    начался с догадок. Теперь сначала идут строки, по которым отказ виден
    (`[FAIL]`, `ПРОВАЛ`, `Traceback`, `Error`), и только потом хвост.
    """
    lines = (out or "").splitlines()
    marker_re = re.compile(r"\[FAIL\]|ПРОВАЛ|Traceback|\bAssertionError\b|^\s*Error:")
    marked = [line for line in lines if marker_re.search(line)][:marks]
    tail_lines = lines[-tail:]
    if not marked:
        return "\n".join(tail_lines)
    body = "\n".join(marked)
    if tail_lines and tail_lines[-1] not in marked:
        body += "\n--- хвост вывода ---\n" + "\n".join(tail_lines)
    return body


def _kill_suite_tree(proc: subprocess.Popen) -> dict:
    """Убить дерево зависшего набора; вернуть отчёт (кто убит, кто выжил).

    Через `ragraf.proc_lifecycle.kill_tree`: он снимает потомков ДО убийства
    родителя и проверяет результат (`taskkill` там только запасной путь).
    Импорт ленивый: обычный путь раннера не платит за загрузку `ragraf`.
    """
    try:
        src = str(ROOT / "src")
        if src not in sys.path:
            sys.path.insert(0, src)
        from ragraf import proc_lifecycle

        return proc_lifecycle.kill_tree(int(proc.pid or 0))
    except Exception as exc:  # noqa: BLE001 — убийство не должно ронять раннер
        report = {"killed": 0, "survivors": [],
                  "error": f"{type(exc).__name__}: {exc}"}
        try:
            proc.kill()
            report["killed"] = 1
        except Exception:  # noqa: BLE001
            pass
        return report


def run_one(name: str, timeout: int) -> dict:
    started = time.perf_counter()
    # Предел для МЕДЛЕННОГО набора: он запускает четыре десятка процессов CLI,
    # и каждый поднимает модель эмбеддингов. Предел задаётся ИМЕНИ, а не всему
    # раннеру: поднять общий — значит спрятать зависание остальных наборов.
    timeout = SLOW_TIMEOUTS.get(name, timeout)
    live_before = live_state_digest()
    state_dir = suite_state_dir(name)
    # TEMP/TMP/TMPDIR отводятся в тот же внекорпусный каталог: иначе
    # `tempfile` у набора откатывается на рабочий каталог и песочные корпуса
    # снова попадают в скан (замер 03.12.2026).
    temp = str(suite_temp_base())
    # UTF-8 обязателен детям: на Windows вне UTF-8-режима консоль даёт cp1252,
    # и печать кириллицы в наборах падает UnicodeEncodeError (замер 01.01.2027
    # на test_publish_archive.py и test_publish_resume.py).
    env = dict(os.environ, RAGRAF_CATALOG_DIR=str(state_dir),
               TEMP=temp, TMP=temp, TMPDIR=temp,
               PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    try:
        # Свой запуск вместо `subprocess.run(timeout=…)`: на Windows при таймауте
        # `subprocess.run` убивает ТОЛЬКО непосредственного ребёнка и навсегда
        # остаётся в `communicate()`, если набор успел породить потомка, который
        # унаследовал stdout/stderr. Замер 14.12.2026: синтетический ребёнок с
        # внуком — `subprocess.run(timeout=3)` не вернулся за 14 с; `cpg.py:119-123`
        # описывает тот же механизм для JVM. Здесь по таймауту убивается ВСЁ
        # дерево, поэтому раннер не может зависнуть молча.
        proc = subprocess.Popen(
            [PYTHON, str(ROOT / "tests" / name)], cwd=str(ROOT),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8", errors="replace", env=env)
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
            out = (stdout or "") + (stderr or "")
            code = proc.returncode
            timed_out = False
        except subprocess.TimeoutExpired:
            report = _kill_suite_tree(proc)
            try:
                stdout, stderr = proc.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                # Потомки всё ещё держат трубу (или их не удалось убить) —
                # не ждём вечно: закрываем трубы и идём дальше с вердиктом.
                stdout, stderr = "", ""
                for pipe in (proc.stdout, proc.stderr):
                    try:
                        if pipe is not None:
                            pipe.close()
                    except OSError:
                        pass
            out = (stdout or "") + (stderr or "")
            survivors = report.get("survivors") or []
            out += (f"\n[раннер] предел {timeout} с: дерево процесса убито "
                    f"(убито {report.get('killed', 0)}, выжили "
                    f"{', '.join(str(p) for p in survivors) or 'нет'}"
                    + (f", причина: {report['error']}" if report.get("error") else "")
                    + ")")
            code = -1
            timed_out = True
    except OSError as exc:
        out = f"[раннер] не удалось запустить набор: {type(exc).__name__}: {exc}"
        code = -1
        timed_out = False
    seconds = time.perf_counter() - started
    # Пауза перед снимком: дочерний сервер набора может дописать состояние
    # через секунду после выхода процесса, и без паузы запись приписывалась
    # СЛЕДУЮЩЕМУ набору (замер 30.10.2026, второй прогон).
    time.sleep(2.0)
    live_after = live_state_digest()
    shutil.rmtree(state_dir, ignore_errors=True)
    state_left = state_dir.exists()
    live_changed_all = sorted(key for key in set(live_before) | set(live_after)
                              if live_before.get(key) != live_after.get(key))
    # Разделение: смена состава — провал прогона; сдвиг только отметки времени —
    # запись ДРУГОГО процесса, и набор за неё не отвечает.
    semantic_before = live_state_semantic_digest()
    live_changed = [key for key in live_changed_all
                    if semantic_before.get(key) != live_state_semantic_digest().get(key)]
    live_touched = [key for key in live_changed_all if key not in live_changed]
    match = re.search(r"пройдено[:\s]+(\d+)[^\n]*?провалено[:\s]+(\d+)", out)
    passed = int(match.group(1)) if match else 0
    failed = int(match.group(2)) if match else 0
    if match is None:
        # ТРЕТЬЯ форма итога: «ИТОГ: 45 проверок пройдено, 0 провалено» — число
        # СТОИТ ПЕРЕД словом, а не после. Её печатают наборы C#-семантики и
        # родственные им; до 09.12.2026 раннер считал такую строку молчанием:
        # набор прошёл все 45 свойств, а в сводке стояло «0 пройдено,
        # 0 провалено», и он же получал вердикт «провал: не назвал проверок».
        # Форм итога три, все три названы в контракте раннера.
        lead = re.search(r"(\d+)\s+проверок\s+пройдено[^\n]*?(\d+)\s+провалено", out)
        if lead:
            passed, failed = int(lead.group(1)), int(lead.group(2))
    if match is None and (passed + failed) == 0:
        # Вторая законная форма итога: «проверок: 30, успешно: 30, провалов: 0».
        # Её печатают наборы ранних этапов (bench-harness, communities,
        # ci_health_sha). Раньше такая строка считалась «набор молчит»: тест
        # ПРОШЁЛ, а в сводке стояло «0 пройдено, 0 провалено». Форм две, обе
        # названы в контракте раннера. Слово после «успешно» бывает и
        # «провалено» (так печатает test_project_arg: «ИТОГО: проверок 11,
        # успешно 11, провалено 0») — до 14.12.2026 такой набор считался
        # молчащим при 11/11 пройденных.
        alt = re.search(r"проверок[:\s]+(\d+)[^\n]*?успешно[:\s]+(\d+)"
                        r"[^\n]*?провал(?:ов|ено)[:\s]+(\d+)", out)
        if alt:
            total = int(alt.group(1))
            good = int(alt.group(2))
            bad = int(alt.group(3))
            passed, failed = good, bad
            if total != good + bad:
                # Счёт не сходится — это находка набора, а не наша арифметика.
                failed = max(failed, total - good)
    # Контракт набора с раннером: код 0 И РАЗБИРАЕМЫЙ ИТОГ. Набор, который вышел
    # с кодом 0, но не назвал ни одной проверки, ничего не проверил для сводки:
    # раньше он печатался как «ok  0 пройдено, 0 провалено», и это читалось как
    # успех (замер 22.11.2026: девять наборов, сто проверок невидимы).
    silent = code == 0 and not timed_out and (passed + failed) == 0
    tail = [ln.strip() for ln in out.strip().splitlines() if ln.strip()]
    return {
        "name": name, "exit": code, "seconds": round(seconds, 2),
        "timed_out": timed_out, "passed": passed, "failed": failed,
        "silent": silent,
        "summary": tail[-1][:100] if tail else "",
        "live_changed": live_changed,
        # Файлы, у которых сдвинулась только отметка времени: набор их не менял.
        "live_touched": live_touched,
        "state_left": state_left,
        # Хвост вывода нужен только при провале: без него причина остаётся
        # внутри захваченного вывода, и разбор начинается с догадок
        # (замер 30.10.2026: провал test_ensure 3/17 при одиночном 17/0).
        # Провал показывается ДВУМЯ частями: строки-признаки отказа (их ищут
        # глазами) и хвост вывода (в нём причина). Один только хвост в 40 строк
        # у набора, печатающего дампы `--help`, целиком занят справкой
        # argparse — так провал test_contract_pin 23.11.2026 остался без
        # названной проверки.
        "tail_output": failure_excerpt(out),
    }


def take_sandbox_snapshot() -> set[str]:
    """Имена каталогов `ragraf*` во временном каталоге — до прогона."""
    temp = os.environ.get("TEMP") or os.environ.get("TMP") or ""
    root = Path(temp)
    if not temp or not root.is_dir():
        return set()
    try:
        return {item.name for item in root.iterdir()
                if item.is_dir() and item.name.startswith("ragraf")}
    except OSError:
        return set()


def drop_new_sandboxes(before: set[str], *, keep: bool) -> tuple[int, int]:
    """Убрать каталоги, появившиеся за прогон. Возвращает (удалено, осталось неубранных).

    Удаляется только НОВОЕ и только с префиксом `ragraf`: каталог, который был до прогона,
    не трогается ни при каких условиях — иначе раннер убирал бы чужие песочницы, снятые для
    разбора вручную.
    """
    temp = os.environ.get("TEMP") or os.environ.get("TMP") or ""
    root = Path(temp)
    if not temp or not root.is_dir():
        return 0, 0
    appeared = []
    try:
        for item in root.iterdir():
            if not item.is_dir() or not item.name.startswith("ragraf"):
                continue
            if item.name in before:
                continue
            appeared.append(item)
    except OSError:
        return 0, 0
    if keep:
        return 0, len(appeared)
    removed = 0
    for item in appeared:
        shutil.rmtree(item, ignore_errors=True)
        if not item.exists():
            removed += 1
    return removed, len(appeared) - removed


def main() -> int:
    parser = argparse.ArgumentParser(description="Раннер проверок RAGRAF")
    parser.add_argument("--group", default="core",
                        choices=["core", "external", "service", "all"],
                        help="какие проверки запускать (по умолчанию ядро)")
    parser.add_argument("--timeout", type=int, default=300,
                        help="предел на одну проверку, секунд")
    parser.add_argument("--keep-sandboxes", action="store_true",
                        help="не убирать временные каталоги, созданные прогоном")
    parser.add_argument("--list", action="store_true",
                        help="показать состав групп и не запускать")
    args = parser.parse_args()

    found = discover()
    if args.list:
        for group in ("core", "external", "service", "other"):
            names = [n for n in found if group_of(n) == group]
            print(f"{group}: {len(names)}")
            for name in names:
                print(f"  {name}")
        unknown = [n for n in found if group_of(n) == "other"]
        if unknown:
            print("\nВНЕ ГРУПП (укажите группу в раннере):")
            for name in unknown:
                print(f"  {name}")
        return 0

    if args.group == "all":
        selected = found
    else:
        selected = [n for n in found if group_of(n) == args.group]
    if not selected:
        print(f"проверок в группе {args.group} не найдено")
        return 1

    print(f"группа: {args.group} | проверок: {len(selected)} | предел на "
          f"проверку: {args.timeout} с")
    # Снимок песочниц ДО прогона: наборы создают каталоги во временном хранилище, и не все
    # убирают их сами (замер 29.10.2026: 3838 каталогов на 17,7 ГБ, из них `ragraf-arch-*`
    # — по 16 за три часа). Убирается только появившееся за прогон.
    sandboxes_before = take_sandbox_snapshot()
    results = []
    started = time.perf_counter()
    for name in selected:
        result = run_one(name, args.timeout)
        results.append(result)
        if result["timed_out"]:
            flag = "ПРЕДЕЛ"
        elif result["exit"] != 0:
            flag = f"ПРОВАЛ({result['exit']})"
        elif result.get("silent"):
            flag = "МОЛЧИТ"
        else:
            flag = "ok"
        print(f"  {flag:12} {name:42} {result['seconds']:7.1f} с  "
              f"{result['passed']} пройдено, {result['failed']} провалено",
              flush=True)
        if result.get("live_changed"):
            # Живое состояние изменилось за набор: это находка, а не мелочь —
            # следующий прогон начнётся с другого состояния (этап 7).
            print("      | живое состояние изменено: "
                  + ", ".join(result["live_changed"]))
        if result.get("live_touched"):
            # Сдвинулась ТОЛЬКО отметка времени. `Catalog.save()` двигает её при
            # любом сохранении, в том числе от чужого процесса на том же реестре
            # (долгоживущий MCP-сервер). Набору это не приписывается.
            print("      | отметка времени обновлена другим процессом: "
                  + ", ".join(result["live_touched"]))
        if result["exit"] != 0 or result.get("silent"):
            # Хвост вывода провалившегося набора: без него причина не видна.
            # Молчащий набор показывается по той же причине: искать формат итога.
            for line in (result.get("tail_output") or "").splitlines():
                print(f"      | {line[:160]}")

    total_seconds = time.perf_counter() - started
    dropped, left = drop_new_sandboxes(sandboxes_before,
                                       keep=bool(getattr(args, "keep_sandboxes", False)))
    if dropped or left:
        print(f"песочниц убрано: {dropped}" + (f", осталось: {left}" if left else ""))
    # Временная база наборов (`suite_temp_base`) убирается той же уборкой, что и
    # песочницы: без этого каждый прогон оставлял в ней каталог на каждый набор
    # (замер 03.12.2026: 56 каталогов, 34 МБ после одного прогона core).
    temp_dropped, temp_left, temp_mb = clean_suite_temp()
    if temp_dropped or temp_left:
        print(f"временная база наборов: убрано {temp_dropped}" +
              (f", осталось {temp_left} ({temp_mb} МБ)" if temp_left else ""))
    ok = [r for r in results if r["exit"] == 0 and not r.get("silent")]
    bad = [r for r in results if r["exit"] != 0 or r.get("silent")]
    checks_passed = sum(r["passed"] for r in results)
    checks_failed = sum(r["failed"] for r in results)
    print()
    print("=" * 78)
    print(f"ИТОГ: файлов {len(results)}, прошло {len(ok)}, провалено {len(bad)} | "
          f"проверок {checks_passed} пройдено, {checks_failed} провалено | "
          f"{total_seconds:.1f} с")
    for result in bad:
        note = result["summary"] or ("предел времени" if result["timed_out"] else "")
        if result.get("silent"):
            note = ("набор вышел с кодом 0 и не назвал ни одной проверки: "
                    "итог не разобран — печатайте строку "
                    "«пройдено N … провалено M»; последняя строка: " + note)
        print(f"  ПРОВАЛ: {result['name']}: {note}")
    stale_states = [r["name"] for r in results if r.get("state_left")]
    if stale_states:
        print(f"каталоги состояния не убраны ({len(stale_states)}): "
              + ", ".join(stale_states))
    writers = [r for r in results if r.get("live_changed")]
    if writers:
        print(f"ЖИВОЕ СОСТОЯНИЕ ИЗМЕНЕНО наборами ({len(writers)}): "
              + "; ".join(f"{r['name']} [{', '.join(r['live_changed'])}]"
                          for r in writers))
    else:
        touched = [r["name"] for r in results if r.get("live_touched")]
        if touched:
            print("живое состояние: состав не изменён; отметку времени двигал "
                  f"другой процесс ({len(touched)} набор(ов) в окне: "
                  + ", ".join(touched) + ")")
        else:
            print("живое состояние: ни один набор не изменил catalog/*")
    print("Строка для отчёта: "
          f"проверок {len(results)}: пройдено {len(ok)}, провалено {len(bad)}")
    print("Полный вердикт = этот раннер + "
          "tools/Invoke-ProjectDoctrine.ps1 (конвенции исходников)")
    print("=" * 78)
    return 0 if not bad and not writers else 1


if __name__ == "__main__":
    raise SystemExit(main())
