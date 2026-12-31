# Издания pro и enterprise: что написано, что объявлено, что осталось

Документ текущего состояния. Отвечает на один вопрос: **по каждой возможности
платных изданий — есть ли код в сборке, и если нет, то что именно не написано.**
Числа и статусы берутся из `src/ragraf/edition_baseline.json` и проверяются
`edition.baseline_problems`; здесь они не перепечатываются «на память».

## 1. Зачем понадобился статус в данных

До этапа И9 раздел `missing` в ответе `python tools/ragraf.py edition` смешивал
два совершенно разных состояния:

* **«написано, но действует другое издание»** — код в сборке есть, лицензия не
  позволяет;
* **«объявлено, кода нет»** — возможность существует только записью в данных.

Причина была одна и та же: `возможность появляется в издании pro`. Читатель не
мог отличить готовую работу от обещания, а платное искали и не находили —
измерено на этапе И9: у enterprise в `missing` стояли пять pro-возможностей, из
которых четыре не имели ни одной операции в сборке.

Поэтому у каждой возможности появилось поле `status` из **закрытого списка**:

| `status` | Что означает | Обязательное поле |
|---|---|---|
| `shipped` | операции возможности есть в сборке | — |
| `declared` | объявлено как запланированное | `planned`: одной строкой, что именно не написано |

Опечатка в статусе, `declared` без `planned` и `shipped` с `planned` —
**отказ проверки данных** (`edition.baseline_problems`), а не «неизвестное
значение, считается объявленным». Иначе `shippd` тихо означал бы что угодно.

Статус не отменяет проверку состава: возможность попадает в список действующих,
только если ВСЕ её операции найдены в сборке. Поэтому `declared` видна в
`missing` с причиной, в которой назван статус, а не только издание.

## 2. Возможности платных изданий

| Возможность | Издание | Статус | Что сделано | Что осталось |
|---|---|---|---|---|
| `doc-graph` | pro | `shipped` | `src/ragraf/docgraph_extract.py`, `src/ragraf/docgraph_ops.py`, `src/ragraf/duallevel.py`, `src/ragraf/themes.py`: проход извлечения фактов из документов через LLM и пять операций чтения — `entity_neighbors` (соседи сущности, `depth` 1..3), `doc_relations` (связи документов через общие сущности), `doc_search_levels` (локальные факты и глобальный уровень со связями `via_chunk`/`via_entities`), `themes` (кластеры с адресами участников и сводкой по цитатам) и `global_overview` (карта графа). У каждого факта в ответе адрес `path:line`, у пары документов — адреса с обеих сторон; факт без адреса отбрасывается и считается в `rejected_no_citation`, сводка без цитат не выдаётся. Темы строятся детерминированно и без модели (`theme_id` = seed + отсортированные участники). Гейт закрывает и чтение, и запуск прохода (`docgraph build`, `docgraph themes`, `index --doc-graph`). Проверки: `tests/test_docgraph_ops.py` (63 свойства), `tests/test_docgraph_extract.py` (31), `tests/test_docgraph_foundation.py` (72), `tests/test_docgraph_search.py` (81), `tests/test_docgraph_themes.py` (40) | — |
| `provenance` | pro | `shipped` | `src/ragraf/provenance.py`: редакция документа с интервалом действия (`valid_from` / `valid_to`), провенанс каждого утверждения (`stated` — написано в документе, `derived` — выведено), рёбра деривации факт → факт и транзитивный обход зависимых; операции `doc_asof` (редакция на дату), `dependents` (что опиралось на факт: глубина, `outside_cap`, разделение «пересчитать» и «решение человека») и `stale_cascade` (что пересчитать, если изменился набор входов: каскад по рёбрам факт → факт, пометки `apply` и их закрытие, автоматические пометки при индексации по `sha256` версии документа); инструменты `ragraf_doc_asof`, `ragraf_dependents`, `ragraf_stale_cascade`; проверка `tests/test_provenance.py` (66 свойств); подробности — [Каскад устаревания](STALE-CASCADE.md) | — |
| `quality-loop` | pro | `shipped` | `src/ragraf/quality.py`, `src/ragraf/quality_loop.py`, `src/ragraf/quality_cases.py`: набор проверок индекса, запись прогона в добавляющую таблицу `quality_run`, сравнение двух прогонов; операции `quality_suite`, `quality_diff`, `quality_prune` (прореживание журнала прогонов: сухой прогон по умолчанию, копия до удаления, подтверждение) и `quality_pair` (парный прогон по ФИКСИРОВАННЫМ кейсам: шаги, запрет обхода, пин ревизии, блокирующая находка `regressions`) и `quality_trace` (трасса подтверждённого сбоя: запись, список и повтор с вердиктом; пройденный кейс не пишется, «исправлено» заявляется только на той же ревизии); инструменты `ragraf_quality_suite`, `ragraf_quality_diff`, `ragraf_quality_prune`, `ragraf_quality_pair`, `ragraf_quality_trace`; проверки `tests/test_quality_loop.py`, `tests/test_quality_cases.py` и `tests/test_quality_traces.py`; подробности — [Кейсы поведения](QUALITY-CASES.md), [Трассы сбоев](QUALITY-TRACES.md) | — |
| `preflight` | pro | `shipped` | `src/ragraf/preflight.py`: цена и границы ДО индексации — осмотр каталога, который НИЧЕГО не создаёт (проверяется снимком каталога до и после): распределение по расширениям и число файлов, доля сгенерированного кода по маркерам в начале файла, найденные миграции, ожидаемое время разбора (замер на выборке тем же парсером, что у индексатора, погрешность — расхождение половин выборки), слепые зоны динамики по языкам (`call_user_func`, `$obj->$method`, `$this->{$name}()`, `getattr`, `eval`, `import_module`, `new Function`, reflection) с адресом `файл:строка`, готовность векторов и Joern, эффект исключений конфига; операция `preflight`, инструмент `ragraf_preflight`; проверка `tests/test_preflight.py` (34 свойства); подробности — [Подготовка корпуса](PREFLIGHT.md) | — |
| `shared-index` | pro | `shipped` | `src/ragraf/shared_index.py`: чтение индекса команды по сети — `serve` отдаёт операции чтения по допуску, `query` возвращает тот же конверт, что локальный фасад, с честной свежестью; запись по сети не публикуется (граница этапа); операции `shared_index_status`, `shared_index_publish`, `shared_index_query`; проверка `tests/test_shared_index.py` (69 свойств) | — |
| `secret-broker` | pro | `shipped` | `src/ragraf/broker.py`: брокер секретов — аренда со сроком (`broker_max_ttl_minutes`), распорядитель (выдать другому агенту может автор записи или администратор), причина в журнале доступа, одноразовое погашение, отказ `lease_stale` при смене значения, план смены и её выполнение; состояние аренд — `catalog/broker.json` (схема хранилища не меняется); операции `broker_issue`, `broker_rotate`, инструменты `ragraf_broker_issue`, `ragraf_broker_rotate`; проверка `tests/test_broker.py` (44 свойства) | — |
| `doc-ocr` | pro | `shipped` | `src/ragraf/docread/ocr.py`: распознавание текста на изображениях локальным движком (tesseract / docling / ocrmypdf — проверка `shutil.which` или типовые каталоги установки, облачных вызовов нет); операция `doc_ocr`, инструмент `ragraf_doc_ocr`; проверки `tests/test_doc_layer_archive.py` (38 свойств) и `tests/test_doc_layer_mass.py` (43). Состояния названы раздельно: `disabled` (настройка `documents_ocr_enabled`), `missing_engine`, `missing_language`, `ready`. Замер 29.10.2026: движок tesseract 5.4.0 ставится winget без прав администратора и находится вне PATH, но языковых пакетов в поставке только `eng` — русский скан распознаётся в латинскую абракадабру (2029 символов мусора), поэтому по умолчанию возможность выключена, а при отсутствии языка состояние `missing_language` с указанием, какой пакет поставить | — |
| `exclude-management` | pro | `shipped` | `src/ragraf/excludes.py`: профиль «шумных» каталогов (`temp`, `tmp`, `cache`, `logs`) управляется настройками `exclude_noisy_enabled` / `exclude_noisy_dirs`; операция `excludes` считает эффект тем же сканером, что и индексация, и ОТКАЗЫВАЕТ, если из индекса выпадают файлы кода; проверка `tests/test_exclude_settings.py` (36 свойств) | — |
| `memory-facts` | pro | `shipped` | `src/ragraf/facts.py`: память фактов — ключ `namespace+subject+predicate` (частичный уникальный индекс, один активный факт на ключ), версия с историей замещений в `fact_history`, срок жизни, который СКРЫВАЕТ, но не удаляет (истечение — сравнение с `now`, а не `DELETE`), мягкое удаление с надгробием и причиной в журнале заметок; сверка значения со значениями хранилища секретов — `src/ragraf/secretscan.py` (Community: базовая безопасность не платная). Схема — в контрольном хранилище корпуса (`fact`, `fact_history`), поэтому запись факта не двигает контрольную сумму корпуса. Операции `fact_store`, `fact_recall`, `fact_replace`, `fact_forget`, `fact_history`; инструменты `ragraf_fact_*`; проверка `tests/test_facts.py` (37 свойств) | — |
| `skills-catalog` | pro | `shipped` | `src/ragraf/skills_catalog.py`: каталог навыков корпуса (`<root>/docs/skills/<имя>/SKILL.md`) — что есть, размер тела и остаток бюджета инструкций ДО чтения; тело постранично (`offset`/`limit`, `sha256`, `next_offset=0` в конце); файл `reference/<имя>.md` по имени. Имя — слаг, путь — `resolve()` плюс `relative_to`, кэша между вызовами нет (правка видна сразу). Сами тексты навыка остаются в Community: платна служба. Операции `skill_catalog`, `skill_load`, `skill_reference`; инструменты `ragraf_skill_*`; проверка `tests/test_skills_catalog.py` (32 свойства) | — |
| `skill-exchange` | pro | `shipped` | `src/ragraf/skillx.py`, `src/ragraf/harnesses.py`, `src/ragraf/skillhttp.py`: обмен навыками между харнессами — бандл с манифестом каждого файла (`sha256` + размер) и отпечатком содержимого, план импорта (форма агента по схеме целевой сборки: V1 `agent` / V2 `agents`), правка только объявленных ключей (`skills`, `instructions`) с резервной копией и откатом по `operation_id`, сверка бандла и HTTP-каталог (opencode `index.json` и agent-skills well-known). Операции `skill_export`, `skill_import`, `skill_verify`; инструменты `ragraf_skill_*`; проверки `tests/test_skill_exchange.py`, `tests/test_skill_http.py` | — |
| `skill-attestation` | enterprise | `shipped` | подпись бандла Ed25519 (`src/ragraf/signing.py`, ключ `catalog/audit-signing.key` вне поставки): подпись ложится в манифест, `skill_verify` различает «не подписан», «сходится», «не сходится», при отсутствии ключа — отказ `signing_unavailable`. Операция `skill_sign`; инструмент `ragraf_skill_sign`; проверка `tests/test_skill_sign.py` | — |
| `invariant-pin` | pro | `shipped` | `src/ragraf/invariants.py`: инварианты как факты первого класса — утверждение, машинная проба и адрес происхождения `путь:строка`, который обязан существовать в корпусе. Набор append-only: строка `invariant` не правится и не удаляется (триггеры базы), а второе событие на тот же ключ — отказ. Снятие — ДВЕ части: `release` (ограничение убрано из системы, названы причина и место) и затем `unpin`; второй без первого отвергается, как и `unpin` при ЖИВОМ ограничении (проба исполняется сейчас); если вердикта нет (устаревший индекс, проба `manual`) — отказ, а не «сняли на всякий случай». `retire` — отдельный факт «это не было инвариантом»: запись остаётся в журнале. Проверка `invariant_verify` читает ВЕСЬ набор по текущему состоянию (символ, связь с проверкой направления, контрольная сумма, объявленный скрипт, честное `manual`), списка изменённых файлов у неё нет; вердикты `hold` / `partial` / `broken` / `empty`; два прогона на неизменённом состоянии дают один `digest`. Мутация `invariant_mutation` объявляет область, снимает её копию в `.ragraf/mutations/`, а на нарушении возвращает ВСЮ область (а не чинит место), называя файлы, изменённые вне области. Операции `invariant_pin`, `invariant_release`, `invariant_unpin`, `invariant_list`, `invariant_verify`, `invariant_mutation`; инструменты `ragraf_invariant_*`; проверка `tests/test_invariants.py` (61 свойство); подробности — [Инварианты](INVARIANTS.md) | — |
| `contract-pin` | enterprise | `shipped` | `src/ragraf/pin.py` и `src/ragraf/contract_diff.py`: пиннинг двух контрактов — операций (имя, параметры с умолчаниями, ключи ответа) и инструментов MCP (схема входа, пометки безопасности): канонический хеш из `surface`, подтверждение человеком (`contract_pin_approve`, `kind` = op/tool/all), наблюдение на каждом вызове (`observed_hash` для операций, запись в журнал для инструментов) и события в `control.sqlite`: `pin_mismatch` (оба хеша и возраст пина) и `pin_break` (первый неуспешный вызов после расхождения, со ссылкой на него); состояние набора — `contract_pin_status` (`none`/`agreed`/`partial`/`diverged`, оно же решает ворота выпуска), сводка изменений между выпусками — `contract_diff`, проба поведения (ответ вызывается и сравнивается без изменчивых полей) — `contract_pin_sample`; инструменты `ragraf_contract_pin_status`, `ragraf_contract_pin_approve`, `ragraf_contract_pin_history`, `ragraf_contract_pin_sample`, `ragraf_contract_diff`; проверка `tests/test_contract_pin.py` (173 проверки); выпуск одной командой — `tools/release/release.py` (сборка → ворота → подтверждение пинов → отчёт; имя подтверждающего обязательно), разрешённые поимённо поломки — `--allow-breaking` с причиной `--break-reason`; подробности — [Пиннинг подписи](CONTRACT-PIN.md) | — |
| `sso` | enterprise | `shipped` | `src/ragraf/sso.py`: OIDC authorization code + PKCE, роли только из групп отображения | SAML — отказ с причиной |
| `siem-export` | enterprise | `shipped` | `src/ragraf/siem.py`: syslog/HTTP, курсор доставки, только метаданные | — |
| `offline-license` | enterprise | `shipped` | `src/ragraf/license_offline.py`: заявка, выпуск, приёмка по подписи и отпечатку установки, перенос | — |
| `attestation` | enterprise | `shipped` | `src/ragraf/attest.py`: подписанный набор, проверка пересчётом хэшей из файлов | — |
| `contract-drift` | enterprise | `shipped` | `src/ragraf/contracts.py` и `src/ragraf/anchors.py`: сверка замысла и кода по FQN — внешний YAML-манифест проекта (модули, зависимости, контракты с `bind`) и якоря в комментариях (`START_MODULE_CONTRACT`, `START_CONTRACT`, `MODULE_MAP`) против вычисленного графа; манифест главнее якоря, расхождение — находка `anchor_conflict` с двумя адресами; закрытый список видов дрейфа из 11 (`module_without_code`, `code_without_module`, `unbound_fqn`, `stale_crosslink`, `contract_violation`, `missing_verification`, `declared_edge_missing`, `computed_edge_unexpected`, `anchor_conflict`, `markup_malformed`, `map_mismatch`); у каждого code-side расхождения адрес `файл:строка`; операции `contract_drift` (параметр `source`: `manifest` по умолчанию, `anchors`, `both`), инструмент `ragraf_contract_drift`; проверки `tests/test_contracts.py` (44 свойства) и `tests/test_contracts_anchors.py` (35 свойств), замер выгоды `tools/measure_contract_drift.py`; подробности — [Якоря замысла](CONTRACT-ANCHORS.md) | — |
| `bench-harness` | enterprise | `shipped` | `src/ragraf/bench.py`: оценочный прогон — размеченный набор вопросов (`bench/eval.yaml`, закрытая схема: `definition`, `callpath`, `feature`, `passage`) против индекса текущей ревизии через операции чтения фасада; вердикты без модели: попадание файла, узла и строки определения, доля эталонных вызывателей, найденных доказанными рёбрами (связи по имени — отдельная мера), охват файлов-целей, достаточность контекста; `unknown` при отказе операции в знаменатель не входит, уехавший эталон виден как `truth=drift`; операция `bench_run`, инструмент `ragraf_bench_run`; проверка `tests/test_bench_harness.py` (30 свойств) | — |
| `embedding-drift` | enterprise | `shipped` | `src/ragraf/embeddrift.py`: проба дрейфа индекса и сборки эмбеддера — детерминированная выборка чанков активной ревизии (`sample` 1..200, `seed`), пересчёт текущей моделью и косинус против сохранённого вектора; вердикт `ok`/`drift`/`empty`/`unavailable`, минимум и среднее косинуса; паспорт сборки (модель, `model_version`, SHA-256 артефакта, pooling, окно, backend) в `control.sqlite.meta`; `embedding.vector_state` (`ok`/`degraded`/`stale`/`unknown`) в `index_status`; `vec_embed_text` хранит реально кодированный текст (`semkey.embedding_key`), прежний индекс без неё пропускает символы, а не даёт ложный дрейф; длинный запрос назван в `limits`; операция `embedding_drift`, инструмент `ragraf_embedding_drift`; проверка `tests/test_embedding_drift.py` (33 свойства); подробности — [Дрейф эмбеддера](EMBEDDING-DRIFT.md) | — |
| `gguf-embedder` | enterprise | `shipped` | `src/ragraf/ggufmanifest.py` + `src/ragraf/ggufembed.py`: контракт и бэкенд GGUF/llama.cpp эмбеддера — закрытая схема манифеста (`ragraf.gguf-embedder-manifest/1`: `gguf_sha256`, `projection_sha256`, `llama_build`, `tokenizer`, `special_tokens`, `role_labels` [Q]/[D], `pooling_query`/`pooling_doc`, `projection`, `window`, `dim`, `quant`), `validate()`, `fingerprint()`, `compatible()`/`refusal()`, проверка артефакта `read_gguf_info()`/`verify_artifact()`, бэкенд `GGUFBackend` через llama-cpp-python (нормированные векторы, усечение входа по окну, общий `Llama` на процесс), манифест по конфигурации и `effective_model_name` с отпечатком, настройки `gguf_enabled`/`gguf_model_path`/`gguf_pooling`/`gguf_role_prefixes`/`gguf_projection`/`gguf_projection_path`/`gguf_llama_build`/`gguf_n_threads`/`gguf_n_gpu_layers` (секция `embedding` и панель администратора), запись в `vec_meta`/`control.sqlite.meta`, статус, дрейф, паритет бэкендов; операция `embedder_manifest`, инструмент `ragraf_embedder_manifest`; проверки `tests/test_gguf_embedder_manifest.py` (83 свойства) и `tests/test_gguf_embedder.py` (88 свойств); подробности — [GGUF-эмбеддер](GGUF-EMBEDDER.md) | — |
| `embedding-contract` | enterprise | `shipped` | `src/ragraf/embedcontract.py`: контракт вывода эмбеддера на контрольном наборе — `dimension`, `normalization` (норма 0.99..1.01), `determinism` (cos двух вызовов ≥ 0.999999), `role_labels` ([Q]/[D] как текст; контракт — не добавлять метки), `window` (длинный текст и обрезка до 4000 символов); эталон (векторы + sha256) в `control.sqlite.meta`, `check` сверяет `ok`/`changed`/`no_baseline`, `record` перезаписывает; операция `embedding_contract`, инструмент `ragraf_embedding_contract`; проверка `tests/test_embedding_contract.py` (18 свойств); подробности — [Контракт вывода эмбеддера](EMBEDDING-CONTRACT.md) | — |
| `community-hierarchy` | enterprise | `shipped` | `src/ragraf/communities.py`: иерархия сообществ корпуса — режим `paths` (группа = каталог, уровень = число отрезанных сегментов пути) и режим `graph` (детерминированное распространение меток по связям файлов, отказ при числе доказанных межфайловых рёбер ниже порога); отчёт сообщества: файлы, внутренние/внешние рёбра с разделением `proven`/`derived`, сцепление, центральный файл, findings, детерминированная сводка и отчёт моделью по запросу; операция `communities`, инструмент `ragraf_communities`; проверка `tests/test_communities.py` (24 свойства) | — |
| `visual-evidence` | enterprise | `shipped` | `src/ragraf/docvisual.py`: визуальное доказательство документа — PNG-кроп по адресу документного слоя: страница PDF (PyMuPDF; с `quote` — вокруг найденной цитаты), лист Excel с диапазоном (раскладка Pillow по значениям openpyxl, границы ячеек записаны рендером), слайд и таблица PowerPoint (геометрия фигур), таблица DOCX сеткой, изображение; кроп в `.ragraf/crops/` (вне корпуса), ключ детерминирован; операция `doc_crop`, инструмент `ragraf_doc_crop`; проверка `tests/test_visual_crop.py` (77 свойств) | — |
| `answer-generation` | enterprise | `shipped` | `src/ragraf/generate.py`: ответ по найденному контексту — вопрос → поиск → пассажи с адресами `путь:строка` → модель отвечает только по ним → каждая ссылка сверяется с диапазоном строк пассажа; ответ без ссылок отвергается (`no_citations`), адрес вне выдачи — `invented_citation` со списком, явное «в пассажах этого нет» — законный ответ; без модели — код причины; операции `answer`, `answer_rubric` и `answer_validator_regressions`, инструменты `ragraf_answer`, `ragraf_answer_rubric`, `ragraf_answer_validator_regressions`; проверка `tests/test_generate.py` (78 свойств) | — |
| `recheck-source` | enterprise | `shipped` | `src/ragraf/recheck.py`: recheck перед записью — sha256 живого файла против `file.sha256` активной ревизии, заявки `путь:строка|иголка` по живому тексту; stale → `stale_source`, `verified` только при всех fresh/ok; операция `recheck`, инструмент `ragraf_recheck`; проверка `tests/test_recheck.py` (20 свойств) | — |
| `graph-coverage` | enterprise | `shipped` | `src/ragraf/graph_coverage.py`: покрытие графа кода числом — извлечённые сущности, внешние заглушки, рёбра вызова всего/разрешено/внешние/отсутствующий узел, доля разрешённых, имена без определения; поле `coverage` в `callers`, `callees`, `impact` (и `known=false` с причиной); операция `graph_coverage`, инструмент `ragraf_graph_coverage`; проверка `tests/test_graph_coverage.py` (19 свойств) | — |
| `graph-ranking` | enterprise | `shipped` | `src/ragraf/graph_rank.py`: PageRank и персональный PageRank (PPR) по графу кода — без семян классический PageRank, с `seeds` — PPR от названных символов, `reverse` разворачивает направление, движки torch/python с названным backend, топ только по символам с путём; операция `ranking`, инструмент `ragraf_ranking`; проверка `tests/test_graph_rank.py` (19 свойств) | — |
| `query-router` | enterprise | `shipped` | `src/ragraf/routing.py`: маршрут вопроса до вызова — детерминированные правила дают режим (`naive`/`local`/`global`/`hybrid`), ключи двух уровней (идентификаторы/литералы и понятия) и план из реальных операций фасада с причинами; маршрут не выполняет операции, каждая операция плана проверяется; операция `route_question`, инструмент `ragraf_route_question`; проверка `tests/test_routing.py` (28 свойств) | — |

| `coordination-audit` | pro | `declared` | — | claims_admin, журнал takeover, reap --mark-only |

Итог по изданиям: <!-- surface:caps_claim -->у **enterprise** действуют **37 возможности**<!-- /surface:caps_claim --> (семь базовых
Community + `quality-loop` + `shared-index` + `secret-broker` + `exclude-management` + `doc-ocr` + `doc-graph` + `provenance` + `preflight` + `memory-facts` + `skills-catalog` + `invariant-pin` + `skill-exchange` + восемь enterprise).
<!-- surface:pro_claim -->У **pro** действуют **19**<!-- /surface:pro_claim --> (семь базовых + `quality-loop` + `shared-index` +
`secret-broker` + `exclude-management` + `doc-ocr` + `doc-graph` + `provenance` + `preflight` + `memory-facts` + `skills-catalog` + `invariant-pin` + `skill-exchange`), в `missing` — десять enterprise. Объявлены как запланированные (`declared`): `agent-coordination` (community, ядро есть, слой не написан) и `coordination-audit` (pro, не написано). `connectors` и `fleet` сняты из предмета уровней и названы
в разделе `roadmap` базовой линии с причиной и датой решения.

## 2.1. Порог важности: в Pro до 7/10 включительно

Указание владельца 30.11.2026: новые доработки делаются только для Pro и
Enterprise, и в Pro работают те, чья важность не выше **7 из 10**; в Enterprise
работают все. Код при этом один и тот же: различается только то, что открывает
активированная лицензия.

Правило живёт в ДАННЫХ, а не в условии кода:

* `src/ragraf/edition_baseline.json` — раздел `importance_policy` (`pro_max: 7`,
  `since`, текст правила и источник). Порог — коммерческое решение, поэтому его
  меняют правкой данных, а не пересборкой.
* У возможности может быть поле `importance` (целое 1..10). Оно необязательно:
  у возможностей, выпущенных до правила, важность не объявлена, и это не
  пробел в данных, а граница действия правила (новая доработка — да, история —
  без переоценки).
* `edition.baseline_problems` ОТКАЗЫВАЕТ в загрузке, если возможность с
  `importance > pro_max` объявлена в издании `pro`. Опечатка «9 в pro» иначе
  проявилась бы только в счёте покупателя.
* Отказ на Pro называет важность причиной: `importance_note` добавляет к тексту
  «важность 9/10 выше порога Pro (7/10)». Без этого отказ читался бы как
  «допишите лицензию», хотя дело не в подписи.

Порядок для новой доработки: важность берётся из очереди идей (поле
`importance` карточки). `1..7` — возможность объявляется в `pro`, `8..10` — в
`enterprise`. Свойства проверены `tests/test_editions.py` (141 проверка, включая
три приманки: важность 9 в pro, важность 11, важность без объявленного порога)
и 27-й проверкой чекера.

## 2.2. Неполный состав сборки: одна отсутствующая операция не отменяет возможность

Замер 03.12.2026. Живой MCP-сервер RAGRAF (запущен 30.11.2026 01:44) отказывал
`search` с причиной «возможность «search» объявлена в издании community, но в
сборке нет её операций: grep». Операция `grep` появилась в коде позже запуска
процесса, а правило тогда было двоичным: нет ХОТЯ БЫ ОДНОЙ операции
возможности — возможности нет целиком. В результате отказывали десять
работавших операций той же возможности (`search`, `search_multi`, `symbol`,
`references`, `code`, `live_read`, `freshness`, `route`, `neighbors`,
`doc_search_levels`), а причина называла не ту операцию, которую вызывали.

Правило теперь разделяет два состояния, и это разные факты:

* **Нет ни одной операции возможности** — `missing`, как прежде: код, которого
  в сборке нет вовсе, работой не объявляется.
* **Нет части операций** — возможность ДЕЙСТВУЕТ для тех, что есть; отсутствующие
  названы поимённо в разделе `partial` (`absent_operations`), и в `notes`
  появляется строка «возможностей с неполным составом сборки: N».

Вызов отсутствующей операции получает отказ, который называет СВОЮ операцию и
обе возможные причины: процесс работает на коде старше диска (нужен перезапуск
сервера) либо операция объявлена и не написана. Выбор одной из двух — не дело
гейта: он не знает содержимого диска, и выдать догадку за факт здесь дороже,
чем назвать обе.

Свойства — девять проверок раздела 3a `tests/test_editions.py`: неполный
состав не отнимает возможность, отсутствующая операция отвергнута со своим
именем, причина не говорит «нет её операций», когда соседние есть, пустая
сборка возможности по-прежнему в `missing`, целая сборка не объявляет
неполных.

## 3. Решение 26.10.2026: брокер сделан, две возможности сняты

Судьба каждой возможности решается ОДНИМ из двух способов — либо код и
доказательство поведением, либо снятие с названной причиной. Третьего
(«объявлено и висит в `missing`») больше нет: обещание, которое нельзя ни
проверить, ни предъявить, — это долг перед покупателем, а не roadmap.

* `secret-broker` — **сделан**. Он опирался на готовый фундамент: хранилище с
  владельцем записи, сроком, правами и журналом с цепочкой хэшей. Не хватало
  ровно службы: аренда со сроком, распорядитель, одноразовое погашение, план
  смены. Всё это доказывается локально, поэтому и реализовано.
* `connectors` — **снято**. Коннектор требует отдельного контракта на каждый
  внешний вид: адрес, права, повторы, предел. Общая заглушка `connector_run`
  возвращала бы `ok=true`, ничего не запуская, — ровно тот класс ложного успеха,
  из-за которого в проекте действует правило «зелёная проверка, ничего не
  осмотревшая, — провал». Внешних систем, на которых поведение можно доказать,
  здесь нет.
* `fleet` — **снято**. Управлять нечем: парка зарегистрированных установок в
  этой сборке нет, и «применение настроек» применяло бы их к нулю машин,
  отчитываясь об успехе.

Снятое не удалено: `connectors` и `fleet` названы в разделе `roadmap` файла
`src/ragraf/edition_baseline.json` вместе с причиной, датой решения и
операциями, которые понадобятся при возврате. Раздел проверяется так же, как
`features`: имя не повторяется, причина названа, а возможность, попавшая сразу
в оба раздела, отвергается — у неё был бы два статуса.

## 4. Что делает контур качества

Пять проверок, закрытый список и фиксированный порядок (`quality.CHECK_IDS`):

| Проверка | Что измеряет | Когда `problem` |
|---|---|---|
| `chunks_over_budget` | чанки длиннее предела (8000 токенов, `chunk_map.tokens`) | есть хоть один: выдача размывается |
| `signature_truncated` | функции с обрезанной сигнатурой в `node.props` | есть хоть одна: контракт параметров недостижим |
| `vector_available` | доступность `sqlite-vec` и число векторов | никогда (`warn`): честная деградация, не дефект |
| `capability_honest` | рёбра с источником графа свойств кода при `capability=full` | `full` без таких рёбер — завышенный режим |
| `parse_partial` | доля файлов с `parse_status` `partial`/`failed` (промилле) | никогда (`warn` при доле выше 200‰) |

Три свойства — часть контракта, а не украшение:

1. **Детерминизм.** В измерении нет времени и длительностей, доли считаются
   целыми промилле, порядок задан списком. Два прогона на неизменённом индексе
   дают одинаковый `digest` (sha256 канонической записи). Замер 25.10.2026 на
   rev-0266: `0e1944a1e86a578f…` в обоих прогонах.
2. **В журнал — только числа.** Добавляющая таблица `quality_run` (существующие
   таблицы и нумерация ревизий не затрагиваются) хранит ревизию, режим, счётчики
   и JSON измерения: имена проверок, числа, причины словами. Ни строк кода, ни
   путей файлов, ни содержимого чанков — прогон качества не должен становиться
   вторым индексом. Автоматической ротации нет: удаление старых записей —
   отдельное решение владельца, а не побочный эффект.
3. **Сравнение не выносит вердикт через ревизию.** Если прогоны сделаны на
   разных ревизиях, ответ несёт `through_revision: true` и `verdict: null`:
   правка кода законно меняет числа, и называть это деградацией индекса значило
   бы обвинять индекс за работу программиста.

Чего контур НЕ делает: не проверяет конвенции проекта (BOM, доктрину, числа в
документах — это чекер `tools/Invoke-ProjectDoctrine.ps1`), не измеряет качество
ранжирования и полноту ответов (для этого нужны запросы пользователя, а не
индекс). Обе границы названы в поле `limits` каждого ответа.

## 5. Проверки

```powershell
python tools\ragraf.py edition                 # Community: 5 возможностей
python tests\test_editions.py                  # 141 свойство, включая статусы
python tests\test_quality_loop.py              # 158 свойств
python tests\test_broker.py                    # 44 свойства брокера секретов
python tests\test_offline_attest.py            # 78 свойств, enterprise = 20 возможностей
pwsh -NoLogo -NoProfile -NonInteractive -File tools\Invoke-ProjectDoctrine.ps1
```

Чекер — **33 проверки**: `Test-EditionLayer` (27-я) запускает оба набора —
изданий и контура качества — и отдельно требует, чтобы каждый осмотрел не меньше
своего порога свойств. Ноль осмотренных свойств при успехе — провал, а не PASS.
