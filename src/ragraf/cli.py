"""CLI RAGRAF: index · reindex · query · drift · status · drop · selftest.

Все команды возвращают машиночитаемый JSON (--json) или краткий текст.
Свободного языка запросов нет: набор операций фиксирован (ФТ-15).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import __version__, util
from .config import ConfigError, ProjectConfig
from .config import load as load_config

# Перечни значений параметров живут в фасаде: оболочка берёт их оттуда, чтобы
# перечень не разошёлся с проверкой (одно свойство — одна точка).
from .facade import OP_CHOICES, IndexNotBuilt

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
# Код 3 означает ОТКАЗ СЛОЯ, а не «ничего не найдено». Различие важно
# вызывающему: функция RAGRAF в SagaAI считает любой ненулевой код поломкой
# инструмента, поэтому «в индексе этого нет» отдаётся кодом 0 с found=false,
# а кодом 3 — только случай, когда операция не может быть выполнена вообще
# (например slice при недостроенном CPG). Иначе обычный пустой результат
# выглядел бы для агента как сломанный инструмент, и агент отказывался
# от RAGRAF вместо продолжения работы.
EXIT_UNAVAILABLE = 3
# Оставлено имя EXIT_NOT_FOUND как псевдоним: внешние вызовы могли
# ссылаться на него, но смысл теперь один — отказ слоя.
EXIT_NOT_FOUND = EXIT_UNAVAILABLE

OPS = [
    "search", "search_multi", "search_corpora", "corpora_map", "symbol", "references", "callers", "callees",
    # W6: исчерпывающий перебор по тексту индекса (`путь:строка:текст`).
    "grep",
    "impact", "slice",
    # Этап 8: доказательство у каждого ребра — отдельной операцией.
    "edge_evidence",
    "code", "repo_map", "schema", "table_usage", "routes", "index_status",
    "drift_report", "drift_ack", "live_read", "calibrate", "write_check", "usage",
    "freshness", "catalog", "policy_trace", "class_usage",
    # Маршрут к локальному индексу (G1): где лежит и что отвечает.
    "route",
    # Соседние контуры: готовая реализация того же стека в других корпусах.
    "neighbors",
    # Структура корпуса: копии, точки входа, мёртвый код (P1-2).
    "duplicates", "entrypoints", "dead_code",
    # Слой живых баз данных: структура, связи, примеры, сверки.
    "db_schema", "db_table", "db_relations", "db_sample", "db_drift", "db_cross",
    # Сверка замысла и кода по FQN (Enterprise): внешний YAML-манифест проекта
    # против вычисленного графа. Операция только читает манифест и индекс.
    "contract_drift",
    # P2: сравнение ревизий и память о решениях.
    "diff", "note", "notes",
    # Память фактов (уровень pro): версии, история замещений, срок жизни.
    "fact_store", "fact_recall", "fact_recall_many", "fact_replace", "fact_observe",
    "fact_forget", "fact_history", "fact_approve", "fact_reject",
    "fact_consolidate", "fact_neighbors",
    "fact_asof", "fact_timeline", "fact_supersede", "fact_contradictions",
    "fact_export", "fact_erase",
    "source_add", "source_import", "source_status",
    # Каталог навыков (уровень pro): что есть и что читать по требованию.
    "skill_catalog", "skill_load", "skill_reference",
    # Обмен навыками: источники и запись по SEP-2640 (community), бандл и
    # перенос в чужой харнесс (pro). Подпись бандла — enterprise.
    "skill_sources", "skill_entry", "skill_export", "skill_import", "skill_verify",
    # Подпись бандла — enterprise: у бандла появляется автор и проверяемая целостность.
    "skill_sign",
    # Управление списком исключений (уровень pro): что не считать в корпус.
    "excludes",
    # P3 (§3.2/§3.4): гейт использования индекса и отчёт по задаче.
    "gate", "task_stats", "task_set",
    # Внешний доступ (ПРОМТ-И7): единый вход и выгрузка журналов в SIEM.
    # Объявлены в данных слоя изданий (издание enterprise), поэтому на
    # Community отвечают отказом с причиной, а не отсутствуют.
    "sso_login", "sso_map_roles", "siem_export", "siem_test",
    # Закрытый контур (ПРОМТ-И8): офлайн-лицензия и аттестация поставки.
    "license_offline", "attest_bundle",
    # Контур качества (ПРОМТ-И9): набор проверок индекса и разбор прогонов.
    # Прореживание журнала (ПРОМТ-И10) — там же: это тот же контур и тот же
    # журнал, у него нет отдельной возможности издания.
    "quality_suite", "quality_diff", "quality_prune",
    # Подготовка корпуса к индексации (X5): осмотр ДО создания индекса.
    "preflight",
    # Пиннинг подписи операций (X6): состояние пинов и подтверждение человеком.
    # Сводка изменений между выпусками (X10) — та же возможность.
    "contract_pin_status", "contract_pin_approve", "contract_pin_history",
    "contract_pin_sample", "contract_diff",
    # Парный прогон по фиксированным кейсам (X4, блоки 4+7): та же возможность
    # `quality-loop`, отдельная операция — чтобы вердикт по кейсам не смешивался
    # с `quality_diff`, который между ревизиями вердикт не выносит.
    "quality_pair",
    # Оценочный прогон (идея graphrag-bench-harness, важность 10): размеченный
    # набор вопросов против индекса, вердикты без модели. Возможность
    # `bench-harness` объявлена в издании enterprise, поэтому на Community
    # отвечает отказом с названием издания.
    "bench_run",
    # Иерархия сообществ (идея hierarchical-communities, важность 10): подсистемы
    # по раскладке или по связям файлов, отчёты без модели. Возможность
    # `community-hierarchy` объявлена в enterprise.
    "communities",
    # Ответ модели по найденному контексту (идея generation-layer): цитаты
    # сверяются с выдачей. Возможность `answer-generation` — enterprise.
    "answer",
    # Оценка ответа по рубрике (идея answer-quality-bench): поведение, факты,
    # цитаты, отказы. Возможность `answer-generation` — enterprise.
    "answer_rubric",
    # Валидатор ответа включён/выключен на одних генерациях (идея
    # answer-validator-regressions): цена faithfulness-гейта числом.
    "answer_validator_regressions",
    # Покрытие графа кода (идея graph-coverage-report): предел доказательства
    # числом в ответе callers/callees/impact и отдельной операцией.
    "graph_coverage",
    # Дрейф индекса и сборки эмбеддера (идея embedding-drift-probe, важность 9):
    # случайная выборка чанков, пересчёт текущей моделью, минимальный косинус,
    # паспорт сборки (SHA-256 артефакта, pooling, окно, backend). Возможность
    # `embedding-drift` объявлена в издании enterprise.
    "embedding_drift",
    # Контракт GGUF/llama.cpp эмбеддера (идея gguf-embedder-manifest, важность 9):
    # манифест артефакта (SHA-256 GGUF и projection, сборка, токенизатор,
    # роль-метки, pooling, окно, dim, квант) и отказ смешивать разные сборки.
    # Возможность `gguf-embedder` объявлена в издании enterprise.
    "embedder_manifest",
    # Контракт вывода эмбеддера (идея embedding-pooling-contract, важность 8):
    # pooling/роль-метки/окно/нормализация/эталон контрольного набора.
    # Возможность `embedding-contract` объявлена в издании enterprise.
    "embedding_contract",
    # PageRank и персональный PageRank по графу кода (идея graph-ranking-ppr):
    # с чего начать чтение от названных символов. Возможность enterprise.
    "ranking",
    # Маршрут вопроса (идея query-modes-router): режим, ключи и план операций.
    # Возможность `query-router` — enterprise.
    "route_question",
    # Recheck перед записью (идея recheck-against-source): живой файл против
    # активной ревизии. Возможность `recheck-source` — enterprise.
    "recheck",
    # Трасса подтверждённого сбоя (X7): запись, список и повтор с вердиктом.
    # Возможность `quality-loop` (Pro): журнал сбоев — часть контура.
    "quality_trace",
    # Документный слой (этап «документы», фаза A): адрес, структура, статус.
    "doc_search", "doc_get", "doc_status", "doc_validate", "doc_ocr",
    # Визуальное доказательство (идея visual-evidence-crop): кроп страницы PDF,
    # листа Excel с диапазоном, слайда и таблицы. Возможность `visual-evidence`
    # объявлена в издании enterprise, поэтому на других — отказ с причиной.
    "doc_crop",
    # Провенанс документов и выводов (X1): редакция на дату и зависимые факты.
    # Обе объявлены возможностью `provenance` (издание Pro), поэтому на Community
    # отвечают отказом с названием издания, а не отсутствуют.
    "doc_asof", "dependents",
    # Каскад устаревания (X7): что пересчитать, если изменился набор
    # входов. Возможность `provenance` (Pro): отчёт и пометки идут парой.
    "stale_cascade",
    # Документный граф (этап 3 плана «Агентские интеграции»): две операции
    # чтения. Обе объявлены возможностью `doc-graph` (издание Pro), поэтому на
    # Community отвечают отказом с причиной, а не отсутствуют: «не положено» и
    # «не написано» — разные ответы.
    "entity_neighbors", "doc_relations",
    # Карточка сущности (community, возможость `graph`): одним ответом вид,
    # владелец, базы, члены, наследники, вызовы и обращения к полям. Замер
    # 30.11.2026: тот же ответ собирался шестью вызовами.
    "entity_card",
    # Dual-level поиск (этап 4): два уровня одним ответом. Операция объявлена
    # возможностью `search` (community) — локальный уровень бесплатен, а
    # глобальный закрыт возможностью `doc-graph` ВНУТРИ операции.
    "doc_search_levels",
    # Этап 5: темы и карта документного графа. Обе — возможности `doc-graph`
    # (издание pro): темы строятся по слою, карта считает его состав.
    "themes", "global_overview",
    # Инварианты (уровень pro, этап 30): append-only набор ограничений с
    # происхождением, две части снятия, перепроверка ВСЕГО набора по состоянию и
    # откат всей мутации при нарушении. Списка изменённых файлов у проверки нет.
    "invariant_pin", "invariant_release", "invariant_unpin",
    "invariant_list", "invariant_verify", "invariant_mutation",
]

# Операции, которые в релизе 1 требуют слоя, добавляемого в M2/M3.
OP_REQUIRES_CPG = {"slice"}

# Значения --mode зависят от операции: у одних это режим обхода графа
# (hard/full), у других — вид обращений к таблице (all/read/write) или вид
# расхождения классов оформления (all/missing/unused). Один общий choices
# отвергал верные команды до запуска: `table_usage --mode write` и
# `class_usage --mode missing` из инструкции проекта падали с кодом 2.
MODE_CHOICES: dict[str, tuple[str, ...]] = {
    "impact": ("full", "hard", "all"),
    # Этап 4: режим поиска. `auto` — прежнее поведение (лексика+вектор), `code` —
    # только материал кода, `docs`/`themes` — dual-level (уровень «тема»).
    "search": ("auto", "code", "docs", "themes"),
    # Уровни поиска: `local` — чанки с адресами, `global` — сущности и связи
    # документного графа, `both` — оба уровня со связями между ними.
    "doc_search_levels": ("local", "global", "both"),
    "table_usage": ("all", "read", "write"),
    "class_usage": ("all", "missing", "unused"),
    "license_offline": ("request", "issue", "accept", "transfer"),
}
# Операции без своего набора (search, symbol, callers, ...) принимают только
# значение по умолчанию: режим у них не меняет смысл ответа.
MODE_DEFAULT_BY_OP: dict[str, str] = {
    "impact": "full",
    "search": "auto",
    "doc_search_levels": "both",
    "table_usage": "all",
    "class_usage": "all",
    "license_offline": "accept",
}
MODE_DEFAULT_ANY = "full"
# Для argparse: объединение всех значений, чтобы верная команда не
# отклонялась до запуска. Точная проверка по операции — в resolve_mode.
MODE_ALL = tuple(dict.fromkeys(
    (MODE_DEFAULT_ANY,) + tuple(v for c in MODE_CHOICES.values() for v in c)
    # Режимы иерархии сообществ: тот же аргумент, другое понятие; проверка
    # по операции — в ветке вызова, а не в argparse.
    + ("paths", "graph")
))


def resolve_mode(op: str, mode: str | None) -> str:
    """Значение --mode для конкретной операции.

    Нужно потому, что одно имя аргумента обслуживает три разных понятия.
    Если значение не задано — берётся значение по умолчанию для операции;
    если задано значение чужого набора — ошибка использования, а не молчаливая
    подстановка (иначе агент получил бы ответ не на свой вопрос).
    """
    allowed = MODE_CHOICES.get(op)
    if allowed is None:
        if mode in (None, MODE_DEFAULT_ANY):
            return MODE_DEFAULT_ANY
        raise ValueError(
            f"операция {op} не принимает --mode; допустимо только "
            f"{MODE_DEFAULT_ANY!r}, получено {mode!r}"
        )
    if mode is None:
        return MODE_DEFAULT_BY_OP.get(op, MODE_DEFAULT_ANY)
    if mode not in allowed:
        raise ValueError(
            f"операция {op} принимает --mode из {', '.join(allowed)}; "
            f"получено {mode!r}"
        )
    return mode


_PROGRESS_FLAGS = {True: "идёт", False: "последний прогон"}


def _index_status_line(res: dict) -> str:
    """Строка прогресса переиндексации для `status` (пустая, если прогресса нет).

    Вынесена отдельной функцией ради проверки: агент читает ЭТУ строку, и
    `tests/test_index_progress.py` сверяет её форму (стадия, файлы, процент,
    остаток), а не наличие слов в коде.
    """
    prog = (res or {}).get("progress") or {}
    if not prog:
        return ""
    parts = [f"  {_PROGRESS_FLAGS.get(bool(prog.get('live')), 'прогон')}: {prog.get('stage')}"]
    if prog.get("files_total"):
        parts.append(f"{prog.get('files_done')}/{prog.get('files_total')} файлов")
    if prog.get("percent") is not None:
        parts.append(f"{prog.get('percent')}%")
    elif prog.get("note"):
        # Стадия без шага по файлам (CPG): процента нет и он не выдумывается —
        # показывается причина.
        parts.append(f"({prog.get('note')})")
    if prog.get("eta_sec") is not None and prog.get("live"):
        parts.append(f"осталось ~{int(prog.get('eta_sec'))} с")
    if prog.get("finished"):
        parts.append(f"завершён за {prog.get('elapsed_sec')} с")
    return " ".join(parts)


#: Режим `--brief`, выставленный в main(): применяется к КАЖДОМУ ответу,
#: который печатается через `_print`. Глобальная переменная, а не параметр,
#: потому что точек печати полтора десятка, и забыть одну — значит обещать
#: режим, которого местами нет (это уже было с `--json`).
_BRIEF = False


def _print(data, as_json: bool) -> None:
    if _BRIEF and isinstance(data, dict):
        # Импорт здесь: cli грузится на каждом вызове, а краткий вид нужен
        # только при флаге. Ошибка импорта не имеет права менять ответ.
        try:
            from .brief import brief_view

            data = brief_view(data)
        except Exception:  # noqa: BLE001 — краткий вид не обязателен
            pass
    if as_json:
        print(util.dumps(data, indent=2))
        return
    if isinstance(data, dict):
        _print_human(data)
    else:
        print(data)


def _print_human(data: dict) -> None:
    op = data.get("op")
    print(f"[{op}] rev={data.get('index_rev')} capability={data.get('capability')} "
          f"provenance={data.get('provenance')} found={data.get('found')}")
    if data.get("error"):
        print(f"  ОШИБКА: {data['error']}")
    drift = data.get("drift") or {}
    if drift.get("entries"):
        print(f"  drift: файлов={drift.get('files')} символов={drift.get('symbols')} "
              f"записей={drift.get('entries')}")
    if data.get("stale") and data.get("stale_reason"):
        print(f"  ! ИНДЕКС УСТАРЕЛ: {data['stale_reason']}")
    for w in data.get("stale_warnings") or []:
        print(f"  ! устарело: {w.get('path')} ({w.get('reason')}) → {w.get('suggest')}")
    for lim in data.get("limits") or []:
        print(f"  · ограничение: {lim}")

    res = data.get("result")
    if res is None:
        return
    # Режим `answer=true` (P2-2): результат — готовый текст ответа и ссылки, а не
    # список структурных полей. Печатается как есть — это и есть ответ человеку.
    # Без этой ветви `res[:20]` падал с `KeyError: slice(None, 20, None)`, потому
    # что словарь срезом не режется (измерено 14.10.2026 на `search --answer`).
    if isinstance(res, dict) and "answer" in res:
        print()
        print(res["answer"])
        return
    # Отчёт по задаче — тоже готовый текст, а не структурный результат.
    if isinstance(res, dict) and res.get("markdown") and op == "task_stats":
        print()
        print(res["markdown"])
        return
    # Сверка замысла и кода по FQN: готовый текст отчёта с адресами находок.
    # Текст строит модуль возможности (contracts.render), а не CLI: второй
    # редактор отчёта разошёлся бы с машинным ответом.
    if op == "contract_drift" and isinstance(res, dict) and res.get("report"):
        print()
        print(res["report"])
        return
    if op == "index_status":
        r = res.get("rev") or {}
        print(f"  проект: {res.get('project')}  корень: {res.get('root')}")
        print(f"  создана: {r.get('created_at')}  состояние: {r.get('state')}  "
              f"CPG: {'да' if r.get('joern_used') else 'нет'}")
        print(f"  файлов={r.get('file_count')} узлов={r.get('node_count')} рёбер={r.get('edge_count')}")
        # Прогресс — строкой сразу после размеров: агент, опрашивающий status
        # во время переиндексации, должен видеть, что процесс идёт и сколько
        # осталось, а не только «ревизия не готова».
        line = _index_status_line(res)
        if line:
            print(line)
        print(f"  вектор: {'доступен' if res.get('vector_available') else 'НЕДОСТУПЕН'} "
              f"({res.get('embedding_model')})")
        cov = res.get("coverage") or {}
        interesting = ["files_ok", "files_partial", "files_failed", "edges_stated", "edges_derived",
                       "symbols", "chunks", "secrets_skipped"]
        print("  покрытие: " + " ".join(f"{k}={int(cov[k])}" for k in interesting if k in cov))
        # capability-degraded-reason: почему CPG не собиралась / покрытие понизилось
        # — строка рядом со статусом, а не только в сыром JSON.
        cpg_state = res.get("cpg") or {}
        if cpg_state.get("disabled_reason"):
            print(f"  CPG: режим {cpg_state.get('mode') or '—'} "
                  f"(инициатор {cpg_state.get('initiator') or '—'}): "
                  f"{cpg_state.get('disabled_reason')}")
        if cpg_state.get("downgrade_reason"):
            print(f"  CPG: {cpg_state.get('downgrade_reason')}")
        # revision-counters-single-source: сверка счётчиков ревизии названа
        # рядом со статусом: один источник — таблицы graph.sqlite.
        _cc = res.get("counter_check") or {}
        if _cc:
            if _cc.get("ok"):
                print("  счётчики: сходятся (coverage, edge_kinds, rev_history, "
                      "таблицы) — источник: таблицы graph.sqlite")
            else:
                print("  ВНИМАНИЕ: счётчики ревизии расходятся: "
                      + "; ".join(str(pp) for pp in (_cc.get("problems") or [])[:3]))
        # Доказательность графа (этап 8): виды рёбер и доля эвристики. Ранее
        # печаталось только `edges_stated`/`edges_derived`, и агент не мог отличить
        # 57 406 эвристических вызовов от 11 372 подтверждённых.
        ek = res.get("edge_kinds") or {}
        if ek:
            kinds = ek.get("kinds") or []
            top = ", ".join(f"{k['kind']}={k['count']} "
                            f"({k['share'] * 100:.1f} %)" for k in kinds[:4])
            print(f"  рёбра по видам: {top}")
            print(f"  эвристика: {ek.get('heuristic_count')} из {ek.get('total')} "
                  f"({(ek.get('heuristic_share') or 0) * 100:.1f} %) при бюджете "
                  f"{ek.get('budget_percent')} % — "
                  f"{'ВЫШЕ БЮДЖЕТА' if ek.get('budget_exceeded') else 'в пределах бюджета'}")
            if ek.get("note"):
                print(f"  · доказательность: {ek['note']}")
            # Этап 8: виды ДОКАЗАТЕЛЬСТВА (а не виды рёбер). Числа берутся из
            # того же ответа, что и JSON, поэтому текстовый и машинный вывод
            # не могут разойтись.
            evd = ek.get("evidence") or {}
            if evd.get("kinds"):
                print("  доказательство рёбер: " + ", ".join(
                    f"{item['evidence_kind']}={item['count']}"
                    for item in evd["kinds"][:5]))
                print(f"  рёбра вызова: подтверждено CPG {evd.get('cpg_confirmed', 0)}, "
                      f"выведено {evd.get('derived_call_edges', 0)} из "
                      f"{evd.get('call_edges', 0)} "
                      f"({(evd.get('derived_share') or 0) * 100:.1f} %)")
        # Блок качества (ПРОМТ-И12). JSON и панель несли его с самого начала, а
        # текстовый вывод — нет: наблюдаемость предела журнала, сделанная на
        # этапе И11, до него не дошла, и `query index_status` печатал ревизию,
        # покрытие и стадии без единой строки о качестве. Печатается ТОЛЬКО
        # здесь: формат JSON не меняется, иначе сломались бы читатели, которые
        # разбирают ответ программно.
        quality = res.get("quality") or {}
        journal = quality.get("journal") or {}
        if journal:
            line = (f"  журнал прогонов: {journal.get('runs')} при пределе "
                    f"{journal.get('soft_limit')}")
            if journal.get("over_limit"):
                line += (f" — ВЫШЕ ПРЕДЕЛА на {journal.get('excess')}, "
                         f"quality_prune оставит {journal.get('keep_default')}")
            else:
                line += " — превышения нет"
            if journal.get("error"):
                line += f"  (журнал не прочитан: {journal['error']})"
            print(line)
        chunks = quality.get("chunks") or {}
        if chunks and not chunks.get("error"):
            print(f"  чанки: {chunks.get('total')}  средний {chunks.get('avg_tokens')} токенов"
                  f"  максимум {chunks.get('max_tokens')} при лимите {chunks.get('budget_tokens')}"
                  f"  сверх лимита {chunks.get('over_budget')}")
        elif chunks:
            print(f"  чанки: не прочитаны ({chunks['error']})")
        signatures = quality.get("signatures") or {}
        if signatures and not signatures.get("error"):
            print(f"  сигнатуры: функций {signatures.get('functions')}"
                  f"  обрезано {signatures.get('truncated')}")
        elif signatures:
            print(f"  сигнатуры: не прочитаны ({signatures['error']})")
        for problem in quality.get("problems") or []:
            print(f"  · качество: {problem}")
        # Хранилище (этап 9): объём, свободные страницы и хвосты ротации.
        storage = res.get("storage") or {}
        if storage:
            stores = storage.get("stores") or {}
            parts = []
            for label, data in stores.items():
                if data.get("missing"):
                    parts.append(f"{label}=НЕТ")
                else:
                    parts.append(f"{label}={data.get('mb')} МБ")
            verdict = "ВЫШЕ ПОРОГА" if storage.get("over_budget") else "в пределах"
            joined = ", ".join(parts)
            print(f"  хранилище: {storage.get('total_gb')} ГБ при пороге "
                  f"{storage.get('budget_gb')} ГБ — {verdict} ({joined})")
            if storage.get("orphan_revisions"):
                print(f"  · хвост ротации: {storage.get('orphan_document_rows')} строк "
                      f"документного слоя от {storage.get('orphan_revisions')} ревизий, "
                      f"которых нет в истории")
            if storage.get("note"):
                print(f"  · хранилище: {storage['note']}")
        for st in res.get("stages") or []:
            print(f"    {st['stage']:<8} {st['seconds']:>8.3f}s  items={st['items']}"
                  + (f"  {st['note']}" if st.get("note") else ""))
    elif op == "symbol":
        for r in res:
            print(f"  {r.get('kind')} {r.get('fqn')}  {r.get('path')}:{r.get('start_line')}-{r.get('end_line')}")
    elif op in ("callers", "callees"):
        print(f"  цель {res.get('target')} ({res.get('direction')}, глубина {res.get('depth')}): "
              f"stated={res.get('stated')} derived={res.get('derived')}")
        ev = res.get("evidence") or {}
        if ev.get("total"):
            print("  доказательство: " + ", ".join(
                f"{c['evidence_kind']}={c['count']}" for c in (ev.get("counts") or [])[:5])
                + f"; выведено {ev.get('derived', 0)} из {ev.get('total', 0)} "
                  f"({(ev.get('derived_share') or 0) * 100:.1f} %)")
        for it in (res.get("items") or [])[:15]:
            # Этап 8: знак «=» больше не означает «доказано»: ребро может быть
            # `stated`, но выведенным по имени. Поэтому вид назван явно.
            mark = "=" if it.get("evidence_kind") == "cpg_call" else "~"
            print(f"    {mark} [{it.get('level')}] {it.get('fqn')}  {it.get('path')}:{it.get('start_line')}"
                  f"  ({it.get('edge_kind')}, {it.get('evidence_kind')})")
    elif op == "entity_card":
        ident = res.get("identity") or {}
        print(f"  {ident.get('kind')} {ident.get('qname') or ident.get('name')}  "
              f"{ident.get('path')}:{ident.get('start_line')}-{ident.get('end_line')}")
        if ident.get("signature"):
            print(f"  подпись: {ident.get('signature')}")
        if ident.get("doc"):
            print(f"  описание: {str(ident.get('doc'))[:160]}")
        if ident.get("cf"):
            print("  поток: " + ", ".join(f"{k}={v}" for k, v in ident["cf"].items()))
        above = res.get("above") or {}
        if above.get("owner"):
            print(f"  владелец: {above['owner']}")
        for label, key in (("база", "bases"), ("переопределяет", "overrides")):
            for item in (above.get(key) or [])[:10]:
                print(f"  {label}: {item.get('name')}  {item.get('at')}  "
                      f"({item.get('provenance')} {item.get('confidence')})")
        below = res.get("below") or {}
        if below.get("members"):
            print(f"  члены: {len(below['members'])}")
            for item in below["members"][:20]:
                print(f"    {item.get('node_kind')} {item.get('name')}  "
                      f"{item.get('path')}:{item.get('line')}")
        for label, key in (("наследник", "derived"),
                           ("переопределяют", "overridden_by")):
            for item in (below.get(key) or [])[:10]:
                print(f"  {label}: {item.get('name')}  {item.get('at')}")
        uses = res.get("uses") or {}
        for label, key in (("зовёт", "calls"), ("создаёт", "instantiates"),
                           ("поля", "fields"), ("типы", "types")):
            items = uses.get(key) or []
            if not items:
                continue
            print(f"  {label}: {len(items)}")
            for item in items[:12]:
                extra = item.get("access") or ""
                print(f"    {item.get('name')}  {item.get('at')}  "
                      f"({item.get('provenance')} {item.get('confidence')}{', ' + extra if extra else ''})")
        used = res.get("used_by") or {}
        for label, key in (("зовут", "callers"), ("создают", "instantiated_by"),
                           ("обращаются", "fields"), ("ссылаются", "references")):
            items = used.get(key) or []
            if not items:
                continue
            print(f"  {label}: {len(items)}")
            for item in items[:12]:
                print(f"    {item.get('name')}  {item.get('at')}  "
                      f"({item.get('provenance')} {item.get('confidence')})")
        for c in (res.get("candidates") or [])[:8]:
            print(f"  кандидат: {c.get('kind')} {c.get('name')}  "
                  f"{c.get('path')}:{c.get('start_line')}")
    elif op == "impact":
        print(f"  цель {res.get('target')} режим={res.get('mode')} "
              f"затронуто: {res.get('affected_count')}")
        # Этап 8: чем именно затронуто. Без этой строки `derived: 12` читается как
        # «12 связей», хотя это 12 выводов по имени.
        ekinds = res.get("edge_kinds") or []
        if ekinds:
            share = (res.get("heuristic_share") or 0) * 100
            listed = ", ".join(f"{k['kind']}={k['count']}" for k in ekinds[:5])
            print(f"  связи по видам: {listed}  эвристика: {share:.1f} % "
                  f"при бюджете {res.get('heuristic_budget_percent')} %")
        ev = res.get("evidence") or {}
        if ev.get("total"):
            print("  доказательство связей: " + ", ".join(
                f"{c['evidence_kind']}={c['count']}" for c in (ev.get("counts") or [])[:5])
                + f"; выведено {ev.get('derived', 0)} из {ev.get('total', 0)} "
                  f"({(ev.get('derived_share') or 0) * 100:.1f} %)")
        for f in (res.get("affected_files") or [])[:20]:
            print(f"    {f['path']}  stated={f['stated']} derived={f['derived']}")
    elif op == "edge_evidence":
        _print_edges(res or {}, True, data.get("limits"))
    elif op == "route_question":
        print(f"режим: {res.get('mode')} (search: {res.get('search_mode')}), "
              f"уверенность {res.get('confidence')}")
        print("план: " + " → ".join((res or {}).get("plan") or []))
        _g = (res or {}).get("graph") or {}
        if _g:
            print(f"тип вопроса: {(res or {}).get('question_kind')}; графовый канал: "
                  f"{_g.get('decision')} — {_g.get('reason', '')}")
        _w = _g.get("walk") or {}
        if _w.get("found"):
            print(f"обход графа: {_w.get('direction')}, длина пути {_w.get('path_length')}, "
                  f"узлов {_w.get('count')}")
        low = ((res or {}).get("keys") or {}).get("low") or []
        high = ((res or {}).get("keys") or {}).get("high") or []
        if low:
            print("ключи (низкие): " + ", ".join(low))
        if high:
            print("ключи (понятия): " + ", ".join(high))
        for reason in (res or {}).get("reasons") or []:
            print(f"  причина: {reason}")
    elif op == "recheck":
        print(f"подтверждено: {bool((res or {}).get('verified'))}")
        for item in (res or {}).get("paths") or []:
            print(f"  {item.get('verdict'):<12} {item.get('path')}  {item.get('reason') or ''}")
        for row in (res or {}).get("claims") or []:
            print(f"  {row.get('verdict'):<14} {row.get('raw')}  {row.get('reason') or ''}")
    elif op == "answer":
        body = str((res or {}).get("answer") or (res or {}).get("text") or "")
        print(body)
        cites = (res or {}).get("citations") or []
        if cites:
            print("\nисточники: " + ", ".join(cites))
        if (res or {}).get("code"):
            print(f"\nкод: {res.get('code')}")
    elif op == "search":
        for h in res[:20]:
            stale = " [STALE]" if h.get("stale") else ""
            print(f"  {h.get('score')}  {h.get('path')}:{h.get('start_line')}-{h.get('end_line')}{stale}")
            print(f"      {h.get('why')}")
            # Фрагмент печатается, когда он есть: без него текстовый режим
            # сообщал только адрес, и за содержимым приходилось идти вторым
            # вызовом — то есть экономия от `--with-text` в текстовом режиме
            # не была видна вообще.
            if h.get("snippet"):
                print(f"      {h['snippet']}")
    elif op == "repo_map":
        print(f"  область: {res.get('scope')}  файлов: {res.get('files_included')}/{res.get('files_total')}"
              f"  символов бюджета: {res.get('budget_tokens')}")
        for f in (res.get("files") or [])[:25]:
            names = ", ".join(f"{t['name']}[{t['start_line']}]" for t in f.get("top") or [])
            print(f"    {f['path']} ({f['symbols']}) {names}")
    elif op == "code":
        # Общий фолбэк режет вывод до 4000 символов, и раньше это выглядело как
        # конец ответа: агент не мог отличить «текст кончился» от «вывод обрезан».
        # Теперь печатается начало каждого спана и явная строка-предупреждение.
        for it in res or []:
            if it.get("error"):
                print(f"  {it.get('path')}: ОШИБКА {it['error']}")
                continue
            print(f"  [{it.get('index')}] {it.get('symbol') or it.get('path')}  "
                  f"{it.get('path')}:{it.get('window', {}).get('start')}-"
                  f"{it.get('window', {}).get('end')}  источник={it.get('text_source')}"
                  + ("  (в индексе нет части строк)" if it.get("gaps") else ""))
            head = (it.get("text") or "").splitlines()
            for line in head[:6]:
                print(f"      {line}")
            if len(head) > 6:
                print(f"      … ещё {len(head) - 6} строк; полный текст — с --json")
    elif op == "drift_report":
        if not res:
            print("  журнал пуст")
        for e in res[:20]:
            print(f"  #{e['id']} {e['ts']} {e['kind']:<15} {e['path']}  by={e['detected_by']}")
    elif op == "live_read":
        print(f"  {res.get('path')} строк={res.get('total_lines')} "
              f"изменён={res.get('changed_since_index')}")
    elif op == "task_set":
        # Применённая метка и её корень — то, что агент обязан увидеть: без
        # этого непонятно, к чему привязались следующие вызовы и не затёрта ли
        # метка другой разработкой.
        print(f"  применённая метка: {res.get('applied') or '(снята)'}  "
              f"корень: {res.get('root') or '—'}")
    else:
        dumped = util.dumps(res, indent=2)
        # Обрезка помечается явно. Прежде вывод обрывался на 4000 символах
        # молча, и причина была неотличима от конца данных.
        if len(dumped) > 4000:
            print(dumped[:4000])
            print(f"  · вывод обрезан для чтения: показано 4000 из {len(dumped)} символов; "
                  "полный ответ — с --json")
        else:
            print(dumped)


# --------------------------------------------------------------------------
# Команды
# --------------------------------------------------------------------------


def cmd_index(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    from . import inlets as inlets_mod
    from .catalog import Catalog
    from .util import dir_blocker
    from .watch import category_for

    # Место индекса задано корнем проекта, и перенести его нельзя: от него
    # считаются контрольная сумма корпуса и самоисключение `**/.ragraf/**`.
    # Если корень защищён от записи, об этом надо сказать прямо, а не отдавать
    # «control.sqlite не существует» из недр sqlite.

    blocker = dir_blocker(cfg.ragraf_dir)
    if blocker:
        print(f"индекс не создан: {blocker}. RAGRAF хранит состояние в каталоге "
              f"`.ragraf` внутри корня проекта — индексируйте копию проекта в "
              f"доступном каталоге или освободите путь.")
        return EXIT_UNAVAILABLE

    category = category_for(cfg)
    # Замки ПО ВХОДАМ на всю индексацию (code-docs-split, срез 5): ручной
    # `index` пересобирает оба входа и берёт оба замка. Проверка 06.11.2026:
    # без замка два одновременных `index` одного корпуса работали параллельно
    # и оба брали один `rev-0001`, то есть писали одну ревизию вдвоём.
    with Catalog().corpus_lock(category, inlets=inlets_mod.INLETS) as got:
        if not got:
            print(f"  · индексация корпуса «{category}» уже выполняется другим "
                  "процессом: результат не получен, прежний индекс не тронут")
            return 1
        return _run_index_locked(args, cfg, category)


def _run_index_locked(args: argparse.Namespace, cfg: ProjectConfig,
                      category: str) -> int:
    """Тело `index` под взятыми замками входов корпуса."""
    from . import inlets as inlets_mod
    from .catalog import Catalog
    from .indexer import Indexer, parse_warning

    catalog = Catalog()
    idx = Indexer(cfg, heartbeat=lambda: catalog.touch_corpus_locks(
        category, inlets_mod.INLETS))
    try:
        report = idx.run(with_vectors=not args.no_vectors,
                         limit_files=args.limit_files,
                         doc_graph=bool(getattr(args, "doc_graph", False)),
                         # Предел берётся из конфига корпуса: до 23.11.2026 настройка
                         # `index.budget_seconds` читалась и не применялась, поэтому
                         # объявленный бюджет не останавливал ничего.
                         budget_seconds=cfg.index.budget_seconds)
    finally:
        idx.close()
    data = report.to_dict()

    # Ручная индексация обязана обновлять реестр разработок.
    # Дефект: раньше реестр обновлял только сторож (авто-реиндексация), поэтому
    # после ручного `index` панель и операция catalog показывали старую ревизию,
    # а признак «сумма совпадает» считался по устаревшей сумме. Найдено
    # проверкой: граф показывал rev-0061, а реестр — rev-0060 и degraded.
    if report.ok:
        try:
            _record_index_run(cfg, report)
        except Exception as exc:
            # Неудача учёта не должна отменять уже выполненную индексацию:
            # о ней сообщается отдельной строкой, а код возврата остаётся успешным.
            print(f"  · реестр не обновлён: {type(exc).__name__}: {exc}")

    if args.json:
        _print(data, True)
    else:
        print(f"ревизия {data['rev_id']}: {'ГОТОВО' if data['ok'] else 'ОШИБКА'} "
              f"за {data['seconds']}s")
        print(f"  файлов={data['files']} узлов={data['nodes']} рёбер={data['edges']} "
              f"чанков={data['chunks']} векторов={data['vectors']} "
              f"(переиспользовано {data['vectors_reused']})")
        print(f"  разбор: {data['parse_status']}")
        # Причина провала разбора видна там же, где счётчики: до 03.12.2026
        # она лежала в `file.parse_note`, и тонкий индекс выглядел нормой.
        parse_line = parse_warning(data.get("files") or 0,
                                   int((data.get("parse_status") or {}).get("failed") or 0),
                                   data.get("parse_reasons"))
        if parse_line:
            print(f"  ! РАЗБОР: {parse_line}")
        print(f"  capability={data['capability']}")
        for st in data["stages"]:
            print(f"    {st['stage']:<8} {st['seconds']:>8.3f}s items={st['items']}"
                  + (f"  {st['note']}" if st.get("note") else ""))
        for note in data["notes"]:
            print(f"  · {note}")
        top = sorted(data["counts_by_edge"].items(), key=lambda kv: -kv[1])[:8]
        print("  рёбра: " + " ".join(f"{k}={v}" for k, v in top))
    return EXIT_OK if report.ok else EXIT_ERROR


def _record_index_run(cfg: ProjectConfig, report) -> None:
    """Записать результат ручной индексации в реестр разработок.

    Общая точка записи одна — `watch.record_index_run`: реестр не должен
    зависеть от того, какой путь запустил индексатор. Здесь остаётся только
    указание триггера.
    """
    from .watch import record_index_run

    record_index_run(cfg, report, trigger="cli:index")

def cmd_reindex(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Переиндексация: новый снимок + архивация журнала расхождений (ФТ-32..ФТ-34)."""
    from . import inlets as inlets_mod
    from .catalog import Catalog
    from .watch import category_for

    category = category_for(cfg)
    # Те же замки, что у `index`: это второй путь CLI, запускающий индексатор.
    with Catalog().corpus_lock(category, inlets=inlets_mod.INLETS) as got:
        if not got:
            print(f"  · индексация корпуса «{category}» уже выполняется другим "
                  "процессом: переиндексация не запущена")
            return 1
        return _run_reindex_locked(args, cfg, category)


def _run_reindex_locked(args: argparse.Namespace, cfg: ProjectConfig,
                        category: str) -> int:
    """Тело `reindex` под взятыми замками входов корпуса."""
    from . import inlets as inlets_mod
    from .catalog import Catalog
    from .drift import archive_and_reset
    from .indexer import Indexer
    from .watch import ensure_state_dir

    # Первый запуск допустим: каталог состояния создаётся, а не объявляется ошибкой.
    # Отказ здесь только если запись в него невозможна.
    state_problem = ensure_state_dir(cfg)
    if state_problem:
        print(f"ОТКАЗ: {state_problem}")
        return EXIT_UNAVAILABLE

    catalog = Catalog()
    idx = Indexer(cfg, heartbeat=lambda: catalog.touch_corpus_locks(
        category, inlets_mod.INLETS))
    try:
        report = idx.run(with_vectors=not args.no_vectors,
                         limit_files=args.limit_files,
                         doc_graph=bool(getattr(args, "doc_graph", False)),
                         # Предел берётся из конфига корпуса: до 23.11.2026 настройка
                         # `index.budget_seconds` читалась и не применялась, поэтому
                         # объявленный бюджет не останавливал ничего.
                         budget_seconds=cfg.index.budget_seconds)
    finally:
        idx.close()
    if report.ok:
        result = archive_and_reset(cfg, report.rev_id)
        report.notes.append(
            f"архивировано записей журнала: {result['entries']} → {result['report_path']}"
        )
        # Ручная переиндексация — такой же путь, запускающий индексатор, как
        # `index`, и реестр обязан получить результат прогона тем же способом.
        # Измеренный дефект (13.10.2026): `reindex` этой записи НЕ делал, и
        # реестр расходился с индексом — замерено на собственном корпусе:
        # в индексе rev-0046, в реестре rev-0045 и старая сумма, и тогда
        # проверка свежести честно реиндексировала корпус заново, а панель и
        # `catalog` показывали прошедшее состояние. Тот же путь есть у
        # `cmd_index`, поэтому вызов общий — `record_index_run`.
        try:
            _record_index_run(cfg, report)
        except Exception as exc:
            # Неудача учёта не отменяет выполненную индексацию: о ней
            # сообщается отдельной строкой, код возврата остаётся успешным.
            report.notes.append(f"реестр не обновлён: {type(exc).__name__}: {exc}")
    data = report.to_dict()
    if args.json:
        _print(data, True)
    else:
        print(f"переиндексация → {report.rev_id}: {'ГОТОВО' if report.ok else 'ОШИБКА'}")
        for note in data["notes"]:
            print(f"  · {note}")
    return EXIT_OK if report.ok else EXIT_ERROR


def cmd_drift(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Обнаружение различий (индекс НЕ обновляется) — требование заказчика."""
    from .drift import scan_drift

    res = scan_drift(cfg, detected_by=args.detected_by, note=args.note)
    if args.json:
        _print(res, True)
    else:
        print(f"сканирование различий: новых записей {res['new_entries']} "
              f"(всего {res['total_entries']}) за {res['seconds']}s")
        for e in res["entries"][:30]:
            sym = ""
            if e.get("symbols_added") or e.get("symbols_changed"):
                sym = f"  символов: +{len(e.get('symbols_added') or [])}/~{len(e.get('symbols_changed') or [])}"
            print(f"  {e['kind']:<15} {e['path']}{sym}")
        if res.get("ledger_path"):
            print(f"  журнал: {res['ledger_path']}")
    return EXIT_OK


def _note_pin_break(cfg: ProjectConfig, name: str, *,
                    reason: str = "unknown_name",
                    detail: str = "имени нет в описании операций") -> None:
    """Отметить неуспешный вызов после расхождения описания.

    Зачем не всегда: до расхождения такая ошибка — обычная ошибка вызова, и
    шуметь о ней в журнале контракта нечего (пин ещё ничего не обещал). Запись
    связывается с последним событием расхождения, чтобы причина читалась вместе
    со следствием. Сбой записи не влияет на код возврата: журнал вспомогателен.

    Причин две и обе из закрытого списка `pin.BREAK_REASONS`: имени нет
    (`unknown_name`) и аргументы не разобраны (`bad_arguments`). Второй случай
    раньше не писался вовсе, хотя объявлен: клиент, живущий по старому
    контракту, чаще падает именно на аргументах, а не на имени.
    """
    conn = None
    try:
        from . import pin as pin_mod
        from . import store as store_mod

        conn = store_mod.connect(cfg.control_db)
        pin_mod.note_break(conn, name, reason=reason, detail=detail)
    except Exception:  # noqa: BLE001 — журнал не имеет права ломать вызов
        return
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001 — закрытие уже закрытого
                pass


def _attempted_op(argv: list[str]) -> str:
    """Имя операции из аргументов, даже если разбор не удался.

    Нужно журналу контракта: ошибка аргументов сама по себе не говорит, ЧЕЙ
    контракт нарушен. Берётся второе слово после `query`; для прочих команд —
    первое. Служебные слова (`--help`) операцией не считаются.
    """
    words = [item for item in argv if item and not item.startswith("-")]
    if not words:
        return ""
    if words[0] == "query":
        return words[1] if len(words) > 1 else ""
    return words[0]


def _resolve_project_arg(value: str | None) -> str | None:
    """Путь конфига из `-p`, если вместо конфига передан КАТАЛОГ корпуса.

    Зачем. На Windows открытие каталога как файла даёт `Permission denied`, и
    `config.load(<каталог>)` сообщает «не удалось разобрать YAML … Permission
    denied». Замер 13.12.2026 (отчёт клиента MultiTool): ошибка читается как
    проблема прав, хотя это неверный аргумент. Порядок разрешения: реестр по
    совпадению корня, затем `config/<имя>.yaml` рядом с деревом инструмента.
    Не найден — отказ, который называет оба способа задать корпус.
    """
    if not value:
        return value
    path = Path(value)
    if not path.is_dir():
        return value
    target = path.resolve()
    candidates: list[Path] = []
    try:
        from . import catalog as catalog_mod

        for entry in catalog_mod.Catalog().summary().get("entries") or []:
            root = str(entry.get("root") or "")
            config = str(entry.get("config") or "")
            if root and config and Path(root).resolve() == target:
                candidates.append(Path(config))
    except Exception:  # noqa: BLE001 — реестр недоступен: пробуем рядом с деревом
        pass
    candidates.append(Path(__file__).resolve().parents[2] / "config" / f"{target.name}.yaml")
    for candidate in candidates:
        if candidate.is_file():
            print(f"подсказка: «-p» указывает на каталог; использую конфиг {candidate}",
                  file=sys.stderr)
            return str(candidate)
    raise ConfigError(
        f"«-p» указывает на каталог {target}, а конфиг для него не найден; "
        "передайте файл YAML (config/<имя>.yaml) или каталог, зарегистрированный "
        "в реестре (`ensure <каталог>`)"
    )


def _config_from_argv(argv: list[str]) -> str | None:
    """Путь конфига из argv: разбор не удался, а журнал найти где-то надо."""
    for index, item in enumerate(argv):
        if item in ("-p", "--project", "--config") and index + 1 < len(argv):
            return argv[index + 1]
        for prefix in ("--project=", "--config="):
            if item.startswith(prefix):
                return item.split("=", 1)[1]
    return None


def _note_bad_arguments(argv: list[str]) -> None:
    """Отметить `pin_break(bad_arguments)` после расхождения описания.

    Место одно — разбор командной строки: здесь вызов уже отклонён по
    аргументам, и имя операции ещё можно достать из argv. Внутри операции
    такой отказ неотличим от её собственного «вход неверен», а это разные
    вещи: одно — разошедшийся контракт, другое — ошибка в данных.
    """
    name = _attempted_op(argv)
    if not name:
        return
    try:
        cfg = load_config(_config_from_argv(argv))
    except Exception:  # noqa: BLE001 — без конфига журнала нет, вызов не ломаем
        return
    _note_pin_break(cfg, name, reason="bad_arguments",
                    detail="аргументы вызова не разобраны")


def _corpus_cfg(name: str):
    """Корпус по имени реестра или пути — конфигурация и подпись.

    Зачем отдельная точка. CLI до 12.12.2026 знал ровно один корпус — тот,
    что в `-p`. Имя из реестра или путь к конфигу теперь принимаются
    флагами `--corpus`/`--corpora` (этап 1 много-корпусного режима), и
    разрешение обязано быть одно: две копии разошлись бы молча.
    """
    from .catalog import Catalog
    from .config import load as _load

    candidate = Path(name).expanduser()
    if candidate.is_file() and candidate.suffix.lower() in (".yaml", ".yml"):
        return _load(str(candidate)), candidate.stem, str(candidate)
    entry = Catalog().get(name)
    if entry is None or not entry.config:
        raise ConfigError(
            f"корпус «{name}» не найден в реестре; список даёт `ragraf corpora`")
    return _load(entry.config), str(entry.category), str(entry.config)


def cmd_query(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    from .facade import Facade

    op = args.op
    if op not in OPS:
        print(f"неизвестная операция: {op}. Доступно: {', '.join(OPS)}", file=sys.stderr)
        _note_pin_break(cfg, op)
        return EXIT_USAGE
    # Корпус ОДНОГО вызова: `--corpus` (накопительный) и `--corpora a,b,c`.
    # Несколько корпусов за раз — отдельная операция (этап 2 задания), и это
    # отказ с причиной, а не тихий выбор первого.
    chosen: list[str] = list(getattr(args, "corpus", []) or [])
    raw_corpora = str(getattr(args, "corpora", "") or "")
    if raw_corpora:
        chosen.extend([item.strip() for item in raw_corpora.split(",") if item.strip()])
    corpus_label = ""
    corpus_config = ""
    if chosen and op != "search_corpora":
        if len(chosen) > 1:
            print(
                f"ОТКАЗ: названо корпусов: {len(chosen)}, а операция обслуживает ОДИН. "
                "Федеративный поиск по нескольким корпусам — отдельная операция "
                "(этап 2); назовите один корпус или вызовите команду по разу.",
                file=sys.stderr)
            return EXIT_USAGE
        try:
            cfg, corpus_label, corpus_config = _corpus_cfg(chosen[0])
        except ConfigError as exc:
            print(f"корпус: {exc}", file=sys.stderr)
            return EXIT_USAGE
    # ФТ-15: свободный язык запросов не принимается.
    if args.op in {"cypher", "cpgql", "gremlin", "sql"} or (args.text and _looks_like_graph_query(args.text)):
        print("ОТКАЗ: язык запросов к графу не поддерживается. Используйте фиксированные операции.",
              file=sys.stderr)
        return EXIT_USAGE
    # Исключения настраиваются и ДО первого индекса: Facade требует собранный
    # индекс, а .ghagent/_ab/_work/BASE нужно исключить до первой сборки —
    # иначе они попадают в rev-0001 и оттуда их убирают уже после (замер A/B
    # MD.Viewer.Windows: .ghagent дал 11 markdown в первом индексе).
    if args.op == "excludes" and not (
            os.path.exists(cfg.graph_db) and os.path.exists(cfg.lexvec_db)):
        from .facade import excludes_preindex

        data = excludes_preindex(
            cfg,
            action=getattr(args, "action", "show") or "show",
            dirs=getattr(args, "target", "") or "",
            force=bool(getattr(args, "force", False)
                       or getattr(args, "force_check", False)),
        )
        _print(data, args.json)
        return _exit_code(args.op, data)

    fc = Facade(cfg, tool="cli", agent=_agent_from_env()[0],
                agent_kind=_agent_from_env()[1], task=_task_from_env(),
                reindex_on_read=(True if getattr(args, "reindex_on_stale", False) else None),
                measure_phase=str(getattr(args, "phase", "") or ""),
                measure_query=str(getattr(args, "query_id", "") or ""))
    try:
        data = dispatch_op(fc, args)
    except ValueError as exc:
        # Неверное значение параметра для этой операции (--mode, --depth и т. п.).
        # Это ошибка вызова, а не поломка: отвечаем кодом использования и
        # человеческим текстом без трассировки, чтобы вызывающий агент
        # исправил аргумент, а не считал инструмент сломанным.
        print(f"неверный параметр: {exc}", file=sys.stderr)
        return EXIT_USAGE
    finally:
        fc.close()
    # Источник выбора назван в ответе: без этого агент не отличит факт своего
    # корпуса от факта запрошенного (инвариант 1 задания).
    if corpus_label and op != "search_corpora":
        data["corpus"] = {"source": "corpus", "category": corpus_label,
                          "config": corpus_config}
    # W6: компактная форма `путь:строка:текст` печатается как есть: она же
    # сверяется с `rg -n` множествами, а не глазами.
    if op == "grep" and getattr(args, "lines_format", False) and not args.json:
        for item in data.get("result") or []:
            print(f"{item.get('path')}:{item.get('line')}:{item.get('text')}")
        for lim in data.get("limits") or []:
            print(f"# {lim}")
        return _exit_code(op, data)
    _print(data, args.json)
    return _exit_code(op, data)


def cmd_corpora(args: argparse.Namespace) -> int:
    """Список корпусов с метаданными — без открытия фасадов.

    Цена: чтение реестра, ни одного SQLite корпуса и ни одной модели. Именно
    поэтому команда годится как первый шаг выбора корпуса для `--corpus`.
    """
    from .catalog import Catalog

    catalog = Catalog()
    rows = []
    for name in sorted(catalog.entries().keys()):
        entry = catalog.get(name)
        if entry is None:
            continue
        rows.append({
            "corpus": name,
            "root": entry.root,
            "config": entry.config,
            "index_rev": entry.rev_id,
            "capability": entry.capability,
            "files": int(entry.file_count or 0),
            "indexed_at": entry.indexed_at,
            "state": entry.state,
        })
    if getattr(args, "json", False):
        _print({"corpora": rows, "count": len(rows)}, True)
        return EXIT_OK
    print(f"корпусов в реестре: {len(rows)}")
    print(f"  {'имя':<28} {'ревизия':<10} {'файлов':>7}  {'capability':<10} корень")
    for row in rows:
        print(f"  {row['corpus'][:28]:<28} {row['index_rev'] or '—':<10} "
              f"{row['files']:>7}  {row['capability'] or '—':<10} {row['root']}")
    return EXIT_OK


def _index_not_built(exc: Exception) -> int:
    """Ответ на несобранный индекс: назвать состояние и что сделать.

    Код возврата — `EXIT_UNAVAILABLE` (отказ слоя), а не 1: индекс можно собрать,
    и вызывающий должен это видеть. До 04.11.2026 исключение вылетало из
    `Facade.__init__`, то есть до выбора кода, и команда кончалась ошибкой 1.
    """
    print(f"{exc}. Соберите индекс: python tools/ragraf.py -p <конфиг> index "
          f"(либо python tools/ragraf.py ensure <каталог проекта>)", file=sys.stderr)
    return EXIT_UNAVAILABLE


def _exit_code(op: str, data: dict) -> int:
    """Код возврата CLI по ответу операции.

    Правило одно и оно вытекает из контракта фасада: отсутствие данных —
    это НОРМАЛЬНЫЙ ответ (`ok`-эквивалент: found=false без error), а не
    поломка. Ненулевой код остаётся только у настоящего отказа слоя.

    Почему так. Раньше любой ответ `found=false` с пояснением отдавался
    кодом 3. Функция RAGRAF в SagaAI на ненулевой код возвращает
    `ok:false`, то есть «инструмент сломан», — и агент, получив честное
    «в индексе этого нет», начинал чинить несуществующую поломку.
    """
    # Нарушение инварианта — находка, а не отсутствие данных: гейту нужен
    # ненулевой код, иначе «проверить набор» в CI зелёный при сломанном
    # ограничении. Это единственные две операции, у которых вердикт — результат.
    result = data.get("result") if isinstance(data.get("result"), dict) else {}
    if op == "invariant_verify" and result.get("verdict") == "broken":
        return EXIT_ERROR
    if op == "invariant_mutation" and result.get("status") in ("rolled_back", "partial_rollback"):
        return EXIT_ERROR
    if not data.get("error"):
        return EXIT_OK
    # Отказ слоя: операция есть, но выполнить её сейчас нельзя.
    if op in OP_REQUIRES_CPG and data.get("capability") != "full":
        return EXIT_UNAVAILABLE
    # Индекс не создан — это состояние окружения, а не отсутствие данных.
    if not data.get("found", True) and "индекс не создан" in str(data.get("error")):
        return EXIT_UNAVAILABLE
    return EXIT_OK


def _task_from_env() -> str:
    """Метка задачи, к которой относится вызов.

    Читается из переменной окружения `RAGRAF_TASK`. Нужна команде `/RAGRAF`
    в SagaAI: там каждый вызов инструмента запускает ОТДЕЛЬНЫЙ процесс,
    поэтому «сессия RAGRAF» (один запуск) с задачей пользователя
    не совпадает. Одна метка на всю задачу собирает все вызовы вместе.

    Пустая строка означает «метка не задана» — это нормальный случай
    для обычной работы из командной строки.
    """
    import os as _os

    return (_os.environ.get("RAGRAF_TASK") or "").strip()


def _agent_from_env() -> tuple[str, str]:
    """Кто вызвал RAGRAF: имя агента и его семейство из окружения.

    Зачем именно так. Консольный вызов `ragraf.py query ...` не имеет
    параметров «кто меня вызвал». Но его запускает инструмент агента,
    и этот агент может передать себя через переменные окружения
    дочернему процессу — это единственный способ узнать агента, не меняя
    синтаксис командной строки.

    Без этого вызовы внешних агентов попадали в статистику как `unknown`,
    и владелец не мог отфильтровать данные по агенту.

    Семейство выводится из имени, если не задано явно: имя, содержащее
    `autoclaw`, считается семейством AutoClaw, всё прочее — внешним агентом.
    """
    import os as _os

    # Пустое окружение — это НЕ «неизвестно»: вызов пришёл из командной
    # строки, и назвать его `ragraf-cli` честнее, чем `unknown`. Замер
    # 23.10.2026: команда `status` писала 42 записи `unknown` за три часа,
    # потому что этот путь не называл себя вовсе.
    agent = (_os.environ.get("RAGRAF_AGENT") or "").strip() or "ragraf-cli"
    kind = (_os.environ.get("RAGRAF_AGENT_KIND") or "").strip()
    if not kind:
        low = agent.lower().replace("-", "").replace("_", "")
        if "autoclaw" in low:
            kind = "autoclaw"
        elif low in ("ragrafcli", "ragrafadmin", "phase0measure"):
            kind = "internal"
        else:
            kind = "external"
    return agent, kind


def _looks_like_graph_query(text: str) -> bool:
    t = text.strip().lower()
    markers = ("match ", "return ", "g.v(", "g.e(", "cpg.", "create (", "merge (")
    return any(t.startswith(m) for m in markers)


def dispatch_op(fc, args: argparse.Namespace) -> dict:
    op = args.op
    # P2-2: `--answer` доступен всем операциям, которые отвечают на вопрос
    # словами. Берётся один раз, чтобы ветви не расходились.
    answer = bool(getattr(args, "answer", False))
    if op == "search":
        return fc.op_search(args.text or "", limit=args.limit,
                            kinds=([str(args.kind)] if getattr(args, "kind", None) else None),
                            with_text=bool(getattr(args, "with_text", False)),
                            text_width=int(getattr(args, "text_width", 160)),
                            answer=answer, mode=resolve_mode(op, args.mode),
                            full=bool(getattr(args, "full", False)))
    if op == "corpora_map":
        return fc.op_corpora_map(
            context=str(getattr(args, "context", "") or ""),
            check_stale=bool(getattr(args, "check_stale", False)),
            detail=bool(getattr(args, "with_snapshot", False)),
        )
    if op == "search_corpora":
        # Один запрос — много корпусов: имена из `--corpus`/`--corpora`, либо
        # именованный набор `--context`. Каждый хит придёт со своим корпусом и
        # его ревизией; непрошенные названы в `not_consulted`.
        corpora = list(getattr(args, "corpus", []) or [])
        raw_names = str(getattr(args, "corpora", "") or "")
        if raw_names:
            corpora.extend([item.strip() for item in raw_names.split(",") if item.strip()])
        return fc.op_search_corpora(
            args.text or "",
            corpora=corpora,
            context=str(getattr(args, "context", "") or ""),
            limit_per_corpus=int(getattr(args, "limit", 3) or 3),
            workers=int(getattr(args, "workers", 8) or 8),
            budget_ms=int(getattr(args, "budget_ms", 4000) or 4000),
            check_stale=not bool(getattr(args, "no_stale_check", False)),
        )
    if op == "search_multi":
        # Несколько запросов одним вызовом: разделитель `|`, чтобы не
        # добавлять в CLI формат, зависящий от оболочки (кавычки, запятые).
        raw = getattr(args, "queries", None) or args.text or ""
        queries = [q.strip() for q in str(raw).split("|") if q.strip()]
        return fc.op_search_multi(
            queries, limit=args.limit, scope=args.scope,
            regex=bool(getattr(args, "regex", False)), answer=answer,
        )
    if op == "doc_search":
        return fc.op_doc_search(args.text or "", limit=args.limit,
                                kind=getattr(args, "kind", None),
                                doc=getattr(args, "doc", None),
                                asof=getattr(args, "asof", None),
                                include_superseded=bool(
                                    getattr(args, "include_superseded", False)))
    if op == "doc_asof":
        return fc.op_doc_asof(args.text or "", getattr(args, "date", None) or "",
                              limit=args.limit, kind=getattr(args, "kind", None))
    if op == "dependents":
        return fc.op_dependents(fact=getattr(args, "fact", None) or "",
                                locator=getattr(args, "locator", None) or args.text or "",
                                depth=int(getattr(args, "depth", 3) or 3),
                                include_stated=bool(
                                    getattr(args, "include_stated", True)))
    if op == "stale_cascade":
        return fc.op_stale_cascade(changed=getattr(args, "changed", None)
                                   or args.text or "",
                                   depth=int(getattr(args, "depth", 3) or 3),
                                   apply=bool(getattr(args, "apply",
                                                      False)),
                                   clear=bool(getattr(args, "clear_marks",
                                                      False)),
                                   limit=int(getattr(args, "limit", 50) or 50))
    if op == "doc_get":
        return fc.op_doc_get(getattr(args, "locator", None) or args.text or "",
                             asof=getattr(args, "asof", None))
    if op == "doc_status":
        return fc.op_doc_status(getattr(args, "doc", None))
    if op == "doc_validate":
        return fc.op_doc_validate(getattr(args, "doc", None))
    if op == "doc_ocr":
        return fc.op_doc_ocr(getattr(args, "path", None)
                             or getattr(args, "doc", None) or "")
    if op == "doc_crop":
        return fc.op_doc_crop(getattr(args, "locator", None) or args.text or "",
                              quote=getattr(args, "quote", "") or "",
                              dpi=int(getattr(args, "dpi", None) or 110),
                              inline=bool(getattr(args, "inline", False)))
    if op == "entity_card":
        return fc.op_entity_card(getattr(args, "name", None) or args.text or "",
                                  limit=int(args.limit or 20))
    if op == "entity_neighbors":
        return fc.op_entity_neighbors(getattr(args, "name", None) or args.text or "",
                                      depth=int(getattr(args, "depth", 1) or 1),
                                      kind=str(getattr(args, "kind", None) or "entity"),
                                      limit=int(args.limit or 50),
                                      asof=getattr(args, "asof", None))
    if op == "doc_relations":
        return fc.op_doc_relations(doc=getattr(args, "doc", None),
                                   entity=getattr(args, "name", None),
                                   limit=int(args.limit or 50),
                                   asof=getattr(args, "asof", None))
    if op == "themes":
        return fc.op_themes(scope=getattr(args, "scope", None),
                            limit=int(args.limit or 20))
    if op == "global_overview":
        return fc.op_global_overview(limit=int(args.limit or 20))
    if op == "doc_search_levels":
        return fc.op_doc_search_levels(args.text or "",
                                      limit=int(args.limit or 20),
                                      mode=resolve_mode(op, args.mode))
    if op == "symbol":
        return fc.op_symbol(args.name or args.text or "", path=args.path,
                            limit=args.limit, answer=answer,
                            full=bool(getattr(args, "full", False)))
    if op == "grep":
        # W6: исчерпывающий перебор. `--limit` у CLI — 50 по умолчанию, поэтому
        # «все совпадения» задаются флагом `--all-hits`, а не нулём: явное
        # сильнее молчаливого.
        return fc.op_grep(args.grep_pattern or args.text or "",
                          path=args.path,
                          all_hits=bool(getattr(args, "all_hits", False)),
                          limit=int(args.limit or 50))
    if op == "references":
        return fc.op_references(args.fqn or args.name or args.text or "", limit=args.limit,
                                min_confidence=getattr(args, "min_confidence", None))
    if op == "callers":
        return fc.op_callers(args.fqn or args.name or args.text or "",
                             depth=int(args.depth or 1),
                             hard_only=args.hard, limit=args.limit, answer=answer,
                             min_confidence=getattr(args, "min_confidence", None),
                             full=bool(getattr(args, "full", False)))
    if op == "callees":
        return fc.op_callees(args.fqn or args.name or args.text or "",
                             depth=int(args.depth or 1),
                             hard_only=args.hard, limit=args.limit,
                             min_confidence=getattr(args, "min_confidence", None))
    if op == "impact":
        return fc.op_impact(args.target or args.name or args.text or "",
                            mode=resolve_mode(op, args.mode),
                            depth=int(args.depth or 1), limit=args.limit, answer=answer,
                            min_confidence=getattr(args, "min_confidence", None))
    if op == "slice":
        return fc.op_slice(args.fqn or args.name or args.text or "", direction=args.direction,
                           limit=args.limit,
                           min_confidence=getattr(args, "min_confidence", None))
    if op == "edge_evidence":
        return fc.op_edge_evidence(args.fqn or args.name or args.text or "",
                                   kind=args.kind, limit=args.limit)
    if op == "code":
        return fc.op_code(fqn=args.fqn or args.name or args.text, path=args.path,
                          style=args.style, limit=args.limit,
                          entry_ids=getattr(args, "entry_ids", None),
                          start=getattr(args, "start", None),
                          end=getattr(args, "end", None),
                          source=getattr(args, "source", "auto"),
                          include_containers=bool(getattr(args, "include_containers", False)),
                          full=bool(getattr(args, "full", False)))
    if op == "repo_map":
        return fc.op_repo_map(scope=args.scope, budget_tokens=args.budget, detail=args.detail)
    if op == "schema":
        return fc.op_schema(table=args.table, limit=args.limit)
    if op == "table_usage":
        return fc.op_table_usage(args.table or args.name or args.text or "", limit=args.limit,
                                  mode=resolve_mode(op, args.mode))
    if op == "routes":
        return fc.op_routes(path=args.path, limit=args.limit)
    # --- структура корпуса (P1-2) ---
    if op == "duplicates":
        return fc.op_duplicates(scope=args.scope or args.path, limit=args.limit)
    if op == "entrypoints":
        return fc.op_entrypoints(path=args.path, scope=args.scope, limit=args.limit)
    if op == "dead_code":
        return fc.op_dead_code(scope=args.scope or args.path, limit=args.limit,
                               full=bool(getattr(args, "full", False)))
    # --- P2: ревизии и заметки ---
    if op == "diff":
        return fc.op_diff(since=getattr(args, "since_rev", None), limit=args.limit)
    if op == "note":
        return fc.op_note(
            args.text or args.name or "",
            task=getattr(args, "task", "") or "",
            tags=[t.strip() for t in (getattr(args, "tags", "") or "").split(",") if t.strip()],
            path=getattr(args, "path", "") or "",
        )
    if op == "notes":
        return fc.op_notes(task=getattr(args, "task", None),
                           query=args.text or args.name,
                           limit=args.limit)
    # --- P3 (§3.2/§3.4): гейт и отчёт по задаче ---
    if op == "gate":
        raw = getattr(args, "payload", None)
        if raw == "-":
            raw = sys.stdin.read()
        elif raw and Path(raw).exists():
            raw = Path(raw).read_text(encoding="utf-8")
        return fc.op_gate(raw, mode=getattr(args, "gate_mode", None))
    if op == "task_stats":
        return fc.op_task_stats(task=getattr(args, "task", None),
                                fmt=getattr(args, "report_format", "markdown"),
                                limit=args.limit)
    if op == "task_set":
        # Назвать текущую задачу: так работает RAGRAF_TASK без клиента.
        return fc.op_task_set(args.name or args.text or "",
                              clear=bool(getattr(args, "clear", False)))
    if op == "excludes":
        # Профиль «шумных» каталогов: show/impact/apply/add/remove/disable.
        # Действие передаётся --action, список имён — --target, осознанное
        # решение — --force. `add .tmp` — повседневный путь агента: исключить
        # служебный каталог, чтобы он не ломал свежесть индекса.
        return fc.op_excludes(
            action=getattr(args, "action", "show") or "show",
            dirs=getattr(args, "target", "") or "",
            # В query-парсере `--force` — это dest force_check (общий флаг с
            # freshness). Без второго имени `excludes --action add --force`
            # молча терял согласие владельца и отказывал.
            force=bool(getattr(args, "force", False)
                       or getattr(args, "force_check", False)),
        )
    if op == "write_check":
        # Сверка плана записи со схемой (U1): закрывает дефект вроде 42S22
        # до выполнения запроса. Колонки передаются строкой через запятую.
        cols: list[str] = []
        if args.columns:
            cols = [c.strip() for c in str(args.columns).split(",") if c.strip()]
        return fc.op_write_check(
            args.table or args.name or args.text or "",
            cols,
            operation=(args.operation or "insert"),
            values=(int(args.values) if getattr(args, "values", None) else None),
        )
    if op == "usage":
        # Статистика обращений (для сводного отчёта об эффекте внедрения).
        return fc.usage_summary(since_session=False)
    if op == "freshness":
        # Свежесть индекса: совпадает ли контрольная сумма корпуса с кодом.
        # По умолчанию ТОЛЬКО ЧТЕНИЕ; --force минует кэш, --reindex явно
        # разрешает переиндексацию (freshness-read-only).
        return fc.op_freshness(
            force=bool(getattr(args, "force_check", False)),
            reindex=bool(getattr(args, "reindex", False)),
        )
    if op == "route":
        return fc.op_route(args.text or args.name or "", limit=args.limit,
                           verify=bool(getattr(args, "verify", True)))
    if op == "neighbors":
        # Кросс-корпусный поиск: чужие индексы открываются только на чтение.
        return fc.op_neighbors(
            query=args.text or "",
            name=args.name or "",
            limit=args.limit,
            per_corpus=int(getattr(args, "per_corpus", 5) or 5),
            stack=getattr(args, "stack", None),
            min_shared=int(getattr(args, "min_shared", 1) or 1),
            with_text=bool(getattr(args, "nb_text", True)),
            kinds=([str(args.kind)] if getattr(args, "kind", None) else None),
            answer=answer,
        )
    if op == "catalog":
        # Реестр разработок: что индексировано, когда, с какими суммами.
        return fc.op_catalog()
    if op == "index_status":
        return fc.op_index_status()
    if op == "drift_report":
        return fc.op_drift_report(since=args.since, limit=args.limit)
    if op == "drift_ack":
        ids = [int(x) for x in (args.entry_ids or "").split(",") if x.strip().isdigit()]
        return fc.op_drift_ack(ids, note=args.note)
    if op == "live_read":
        return fc.op_live_read(args.path or "", start=args.start, end=args.end,
                               full=bool(getattr(args, "full", False)))
    if op == "calibrate":
        return fc.op_calibrate(kind=args.kind or "confidence")
    # Эти две операции были объявлены в OPS, реализованы в фасаде и доступны
    # через MCP, но в диспетчере CLI их ветвей не было: вызов доходил сюда
    # и падал в SystemExit(EXIT_USAGE) — то есть верная операция выглядела
    # как неверный аргумент командной строки. Дефект найден прогоном
    # каждой операции из OPS, а не чтением.
    if op == "policy_trace":
        return fc.op_policy_trace(args.name or args.text or "",
                                  action=args.action, depth=int(args.depth or 1),
                                  limit=args.limit,
                                  min_confidence=getattr(args, "min_confidence", None))
    # ---------------- слой живых баз данных ----------------
    if op == "db_schema":
        return fc.op_db_schema(table=args.table, limit=args.limit)
    if op == "db_table":
        return fc.op_db_table(args.table or args.name or args.text or "")
    if op == "db_relations":
        return fc.op_db_relations(args.table or args.name or args.text or "")
    if op == "db_sample":
        return fc.op_db_sample(args.table or args.name or args.text or "")
    if op == "db_drift":
        return fc.op_db_drift(previous_rev=getattr(args, "previous_rev", None))
    if op == "db_cross":
        return fc.op_db_cross()
    if op == "contract_drift":
        # Замысел против кода: манифест пишет проект, операция только читает.
        # Нет манифеста — found=false и код 0: это состояние проекта, не сбой.
        # С X3 второй вход — якоря в комментариях (`--source anchors|both`).
        return fc.op_contract_drift(manifest_path=getattr(args, "manifest", None),
                                    source=str(getattr(args, "source", None)
                                               or "manifest"))
    if op == "class_usage":
        return fc.op_class_usage(name=args.name, limit=args.limit,
                                 mode=resolve_mode(op, args.mode))
    # ---------------- внешний доступ (ПРОМТ-И7) ----------------
    if op == "sso_login":
        return fc.op_sso_login(code=getattr(args, "code", "") or "",
                               state=getattr(args, "state", "") or "",
                               provider=getattr(args, "provider", "") or "",
                               redirect_uri=getattr(args, "redirect_uri", "") or "")
    if op == "sso_map_roles":
        raw_groups = getattr(args, "groups", "") or ""
        groups = [item.strip() for item in str(raw_groups).split(",") if item.strip()]
        return fc.op_sso_map_roles(groups=groups)
    if op == "siem_export":
        return fc.op_siem_export(
            source=getattr(args, "source_kind", "all") or "all",
            limit=int(getattr(args, "limit", 0) or 0),
            dry_run=bool(getattr(args, "dry_run", False)),
        )
    if op == "siem_test":
        return fc.op_siem_test()
    # ---------------- офлайн-лицензия и аттестация (ПРОМТ-И8) ----------------
    if op == "license_offline":
        return fc.op_license_offline(
            mode=resolve_mode(op, getattr(args, "mode", None)),
            request=getattr(args, "request", "") or "",
            license=getattr(args, "license", "") or "",
            out=getattr(args, "out", "") or "",
            edition_name=getattr(args, "edition_name", "") or "",
            licensee=getattr(args, "licensee", "") or "",
            days=int(getattr(args, "days", 365) or 365),
            note=getattr(args, "note", "") or "",
            public_key=getattr(args, "public_key", "") or "",
        )
    if op == "attest_bundle":
        return fc.op_attest_bundle(
            verify=bool(getattr(args, "attest_verify", False)),
            out=getattr(args, "out", "") or "",
            bundle=getattr(args, "bundle", "") or "",
            tree=getattr(args, "tree", "") or "",
            with_sbom=bool(getattr(args, "with_sbom", False)),
            with_editions=bool(getattr(args, "with_editions", True)),
            gate_report=getattr(args, "gate_report", "") or "",
            sign=bool(getattr(args, "sign", True)),
        )
    # ---------------- контур качества (ПРОМТ-И9) ----------------
    if op == "contract_pin_sample":
        return fc.op_contract_pin_sample(
            mode=str(getattr(args, "sample_mode", "") or "compare"),
            op=str(getattr(args, "op_name", "") or ""),
            limit=int(getattr(args, "limit", 0) or 50),
            by=str(getattr(args, "approved_by", "") or ""),
            note=str(getattr(args, "pin_note", "") or ""),
            only_changed=bool(getattr(args, "only_changed", False)),
            except_ops=str(getattr(args, "except_ops", "") or ""),
        )
    if op == "contract_pin_history":
        return fc.op_contract_pin_history(
            kind=str(getattr(args, "contract_kind", "") or ""),
            op=str(getattr(args, "op_name", "") or ""),
            limit=int(getattr(args, "limit", 0) or 50),
        )
    if op == "contract_pin_status":
        return fc.op_contract_pin_status(limit=int(getattr(args, "limit", 0) or 50))
    if op == "contract_pin_approve":
        return fc.op_contract_pin_approve(
            op=str(getattr(args, "op_name", "") or ""),
            everything=bool(getattr(args, "all_ops", False)),
            by=str(getattr(args, "approved_by", "") or ""),
            note=str(getattr(args, "pin_note", "") or ""),
            kind=str(getattr(args, "contract_kind", "") or "op"),
        )
    if op == "contract_diff":
        return fc.op_contract_diff(
            before=str(getattr(args, "before", "") or ""),
            after=str(getattr(args, "after", "") or ""),
        )
    if op == "preflight":
        # Ничего не создаёт: осмотр каталога до индексации (X5).
        return fc.op_preflight(root=str(getattr(args, "root", "") or ""),
                               sample=int(getattr(args, "sample", 0) or 50))
    if op == "quality_suite":
        return fc.op_quality_suite(
            label=getattr(args, "label", "") or "",
            record=not bool(getattr(args, "no_record", False)),
            session=str(getattr(args, "session", "") or ""),
        )
    if op == "quality_diff":
        return fc.op_quality_diff(
            from_run=int(getattr(args, "from_run", 0) or 0),
            to_run=int(getattr(args, "to_run", 0) or 0),
        )
    if op == "recheck":
        return fc.op_recheck(
            paths=str(getattr(args, "recheck_paths", "") or "") or (args.text or ""),
            claims=str(getattr(args, "claims", "") or ""),
        )
    if op == "route_question":
        return fc.op_route_question(args.text or "",
                                    entity=str(getattr(args, "entity", "") or ""))
    if op == "answer":
        wanted = str(getattr(args, "mode", "") or "")
        return fc.op_answer(
            args.text or "",
            mode=wanted if wanted in ("auto", "code", "docs") else "auto",
            limit=max(1, int(getattr(args, "limit", 0) or 5)),
            max_passages=max(1, int(getattr(args, "max_passages", 0) or 8)),
        )
    if op == "answer_rubric":
        return fc.op_answer_rubric(
            rubric=getattr(args, "rubric", "") or "",
            answers=getattr(args, "answers", "") or "",
            live=bool(getattr(args, "live", False)),
            limit=max(1, int(getattr(args, "limit", 0) or 5)),
        )
    if op == "answer_validator_regressions":
        return fc.op_answer_validator_regressions(
            rubric=getattr(args, "rubric", "") or "",
            generations=getattr(args, "generations", "") or "",
        )
    if op == "graph_coverage":
        return fc.op_graph_coverage()
    if op == "embedding_drift":
        return fc.op_embedding_drift(
            sample=int(getattr(args, "drift_sample", 50) or 50),
            seed=int(getattr(args, "seed", 0) or 0),
            threshold=(None if getattr(args, "threshold", None) is None
                       else float(args.threshold)),
        )
    if op == "embedder_manifest":
        return fc.op_embedder_manifest(
            manifest=str(getattr(args, "manifest", "") or ""),
            save=bool(getattr(args, "save", False)),
        )
    if op == "embedding_contract":
        return fc.op_embedding_contract(
            action=str(getattr(args, "action", "") or "check"),
            threshold=(None if getattr(args, "threshold", None) is None
                       else float(args.threshold)),
        )
    if op == "ranking":
        return fc.op_ranking(
            seeds=getattr(args, "seeds", "") or "",
            limit=int(getattr(args, "top", 20) or 20),
            reverse=bool(getattr(args, "reverse", False)),
            damping=float(getattr(args, "damping", 0.85) or 0.85),
            iterations=int(getattr(args, "iterations", 30) or 30),
        )
    if op == "communities":
        wanted = str(getattr(args, "mode", "") or "")
        return fc.op_communities(
            mode=wanted if wanted in ("paths", "graph") else "paths",
            level=int(getattr(args, "level", 0) or 0),
            limit=int(getattr(args, "limit", 0) or 20),
            min_size=int(getattr(args, "min_size", 0) or 0),
        )
    if op == "bench_run":
        # Оценочный прогон: `--limit` здесь число хитов, которые смотрит судья
        # (k), а не число вопросов — набор прогоняется целиком. Умолчание
        # `--limit` у query равно 50 (для выдачи это норма), поэтому опираться
        # на него нельзя: судья смотрел бы в десять раз больше хитов, чем
        # объявлено, и попадание считалось бы по другому k.
        given = getattr(args, "limit", None)
        return fc.op_bench_run(
            path=str(getattr(args, "file", "") or ""),
            k=int(given) if given is not None and int(given) != 50 else 5,
            baseline=str(getattr(args, "baseline", "") or ""),
            split=str(getattr(args, "split", "") or "dev"),
            seed=int(getattr(args, "seed", 0) or 0),
            read_position=int(getattr(args, "read_position", 1) or 1),
        )
    if op == "quality_pair":
        # Парный прогон по ФИКСИРОВАННЫМ кейсам (X4). От `quality_diff` отличается
        # предметом: там показатели индекса и отказ от вердикта между ревизиями,
        # здесь те же вопросы дважды и вердикт по кейсам.
        return fc.op_quality_pair(
            from_run=int(getattr(args, "from_run", 0) or 0),
            to_run=int(getattr(args, "to_run", 0) or 0),
            reruns=getattr(args, "reruns", "") or None,
        )
    if op == "quality_trace":
        return fc.op_quality_trace(
            action=getattr(args, "trace_action", None) or "list",
            case_id=getattr(args, "case_id", None) or "",
            trace_id=int(getattr(args, "trace_id", 0) or 0),
            session=getattr(args, "session", None) or "",
            label=getattr(args, "label", None) or "")
    if op == "quality_prune":
        # Умолчание — сухой прогон: удаление журнала необратимо, и «нажал
        # enter» не должно его выполнять. Удаляет только вместе с --confirm.
        raw_dry = getattr(args, "dry_run", None)
        raw_keep = getattr(args, "keep", None)
        return fc.op_quality_prune(
            # `None` — «сколько оставить, решает предел журнала»: умолчание
            # выводится из `QUALITY_RUN_SOFT_LIMIT`, а не задано вторым числом.
            keep=None if raw_keep is None else int(raw_keep),
            # None — «флаг не указан»: у прореживания это сухой прогон.
            dry_run=True if raw_dry is None else bool(raw_dry),
            confirm=bool(getattr(args, "confirm", False)),
        )
    # --- инварианты (возможность invariant-pin, уровень pro) ---
    # Проба передаётся JSON-строкой, а не десятком флагов: у пяти видов пробы
    # разные поля, и общий набор флагов сделал бы неверное сочетание возможным.
    # Проверка объявления — на пине, с машинным кодом причины.
    if op == "invariant_pin":
        return fc.op_invariant_pin(
            key=getattr(args, "key", "") or "",
            statement=getattr(args, "statement", "") or (args.text or ""),
            probe=getattr(args, "probe", "") or "",
            source=getattr(args, "provenance", "") or "",
            anchor=getattr(args, "anchor", "") or "",
            reason=getattr(args, "reason", "") or "",
        )
    if op == "invariant_release":
        return fc.op_invariant_release(
            key=getattr(args, "key", "") or "",
            reason=getattr(args, "reason", "") or "",
            anchor=getattr(args, "anchor", "") or "",
        )
    if op == "invariant_unpin":
        return fc.op_invariant_unpin(
            key=getattr(args, "key", "") or "",
            mode=getattr(args, "unpin_mode", "") or "release",
            reason=getattr(args, "reason", "") or "",
            reindex=bool(getattr(args, "reindex", False)),
        )
    if op == "invariant_list":
        return fc.op_invariant_list(
            include_retired=bool(getattr(args, "include_retired", False)),
        )
    if op == "invariant_verify":
        return fc.op_invariant_verify(
            reindex=bool(getattr(args, "reindex", False)),
            record=not bool(getattr(args, "no_record", False)),
        )
    if op == "invariant_mutation":
        raw_paths = getattr(args, "paths", "") or ""
        return fc.op_invariant_mutation(
            action=getattr(args, "mutation_action", "") or "begin",
            mutation_id=getattr(args, "mutation_id", "") or "",
            paths=[item.strip() for item in str(raw_paths).split(",") if item.strip()],
            note=getattr(args, "note", "") or "",
            reindex=bool(getattr(args, "reindex", False)),
            on_violation=getattr(args, "on_violation", "") or "rollback",
        )
    # --- память фактов (возможность memory-facts, уровень pro) ---
    if op == "fact_store":
        confidence = getattr(args, "confidence", None)
        return fc.op_fact_store(
            subject=getattr(args, "subject", "") or "",
            predicate=getattr(args, "predicate", "") or "",
            value=getattr(args, "value", "") or (args.text or ""),
            namespace=(getattr(args, "namespace", "") or "default"),
            confidence=1.0 if confidence is None else float(confidence),
            ttl_days=(None if getattr(args, "ttl_days", None) is None
                      else int(args.ttl_days)),
            ttl_class=getattr(args, "ttl_class", "") or "",
            tags=getattr(args, "tags", "") or "",
            path=getattr(args, "path", None) or "",
            task=getattr(args, "task", "") or "",
            source_kind=getattr(args, "fact_source_kind", "") or "",
            source_ref=getattr(args, "fact_source_ref", "") or "",
            stated_at=float(getattr(args, "fact_stated_at", None) or 0.0),
            author=getattr(args, "fact_author", "") or "",
            importance=int(getattr(args, "importance", 5) or 5),
            reason=getattr(args, "reason", "") or "",
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_recall":
        return fc.op_fact_recall(
            query=args.text or getattr(args, "name", None) or "",
            namespace=getattr(args, "namespace", "") or "",
            tags=getattr(args, "tags", "") or "",
            include_expired=bool(getattr(args, "include_expired", False)),
            include_pending=bool(getattr(args, "include_pending", False)),
            limit=args.limit,
            order_by=getattr(args, "order_by", "updated") or "updated",
            min_confidence=float(getattr(args, "min_confidence", None) or 0.0),
            as_of=str(getattr(args, "asof", "") or ""),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_recall_many":
        return fc.op_fact_recall_many(
            scopes=str(getattr(args, "scopes", "") or ""),
            query=args.text or getattr(args, "name", None) or "",
            namespace=getattr(args, "namespace", "") or "",
            tags=getattr(args, "tags", "") or "",
            include_expired=bool(getattr(args, "include_expired", False)),
            include_pending=bool(getattr(args, "include_pending", False)),
            limit=args.limit,
            order_by=getattr(args, "order_by", "updated") or "updated",
            min_confidence=float(getattr(args, "min_confidence", None) or 0.0),
            as_of=str(getattr(args, "asof", "") or ""),
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_replace":
        confidence = getattr(args, "confidence", None)
        return fc.op_fact_replace(
            fact_id=getattr(args, "fact_id", "") or "",
            value=getattr(args, "value", "") or (args.text or ""),
            reason=getattr(args, "reason", "") or "",
            # None — параметр не указан: достоверность и срок жизни НЕ меняются.
            confidence=None if confidence is None else float(confidence),
            ttl_days=getattr(args, "ttl_days", None),
            expected_version=(int(getattr(args, "expected_version", 0) or 0) or None),
            importance=getattr(args, "importance", None),
            valid_to=str(getattr(args, "valid_to", "") or ""),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_observe":
        return fc.op_fact_observe(
            fact_id=getattr(args, "fact_id", "") or "",
            source_kind=getattr(args, "fact_source_kind", "") or "",
            source_ref=getattr(args, "fact_source_ref", "") or "",
            stated_at=float(getattr(args, "fact_stated_at", None) or 0.0),
            author=getattr(args, "fact_author", "") or "",
            note=getattr(args, "note", None) or getattr(args, "reason", "") or "",
            expected_version=(int(getattr(args, "expected_version", 0) or 0) or None),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_forget":
        return fc.op_fact_forget(
            fact_id=getattr(args, "fact_id", "") or "",
            reason=getattr(args, "reason", "") or "",
            expected_version=(int(getattr(args, "expected_version", 0) or 0) or None),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_approve":
        return fc.op_fact_approve(
            fact_id=getattr(args, "fact_id", "") or "",
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "")
    if op == "fact_reject":
        return fc.op_fact_reject(
            fact_id=getattr(args, "fact_id", "") or "",
            reason=getattr(args, "reason", "") or "",
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "")
    if op == "fact_consolidate":
        return fc.op_fact_consolidate(
            candidates=getattr(args, "candidates", "") or "",
            dry_run=not bool(getattr(args, "apply", False)),
            max_outputs=int(getattr(args, "max_outputs", 3) or 3),
            confirm_derived_depth=bool(getattr(args, "confirm_derived_depth", False)),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "")
    if op == "fact_history":
        return fc.op_fact_history(
            fact_id=getattr(args, "fact_id", "") or "",
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "")
    if op == "fact_neighbors":
        return fc.op_fact_neighbors(
            fact_id=getattr(args, "fact_id", "") or "",
            depth=int(getattr(args, "depth", 1) or 1),
            include_pending=bool(getattr(args, "include_pending", False)),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "")
    if op == "fact_asof":
        return fc.op_fact_asof(
            at=str(getattr(args, "asof", "") or ""),
            namespace=getattr(args, "namespace", "") or "",
            subject=getattr(args, "subject", "") or "",
            predicate=getattr(args, "predicate", "") or "",
            limit=int(getattr(args, "limit", 50) or 50),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_timeline":
        return fc.op_fact_timeline(
            fact_id=getattr(args, "fact_id", "") or "",
            namespace=getattr(args, "namespace", "") or "",
            subject=getattr(args, "subject", "") or "",
            predicate=getattr(args, "predicate", "") or "",
            limit=int(getattr(args, "limit", 50) or 50),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_supersede":
        confidence = getattr(args, "confidence", None)
        return fc.op_fact_supersede(
            fact_id=getattr(args, "fact_id", "") or "",
            value=getattr(args, "value", "") or (args.text or ""),
            reason=getattr(args, "reason", "") or "",
            valid_to=str(getattr(args, "valid_to", "") or ""),
            confidence=None if confidence is None else float(confidence),
            ttl_days=getattr(args, "ttl_days", None),
            expected_version=(int(getattr(args, "expected_version", 0) or 0) or None),
            importance=getattr(args, "importance", None),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_contradictions":
        return fc.op_fact_contradictions(
            namespace=getattr(args, "namespace", "") or "",
            subject=getattr(args, "subject", "") or "",
            min_confidence=float(getattr(args, "min_confidence", None) or 0.8),
            limit=int(getattr(args, "limit", 200) or 200),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_export":
        return fc.op_fact_export(
            namespace=getattr(args, "namespace", "") or "",
            subject=getattr(args, "subject", "") or "",
            fact_id=getattr(args, "fact_id", "") or "",
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "fact_erase":
        return fc.op_fact_erase(
            fact_id=getattr(args, "fact_id", "") or "",
            subject=getattr(args, "subject", "") or "",
            namespace=getattr(args, "namespace", "") or "",
            reason=getattr(args, "reason", "") or "",
            confirm=bool(getattr(args, "confirm", False)),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "",
        )
    if op == "source_add":
        return fc.op_source_add(
            kind=getattr(args, "source_kind_arg", "") or getattr(args, "kind", "") or "",
            locator=getattr(args, "locator", "") or "",
            consent_ref=getattr(args, "consent_ref", "") or "",
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "")
    if op == "source_import":
        return fc.op_source_import(
            source_id=getattr(args, "source_id", "") or "",
            limit=int(getattr(args, "limit", 0) or 0),
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "")
    if op == "source_status":
        return fc.op_source_status(
            source_id=getattr(args, "source_id", "") or "",
            scope_id=getattr(args, "scope_id", "") or "",
            cross_scope=getattr(args, "cross_scope", "") or "")
    # --- каталог навыков (возможность skills-catalog, уровень pro) ---
    if op == "skill_catalog":
        return fc.op_skill_catalog()
    if op == "skill_load":
        return fc.op_skill_load(
            name=args.name or "",
            offset=int(getattr(args, "offset", 0) or 0),
            limit=int(getattr(args, "chars", 0) or 0),
        )
    if op == "skill_reference":
        return fc.op_skill_reference(
            name=args.name or "",
            file=getattr(args, "file", "") or "",
        )
    # --- обмен навыками (skills-mcp — community, skill-exchange — pro) ---
    if op == "skill_sources":
        return fc.op_skill_sources(extra=getattr(args, "skill_dir", "") or "")
    if op == "skill_entry":
        return fc.op_skill_entry(uri=getattr(args, "uri", "") or "")
    if op == "skill_export":
        return fc.op_skill_export(
            bundle=getattr(args, "bundle", "") or "",
            source=getattr(args, "skill_source", "") or "",
            skills=getattr(args, "skills", "") or "",
            instructions=getattr(args, "instructions", "") or "",
            out=getattr(args, "out", "") or "",
            agent_id=getattr(args, "agent_id", "") or "",
            agent_name=getattr(args, "agent_name", "") or "",
            agent_body=getattr(args, "agent_body", "") or "",
            extra=getattr(args, "skill_dir", "") or "",
            http_catalog=bool(getattr(args, "http_catalog", False)),
            base_url=getattr(args, "base_url", "") or "",
        )
    if op == "skill_import":
        return fc.op_skill_import(
            bundle=getattr(args, "bundle", "") or "",
            to=getattr(args, "to", "") or "",
            materialize=bool(getattr(args, "materialize", False)),
            on_conflict=getattr(args, "on_conflict", "skip") or "skip",
            project=bool(getattr(args, "project_dir", False)),
            with_agent=bool(getattr(args, "with_agent", True)),
            dry_run=not bool(getattr(args, "apply", False)),
        )
    if op == "skill_verify":
        return fc.op_skill_verify(bundle=getattr(args, "bundle", "") or "")
    if op == "skill_sign":
        return fc.op_skill_sign(
            bundle=getattr(args, "bundle", "") or "",
            key=getattr(args, "signing_key", "") or "",
        )
    raise SystemExit(EXIT_USAGE)


def cmd_db(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Сбор структуры живых баз и примеров строк (ФТ слоя баз).

    Отдельная команда: база меняется независимо от кода, и индексировать её при
    каждом прогоне корпуса значило бы платить временем за неизменное. Настройки —
    в `catalog/db_access.json`, который исключён из корпуса (значение доступа не
    попадает в индекс).
    """
    from . import db_access as access_mod
    from . import db_collect as collect_mod
    from .embeddings import Embedder
    from .lexvec import LexVecStore
    from .revisions import ControlStore, GraphWriter

    access = access_mod.DbAccessStore().load()
    if args.dialect:
        access.dialect = args.dialect
    if args.enabled is not None:
        access.enabled = args.enabled
    if args.samples is not None:
        access.samples_enabled = args.samples

    if args.probe_only:
        result = collect_mod.probe(access)
        # Вывод пробы печатается отдельно, а не через `_print`: тот рассчитан на
        # конверт операции (ревизия, режим, происхождение), а проба возвращает
        # простой ответ сервера. Первая редакция передавала его в `_print` и
        # печатала строку «[None] rev=None capability=None» — измерено.
        if args.json:
            _print(result, True)
        else:
            if result.get("ok"):
                print(f"подключение работает: {result.get('dialect')}, "
                      f"сервер {result.get('server')}")
                print(f"  баз видно: {result.get('databases')}; "
                      f"источник доступа: {result.get('source')}; "
                      f"клиент: {result.get('client')}")
            else:
                print(f"подключение не работает: {result.get('reason')}")
                if result.get("action"):
                    print(f"  что сделать: {result.get('action')}")
        return EXIT_OK if result.get("ok") else EXIT_ERROR

    if not access.enabled and args.enabled is None:
        print("сбор баз выключен: включите его в панели (раздел «Базы данных») "
              "или флагом --enabled")
        return EXIT_USAGE

    collected = collect_mod.collect(access, with_samples=args.samples)
    if collected.get("result") is None:
        # Сбор не состоялся: причина печатается словами, а не конвертом.
        if args.json:
            _print(collected, True)
        else:
            print(f"сбор не выполнен: {collected.get('reason')}")
            if collected.get("action"):
                print(f"  что сделать: {collected.get('action')}")
        return EXIT_ERROR

    result = collected["result"]
    if args.json:
        _print(result.to_dict(), True)
    else:
        data = result.to_dict()
        print(f"сбор структуры: баз {data['databases']}, таблиц {data['tables']}, "
              f"колонок {data['columns']}, представлений {data['views']}, "
              f"связей {data['relations']}")
        print(f"отпечаток структуры: {collected['fingerprint'][:16]}…")
        print(f"примеров собрано: {len(collected.get('samples') or {})}"
              + ("" if collected.get("samples_wanted") else " (сбор примеров выключен)"))
        for note in (collected.get("notes") or [])[:5]:
            print(f"  · {note}")
        for problem in (collected.get("errors") or [])[:5]:
            print(f"  ! {problem}")

    # Запись идёт в АКТИВНУЮ ревизию: слой баз — часть того же индекса, а не
    # отдельное хранилище. Иначе операции не увидели бы структуру.
    from .facade import Facade

    facade = Facade(cfg, tool="cli", telemetry=False, watch=False)
    try:
        rev = facade.current_rev()
    finally:
        facade.close()
    if not rev:
        print("в корпусе нет ревизии: сначала выполните index")
        return EXIT_ERROR

    graph = GraphWriter(cfg)
    control = ControlStore(cfg)
    lex = LexVecStore(cfg)
    embedder = Embedder(cfg, allow_download=False)
    try:
        stats = collect_mod.write(access, rev, collected, graph, lex, embedder,
                                  control=control.conn)
    finally:
        try:
            lex.close()
        except Exception:
            pass
        control.close()
    print(f"записано в индекс под ревизию {rev}: таблиц {stats['graph']['tables']}, "
          f"связей {stats['graph']['relations']}, закрытых колонок "
          f"{stats['graph']['sensitive_columns']}, чанков {stats['lexvec']['chunks']}")
    # Факт отпечатка печатается отдельно: «структура записана» и «отпечаток
    # записан» — разные записи в разные хранилища, и расходились они молча.
    if stats["graph"].get("fingerprint_stored"):
        print(f"отпечаток структуры записан: db_fingerprint:{rev} = "
              f"{collected['fingerprint'][:16]}…")
    else:
        print("ВНИМАНИЕ: отпечаток структуры НЕ записан — сторож свежести "
              "не увидит изменения структуры")
    if not args.json:
        print("подсказка: структура смотрится операциями db_schema, db_table, "
              "db_relations, db_sample, db_drift, db_cross; замысел — "
              "query contract_drift")
    return EXIT_OK


def cmd_usage(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Статистика использования RAGRAF: журнал обращений и оценка эффекта.

    Отвечает на вопрос заказчика «сколько было обращений и какую пользу они дали».
    Все величины по токенам и строкам — ОЦЕНКА (помечается в выводе), числа
    обращений и фактов — измеренные.
    """
    from .facade import Facade

    facade = Facade(cfg, tool="cli", agent=_agent_from_env()[0],
                    agent_kind=_agent_from_env()[1], task=_task_from_env())
    try:
        if args.reset:
            n = facade.telemetry.reset()
            print(f"журнал обращений очищен: удалено записей {n}")
            return 0

        # usage-agent-filter-flag: имя агента проверяется явно. Раньше
        # неизвестное имя молча давало нули, и агент записывал «usage не
        # принимает --agent-name» (замер A/B 23.12.2026); рядом с --agent
        # соседствуют --agent-id/--agent-name/--agent-body из skill_export,
        # поэтому справка называет пример и есть алиас --agent-name.
        _agent_filter = getattr(args, "agent", None)
        if _agent_filter and not args.reset:
            _known_all = facade.usage_summary(agent=None, agent_kind=None,
                                               task=None).get("by_agent") or []
            _known = {str(r.get("agent") or "") for r in _known_all}
            _by_low = {a.lower(): a for a in _known if a}
            if _agent_filter not in _known and _agent_filter.lower() in _by_low:
                _agent_filter = _by_low[_agent_filter.lower()]
            elif _agent_filter not in _known and _agent_filter != "unknown":
                _list = ", ".join(sorted(a for a in _known if a)) or "(журнал пуст)"
                print(f"ОШИБКА: агент {_agent_filter!r} не найден в журнале; "
                      f"известные агенты: {_list}", file=sys.stderr)
                print("подсказка: фильтр по имени — `usage --agent <имя>` "
                      "(алиас --agent-name), по семейству — `--agent-kind "
                      "autoclaw|external|internal`; без фильтра — `usage`",
                      file=sys.stderr)
                return EXIT_USAGE
        summary = facade.usage_summary(
            agent=_agent_filter,
            agent_kind=getattr(args, "agent_kind", None),
            task=getattr(args, "task", None),
        )
        if getattr(args, "json", False):
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return EXIT_OK
        rev = facade.current_rev()
        print(f"проект: {cfg.project} | ревизия индекса: {rev}")
        # Фильтр печатается явно: без этого читатель не отличит общую
        # статистику от отфильтрованной по конкретному агенту.
        flt = summary.get("filter") or {}
        if flt.get("agent") or flt.get("agent_kind") or flt.get("task"):
            parts = []
            if flt.get("agent"):
                parts.append(f"агент={flt['agent']}")
            if flt.get("agent_kind"):
                parts.append(f"семейство={flt['agent_kind']}")
            if flt.get("task"):
                parts.append(f"задача={flt['task']}")
            print(f"фильтр: {', '.join(parts)}")
        else:
            print("фильтр: нет (все агенты, все задачи)")
        print(f"сессий использования: {summary['sessions_total']}"
              + (f" из {summary['sessions_total_all']} всего"
                 if summary.get("sessions_total_all", 0) != summary["sessions_total"]
                 else ""))
        print(f"всего обращений к операциям: {summary['calls_total']}")
        print(f"  ошибок: {summary['errors']}")
        print(f"фактов получено: {summary['facts_total']}, из них со ссылкой path:line: "
              f"{summary['facts_with_span']} ({summary['verifiable_ratio']:.1%})")
        print(f"  retrieval_facts: {summary.get('retrieval_facts', 0)}, со ссылкой "
              f"{summary.get('retrieval_facts_with_span', 0)} "
              f"(span_ratio {float(summary.get('span_ratio') or 0):.1%}); "
              f"diagnostic_items (отчёты index_status/task_stats/…): "
              f"{summary.get('diagnostic_items', 0)} — НЕ найденные факты")
        print(f"объём ответов: {summary['result_chars_total']} символов "
              f"(~{summary['est_tokens_total']} токенов, ОЦЕНКА)")
        print(f"  replacing_output_chars (факт вывода заменяющих вызовов, "
              f"SUM(result_chars) WHERE replaces=1): "
              f"{summary.get('replacing_output_chars', summary.get('result_chars_replacing_reading', 0))} символов "
              f"(~{summary['est_tokens_replacing_reading']} токенов, "
              f"~{summary['est_lines_not_read']} строк — ОЦЕНКА, replacing_output_chars / 45)")
        print(f"    проверенных замен {summary.get('replaces_verified', 0)} "
              f"(заявлено {summary.get('replaces_claimed', 0)}, "
              f"{summary.get('replacing_output_chars_claimed', 0)} символов; "
              f"пустой ответ в проверенный счётчик не входит)")
        print(f"  replaces_candidates_chars (кандидаты, SUM(replaces_chars)): "
              f"{summary.get('replaces_candidates_chars', 0)} символов — НЕ факт экономии")
        # Метрики эффекта (P2-4). Печатаются отдельной строкой, потому что по
        # ним принимают решение «индекс окупается»: доля вызовов с фактами,
        # честные «не найдено» и ответы с пометкой устаревания.
        print(f"эффект: попаданий {summary.get('hit_rate', 0):.1%} "
              f"({summary.get('calls_with_facts', 0)} из "
              f"{summary.get('retrieval_calls', summary['calls_total'])} retrieval-вызовов; "
              f"диагностика не входит, факт — со ссылкой path:line), "
              f"среднее время {summary.get('avg_ms', 0)} мс, "
              f"p95 {summary.get('p95_ms') if summary.get('p95_ms') is not None else '—'} мс "
              f"(nearest-rank), "
              f"«не найдено» {summary.get('misses', 0)}, "
              f"устаревших ответов {summary.get('stale_served', 0)}")
        last30 = summary.get("last30") or {}
        if last30 and not last30.get("error"):
            print(f"за 30 дней: обращений {last30.get('calls', 0)}, "
                  f"фактов {last30.get('facts', 0)}, "
                  f"строк не читалось ~{last30.get('lines', 0)} (ОЦЕНКА)")
        # memory-telemetry-fields (27.12.2026): блок памяти — поля и агрегаты
        # по журналу фактов; значения фактов и секреты сюда не попадают.
        memory = summary.get("memory") or {}
        if memory:
            mem_recall = memory.get("recall") or {}
            print(f"память (fact_*): вызовов {memory.get('calls', 0)}; "
                  f"recall {mem_recall.get('calls', 0)} "
                  f"(пустых {mem_recall.get('empty', 0)} из "
                  f"{mem_recall.get('answered', 0)} отвеченных, "
                  f"доля пустых {float(mem_recall.get('empty_rate') or 0):.1%}), "
                  f"p95 {mem_recall.get('p95_ms') if mem_recall.get('p95_ms') is not None else '—'} мс")
            _codes = memory.get("refused_by_code") or {}
            if _codes:
                print("  отказы по кодам: " + ", ".join(
                    f"{k} {v}" for k, v in _codes.items()))
            print(f"  скрыто истёкших (expired_hidden): "
                  f"{memory.get('expired_hidden_total') or 0}; "
                  f"извлечено (fact_store) {memory.get('extracted', 0)}, "
                  f"подтверждено (fact_observe) {memory.get('confirmed', 0)} — разные числа")
            _ttl = memory.get("ttl_classes")
            if _ttl:
                print("  классы TTL активных фактов: " + ", ".join(
                    f"{k} {v}" for k, v in _ttl.items()))

        # --- разбивка по агентам ---
        # Ответ на вопрос «какой агент использовал RAGRAF»: без этой
        # таблицы видна только общая цифра, а она не различает агентов.
        by_agent = summary.get("by_agent") or []
        if by_agent:
            print()
            print("по агентам:")
            print(f"  {'агент':<16} {'семейство':<11} {'сессий':>7} "
                  f"{'вызовов':>8} {'фактов':>7} {'символов':>9} "
                  f"{'ошибок':>7}")
            for row in by_agent:
                print(f"  {str(row['agent'])[:16]:<16} "
                      f"{str(row['agent_kind'])[:11]:<11} "
                      f"{row['sessions']:>7} {row['calls']:>8} "
                      f"{row['facts']:>7} {row['chars']:>9} "
                      f"{row['errors']:>7}")
        # ACCESS-VIEW-PATCH
        # Разрез по выданному доступу: владелец спрашивает не только «какой
        # агент», но и «по какому праву доступа работали». Записи без доступа —
        # отдельная строка: это не потеря данных, а вызовы без выданного доступа
        # (CLI, прежние журналы, тесты).
        by_access = summary.get("by_access") or []
        if by_access:
            print()
            print("по выданному доступу:")
            print("  доступ                    вызовов"
                  "  успешных    с ошибкой   фактов")
            for row in by_access[:12]:
                label = str(row.get('label') or '(без доступа)')
                calls = row.get('calls', 0)
                good = row.get('ok', 0)
                bad = row.get('failed', 0)
                facts = row.get('facts', 0)
                print(f"  {label[:24]:<24} {calls:7d} {good:10d} "
                      f"{bad:11d} {facts:8d}")

        by_kind = summary.get("by_agent_kind") or []
        if by_kind:
            print()
            print("по семействам агентов:")
            for row in by_kind:
                print(f"  {row['agent_kind']:<11} агентов {row['agents']}, "
                      f"сессий {row['sessions']}, вызовов {row['calls']}, "
                      f"~{row['est_lines_not_read']} строк не читалось (оценка)")

        # --- разбивка по задачам ---
        # Это ответ на вопрос «сколько RAGRAF сделал для этой задачи»:
        # в SagaAI один вызов инструмента = отдельный процесс, поэтому
        # по сессиям задачу не собрать — нужна общая метка.
        by_task = summary.get("by_task") or []
        if by_task:
            print()
            print("по задачам:")
            print(f"  {'задача':<28} {'вызовов':>8} {'процессов':>10} "
                  f"{'фактов':>7} {'символов':>9} {'строк(оц.)':>11}")
            for row in by_task:
                name = str(row["task"])[:28]
                print(f"  {name:<28} {row['calls']:>8} "
                      f"{row['processes']:>10} {row['facts']:>7} "
                      f"{row['chars']:>9} "
                      f"{row['est_lines_not_read']:>7}")

        print()
        print("по операциям:")
        print(f"  {'операция':<14} {'вызовов':>8} {'найдено':>8} {'фактов':>7} {'со строкой':>11} "
              f"{'символов':>9} {'сред.,мс':>9}")
        for row in summary["by_op"]:
            print(f"  {row['op']:<14} {row['calls']:>8} {row['found_calls']:>8} "
                  f"{row['facts']:>7} {row['with_span']:>11} {row['chars']:>9} "
                  f"{(row['avg_ms'] or 0):>9.1f}")
        print()
        print("запросы по объектам (аргументы вызовов):")
        for row in summary.get("by_arg", []):
            if not row["arg_digest"]:
                continue
            print(f"  {row['op']:<14} {row['calls']:>4}×  {row['arg_digest']}")
        print()
        print(summary["estimate_note"])
        return 0
    finally:
        facade.close()


def cmd_init(args: argparse.Namespace) -> int:
    """Создать конфигурацию корпуса для нового проекта.

    Зачем эта команда. До неё подключить новый проект было НЕЛЬЗЯ:
    `register` требует готовый конфиг (аргумент `--project`), а создать конфиг
    было нечем. На этом споткнулся агент MD.Viewer: ему сказано
    «зарегистрировать разработку», а выполнить это нечем.

    Команда работает БЕЗ загруженного конфига: она его и создаёт.
    """
    from . import init_corpus

    root = Path(args.root)
    project = args.name or root.name
    target = Path(args.config) if args.config else None
    try:
        path, scan = init_corpus.create_config(
            root, project=project, config_path=target,
            overwrite=bool(args.force),
        )
    except FileExistsError as exc:
        print(f"{exc}", file=sys.stderr)
        return EXIT_USAGE
    except ValueError as exc:
        print(f"не удалось собрать корпус: {exc}", file=sys.stderr)
        return EXIT_ERROR

    print(f"конфигурация создана: {path}")
    print(f"  проект:  {project}")
    print(f"  корень:  {util.to_posix(scan.root)}")
    print(f"  файлов:  {scan.total_files}")
    print(f"  объём:   {scan.total_bytes / 1024:.0f} КБ")
    print("  языки:")
    for lang, count in sorted(scan.languages.items(), key=lambda kv: -kv[1]):
        print(f"    {lang:<10} {count}")
    if scan.exclude_dirs:
        print(f"  исключено каталогов: {len(scan.exclude_dirs)} "
              f"({', '.join(sorted(scan.exclude_dirs)[:6])}"
              + ("…" if len(scan.exclude_dirs) > 6 else ")"))
    if scan.secret_patterns:
        print(f"  секретных файлов по шаблонам: {len(scan.secret_patterns)}")
    print()
    print("Дальше — проверить список include/exclude в файле, затем зарегистрировать")
    print("и проиндексировать:")
    print(f"  python tools/ragraf.py -p {util.to_posix(path)} register")
    print(f"  python tools/ragraf.py -p {util.to_posix(path)} index")
    return EXIT_OK


def cmd_register(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Зарегистрировать разработку в реестре: отдельный учёт с контрольной суммой.

    Регистрация НЕ индексирует: она фиксирует, где лежит разработка и какие
    у неё суммы СЕЙЧАС. Это позволяет отличить «заведена в реестр» от
    «проиндексирована» (у второй есть ревизия).
    """
    from . import catalog as catalog_mod
    from . import watch as watch_mod

    category = args.category or cfg.project
    # В реестр идёт фактически загруженный YAML, а не сырой `-p`: при
    # `-p <каталог>` main подменяет конфиг только для load_config, а
    # args.project остаётся каталогом — он и попадал в entry.config.
    entry = watch_mod.register_project(cfg, cfg.config_path or args.project,
                                       category=category)
    catalog = catalog_mod.Catalog()
    summary = catalog.summary()
    print(f"разработка зарегистрирована: {entry.category}")
    print(f"  корень:    {entry.root}")
    print(f"  конфиг:    {entry.config}")
    print(f"  сумма:     {entry.corpus_hash}")
    print(f"  файлов:    {entry.file_count}")
    print(f"  ревизия:   {entry.rev_id or '(ещё не индексировалась)'}")
    print(f"в реестре разработок: {summary['count']}")
    return 0


def cmd_check(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Сверить контрольную сумму и при расхождении переиндексировать.

    Это та самая проверка, которую выполняет сторож до работы агента.
    Возвращает код 0, если индекс актуален, и 0 с пометкой, если он был
    обновлён: расхождение — не ошибка, а штатная ситуация, требующая работы.
    """
    from . import watch as watch_mod

    fresh = watch_mod.check(
        cfg,
        args.category,
        auto_reindex=not args.no_reindex,
        force=True,
        use_cache=False,
    )
    print(f"разработка: {fresh.category}")
    print(f"  ревизия индекса:        {fresh.rev_id or '(нет)'}")
    print(f"  сумма корпуса сейчас:   {fresh.corpus_hash}")
    print(f"  сумма при индексации:   {fresh.expected_hash or '(нет)'}")
    changed_any = fresh.changed or bool(
        fresh.expected_config_hash and fresh.config_hash != fresh.expected_config_hash
    )
    print(f"  изменилось после индексации: {'да' if changed_any else 'нет'}")
    if fresh.changes_threshold:
        # Накопление показывается всегда: это главный показатель того,
        # насколько индекс отстал на длинной сессии.
        print(f"  правок с последней индексации: {fresh.changes_since_index} "
              f"(порог быстрой {fresh.changes_threshold}, полного пересбора {fresh.full_threshold})")
        print(f"  возраст индекса: {fresh.last_index_age_min} мин"
              + (" — ДОСТИГНУТ предел интервала" if fresh.interval_reached else ""))
    if fresh.threshold_reached:
        print(f"  достигнут порог: {fresh.threshold_reached}")
    if fresh.expected_config_hash and fresh.config_hash != fresh.expected_config_hash:
        print("  конфигурация корпуса изменилась: ревизия несопоставима с новой")
    if fresh.changed:
        print(f"  файлов: изменено {fresh.changed_files}, добавлено {fresh.added_files}, "
              f"удалено {fresh.removed_files} (всего сейчас {fresh.files_now})")
    if fresh.reindexed:
        print(f"  реиндексация выполнена: ревизия {fresh.reindex_rev} "
              f"за {fresh.reindex_seconds:.1f} с"
              + (f" (режим: {fresh.reindex_mode})" if fresh.reindex_mode else ""))
    elif changed_any and not args.no_reindex:
        print(f"  реиндексация не выполнена: {fresh.note or 'причина не указана'}")
    else:
        print("  реиндексация не требуется")
    if fresh.stale:
        print(f"  ВНИМАНИЕ: индекс устарел — {fresh.note or 'факты могут не соответствовать коду'}")
    # revision-counters-single-source: сверка счётчиков ревизии — в check.
    if fresh.rev_id:
        try:
            from . import store
            from .indexer import revision_counter_check

            g = store.connect(cfg.graph_db, readonly=True)
            c = store.connect(cfg.control_db, readonly=True)
            try:
                cc = revision_counter_check(g, c, fresh.rev_id)
            finally:
                g.close()
                c.close()
            figs = cc.get("figures") or {}
            if cc.get("ok"):
                print(f"  счётчики ревизии: файлов {figs.get('files')}, "
                      f"узлов {figs.get('nodes')}, рёбер {figs.get('edges')} "
                      f"(stated {figs.get('edges_stated')}, derived {figs.get('edges_derived')}) "
                      "— совпадают с coverage, edge_kinds и rev_history")
            else:
                print("  ВНИМАНИЕ: счётчики ревизии расходятся: "
                      + "; ".join(str(p) for p in (cc.get("problems") or [])[:3]))
        except Exception as exc:  # noqa: BLE001 — сверка не ломает check
            print(f"  счётчики ревизии не сверены: {type(exc).__name__}: {exc}")
    return 0


def cmd_catalog(args: argparse.Namespace, cfg: ProjectConfig | None = None) -> int:
    """Показать реестр разработок: раздельный учёт и состояние сумм."""
    from . import catalog as catalog_mod

    try:
        summary = catalog_mod.Catalog().summary()
    except catalog_mod.CatalogError as exc:
        print(f"ОШИБКА: {exc}")
        return 2
    print(f"разработок в реестре: {summary['count']}")
    if not summary["entries"]:
        print("  (реестр пуст; зарегистрируйте разработку командой: ragraf register)")
        return 0
    for row in summary["entries"]:
        print(f"\n  {row['category']}  ({row['project']})")
        print(f"    корень:   {row['root']}")
        print(f"    конфиг:   {row['config']}")
        # Состояние называет РАЗНИЦУ между «заведена» и «проиндексирована».
        # Без этого строка «файлов 54 235, узлов 0» читается как сломанный
        # индекс, хотя означает «индекс ещё не строился».
        state = row.get("state") or ("indexed" if row["rev_id"] else "registered")
        label = {"indexed": "проиндексирована",
                 "registered": "заведена, индекс не строился",
                 "aborted": "индекс есть, последний прогон прерван "
                            "(действует прежняя ревизия)"}.get(state, state)
        print(f"    состояние реестра: {label}")
        print(f"    ревизия:  {row['rev_id'] or '(нет)'}  capability={row['capability'] or '—'}")
        print(f"    индексация: {row['indexed_at'] or '(не выполнялась)'}")
        print(f"    сумма:    {row['corpus_hash'] or '(нет)'}")
        print(f"    размер:   файлов {row['files']}, узлов {row['nodes']}, рёбер {row['edges']}")
        if row.get("files_now") is not None:
            print(f"    файлов сейчас: {row['files_now']}")
        # Сверка суммы по каждой разработке отдельно: она отвечает, актуален
        # ли её индекс, не запуская индексацию.
        if row.get("hash_matches") is True:
            print("    состояние: индекс актуален (сумма совпадает)")
        elif row.get("hash_matches") is False:
            print("    состояние: ТРЕБУЕТСЯ РЕИНДЕКСАЦИЯ (код изменился)")
        elif row.get("check_error"):
            print(f"    состояние: проверить не удалось ({row['check_error']})")
        if row.get("config_matches") is False:
            print("    конфигурация изменилась: ревизия несопоставима")
        print(f"    прогонов записано: {row['runs']}")
        if row.get("last_run_at") or row.get("last_trigger"):
            print(f"    последний прогон: {row.get('last_run_at') or '(нет)'}  "
                  f"триггер={row.get('last_trigger') or '—'}")
        if row.get("catalog_status") == "catalog_mismatch":
            print(f"    учёт: catalog_mismatch — {row.get('catalog_note') or 'реестр разошёлся с индексом'}")
    return 0


def _lock_progress_line(row: dict) -> str:
    """Строка «на каком шаге живой прогон» для `locks` (пустая, если нет данных).

    Читает `progress.json` того корпуса, чей замок держится. Нет файла или он от
    другого pid — строка пустая: цифры чужого прогона выдать за свои нельзя.
    """
    config = str(row.get("config") or "")
    if not config:
        # Замок хранит имя корпуса, а не путь конфига: путь берём из реестра.
        # Без реестра показываем только вердикт замка — лучше молчать, чем
        # выдать проценты чужого корпуса за свои.
        try:
            from . import catalog as catalog_mod

            entry = catalog_mod.Catalog().entries().get(str(row.get("category") or ""))
            config = str((entry or {}).get("config") or "")
        except Exception:  # noqa: BLE001
            config = ""
    if not config:
        return ""
    try:
        from . import util as _util
        from .config import load as load_config

        cfg = load_config(config)
        data = _util.loads((cfg.index_dir / "progress.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — прогресс необязателен для показа замка
        return ""
    if not isinstance(data, dict) or int(data.get("pid") or 0) != int(row.get("pid") or 0):
        return ""
    parts = [f"    шаг: {data.get('stage')}"]
    if data.get("files_total"):
        parts.append(f"{data.get('files_done')}/{data.get('files_total')} файлов")
    if data.get("percent") is not None:
        parts.append(f"{data.get('percent')}%")
    if data.get("eta_sec") is not None:
        parts.append(f"осталось ~{int(data.get('eta_sec'))} с")
    return " ".join(parts)


def cmd_locks(args: argparse.Namespace) -> int:
    """Замки индексации и реестра: состояние, уборка брошенных.

    Зачем отдельная команда. Брошенный замок проявляется как «индексация уже
    выполняется другим процессом» у живого, но чужого держателя, и искать его
    глазами в `catalog/locks/` — работа без признака: имя файла — это имя
    корпуса, а не вердикт. Здесь вердикт называется: `alive` (держится живым),
    `silent` (процесс жив, но молчит дольше порога — обычно завис),
    `dead` (процесса нет), `unknown` (файл не читается).

    Уборка без `--force` трогает только `dead` и `unknown`: снять замок
    работающего прогона значит запустить вторую индексацию того же корпуса.
    """
    from . import catalog as catalog_mod

    cat = catalog_mod.Catalog()
    report = cat.lock_report()
    removed: list[dict] = []
    if args.clear:
        if args.force and not (args.reason or "").strip():
            print("[locks] --force требует --reason: принудительное снятие замка "
                  "работающего прогона — это вторжение, а не уборка", file=sys.stderr)
            return EXIT_USAGE
        removed = cat.clear_abandoned_locks(force=bool(args.force),
                                            older_than=args.older_than)
        if removed:
            left = [row for row in report if row["path"] not in {r["path"] for r in removed}]
            report = left

    if args.json:
        _print({"locks": report, "removed": removed}, True)
    else:
        if not report and not removed:
            print("[locks] замков нет: ни индексация, ни запись реестра не идут")
        for row in report:
            idle = row.get("idle_seconds")
            print(f"  {row['kind']:<8} {row['category']:<24} {row['verdict']:<7} "
                  f"pid={row['pid'] or '—'} "
                  f"молчит={'—' if idle is None else f'{idle:.0f} с'}")
            if row["verdict"] != "alive":
                print(f"    {row['reason']}")
            else:
                # Замок жив — показываем, НА КАКОМ ШАГЕ прогон: «жив» без
                # процента не отвечает на вопрос «идёт или зависло».
                line = _lock_progress_line(row)
                if line:
                    print(line)
        for row in removed:
            mark = "принудительно" if row.get("forced") else "брошенный"
            print(f"  снят ({mark}): {row['file']} — {row['reason']}")
        if args.clear and not removed:
            print("[locks] брошенных замков нет: снимать нечего")
        if any(row["verdict"] in ("silent",) for row in report):
            print("  · живой, но молчащий замок не снимается сам: проверьте процесс "
                  "и при необходимости снимите вручную с причиной (--force --reason)")
    return EXIT_OK



def cmd_server(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Живые MCP-серверы: статус и штатный перезапуск после правки кода.

    Зачем команда. Сервер — долгоживущий процесс, и правка исходников его не
    меняет: ответ несёт `code_stale`, но без способа перезапуска это отказ без
    выхода. Здесь штатный способ — по реестру, который сервер пишет при старте
    (`server_control.register`): `status` называет расхождение сборки с диском,
    `restart` завершает процесс, а клиент (AutoClaw, HARNESS) поднимает сервер
    заново. Сервер не перезапускает себя: его stdout — протокол MCP.
    """
    from . import server_control

    action = getattr(args, "server_action", "status") or "status"
    as_json = bool(getattr(args, "json", False))
    if action == "restart":
        result = server_control.restart(cfg, reason=getattr(args, "reason", "") or "")
        if as_json:
            _print({"op": "server", "action": "restart", **result}, True)
        else:
            killed = result["killed"]
            failed = result["failed"]
            print(f"[server] перезапуск: завершено {len(killed)}, ошибок {len(failed)}")
            for entry in killed:
                print(f"  завершён pid={entry['pid']} "
                      f"build={str(entry.get('build') or '')[:12]} "
                      f"corpus={entry.get('corpus')}")
            for entry in failed:
                print(f"  НЕ завершён pid={entry['pid']}: нет прав? "
                      f"повторите в консоли администратора")
            print(f"  {result['note']}")
        return EXIT_OK

    entries = server_control.scan(cfg)
    if as_json:
        _print({"op": "server", "action": "status", "servers": entries}, True)
        return EXIT_OK
    if not entries:
        print("[server] живых MCP-серверов RAGRAF не зарегистрировано.")
        print("  Если сервер запущен сборкой без реестра — перезапустите клиент "
              "(AutoClaw / HARNESS) один раз; дальше работает ragraf server restart.")
        return EXIT_OK
    stale = 0
    print(f"[server] реестр: {server_control.state_dir(cfg)}")
    for entry in entries:
        state = "жив" if entry["alive"] else "брошен"
        tail = "  ← код на диске новее: нужен перезапуск" if entry.get("stale") else ""
        if entry.get("stale"):
            stale += 1
        print(f"  pid={entry['pid']} {state} "
              f"build={str(entry.get('build') or '')[:12]} "
              f"corpus={entry.get('corpus')}{tail}")
    if stale:
        print("  штатный перезапуск: ragraf server restart  "
              "(клиент поднимет сервер заново на новом коде)")
    return EXIT_OK


def cmd_sources(args: argparse.Namespace) -> int:
    """Разрешённые корни режима «Я это ты»: список, добавление, права, секреты."""
    from .sources import SourceRegistry, SourcesError

    action = getattr(args, "action", "list")
    reg = SourceRegistry()
    try:
        if action == "add":
            root = getattr(args, "root", None) or getattr(args, "ident", None)
            if not root:
                print("[sources] не указан каталог: sources add <путь>", file=sys.stderr)
                return EXIT_USAGE
            src = reg.add(
                root,
                kind=getattr(args, "kind", None),
                priority=int(getattr(args, "priority", 0) or 0),
                note=getattr(args, "note", "") or "",
                network=bool(getattr(args, "network", False)),
            )
            if args.json:
                _print(src.to_dict(), True)
            else:
                print(f"[sources] добавлен источник id={src.id} ({src.kind})")
                print(f"  корень:    {src.root}")
                print(f"  приоритет: {src.priority}")
                print("  содержимое не читается: карта хранит только метаданные")
            return EXIT_OK
        if action in ("remove", "enable", "disable"):
            target = getattr(args, "ident", None)
            if action == "remove":
                src = reg.remove(target)
                # Строки карты удаляются вместе с доступом: держать метаданные
                # каталога, разрешение на который отозвано, нельзя.
                try:
                    from .global_map import GlobalMap
                    from .sources import CATALOG_DIR

                    if (CATALOG_DIR / "global_map.sqlite").exists():
                        gm = GlobalMap()
                        try:
                            gm.sync_sources(reg)
                        finally:
                            gm.close()
                except Exception:  # noqa: BLE001 — удаление доступа важнее чистки карты
                    pass
                if args.json:
                    _print(src.to_dict(), True)
                else:
                    print(f"[sources] удалён источник id={src.id}: {src.root}")
                    print("  файлы на диске не тронуты")
                return EXIT_OK
            src = reg.set_enabled(target, action == "enable")
            if args.json:
                _print(src.to_dict(), True)
            else:
                state = "включён" if src.enabled else "выключен"
                print(f"[sources] источник id={src.id} {state}: {src.root}")
            return EXIT_OK
        if action == "priority":
            src = reg.set_priority(getattr(args, "ident", None),
                                   int(getattr(args, "value", 0) or 0))
            if args.json:
                _print(src.to_dict(), True)
            else:
                print(f"[sources] приоритет id={src.id} = {src.priority}: {src.root}")
            return EXIT_OK
        if action == "secrets":
            from .global_map import GlobalMap
            from .sources import CATALOG_DIR

            if not (CATALOG_DIR / "global_map.sqlite").exists():
                print("карта ещё не построена: сначала выполните `map scan`")
                return EXIT_OK
            gm = GlobalMap()
            try:
                rows = gm.secret_places(getattr(args, "source", None))
            finally:
                gm.close()
            if args.json:
                _print({"count": len(rows), "places": rows}, True)
                return EXIT_OK
            print(f"[secrets] мест, исключённых по правилам: {len(rows)}")
            print("  значения не читаются и не хранятся: только путь, правило, размер")
            for row in rows:
                print(f"  {row['rel_path']}  ({row['rule']}, {row['size']} б)")
            return EXIT_OK
        # list
        rows = reg.sources()
        counts: dict[int, dict] = {}
        try:
            from .global_map import GlobalMap
            from .sources import CATALOG_DIR

            if (CATALOG_DIR / "global_map.sqlite").exists():
                gm = GlobalMap()
                try:
                    gm.sync_sources(reg)
                    counts = {int(r["id"]): r for r in gm.status()["sources"]}
                finally:
                    gm.close()
        except Exception:  # noqa: BLE001 — список не должен падать из-за карты
            counts = {}
        payload = []
        for src in rows:
            row = counts.get(src.id) or {}
            item = src.to_dict()
            item["files"] = row.get("files")
            item["secrets"] = row.get("secrets")
            item["last_scan_at"] = row.get("last_scan_at")
            item["scan_status"] = row.get("scan_status")
            payload.append(item)
        if args.json:
            _print({"count": len(rows), "sources": payload}, True)
            return EXIT_OK
        print(f"[sources] разрешённых корней: {len(rows)}")
        if not rows:
            print("  (пусто; добавьте корень командой: sources add <каталог>)")
        for item in payload:
            mark = "вкл" if item["enabled"] else "выкл"
            counts_text = (f"файлов={item['files']} секретов={item['secrets']}"
                           if item.get("files") is not None else "карта не построена")
            print(f"  id={item['id']:<3} {mark:>3}  {item['kind']:<7} приоритет={item['priority']:<4} {item['root']}")
            print(f"        {counts_text}")
            if item.get("note"):
                print(f"        {item['note']}")
        return EXIT_OK
    except SourcesError as exc:
        print(f"[sources] {exc}", file=sys.stderr)
        return EXIT_USAGE


def cmd_map(args: argparse.Namespace) -> int:
    """Карта метаданных: скан разрешённых корней и состояние хранилища."""
    from .global_map import GlobalMap
    from .sources import SourceRegistry, SourcesError

    action = getattr(args, "action", "status")
    reg = SourceRegistry()
    gm = GlobalMap()
    try:
        if action == "scan":
            gm.sync_sources(reg)
            wanted: list = []
            ident = getattr(args, "source", None)
            if ident is not None:
                src = reg.get(ident)
                if src is None:
                    print(f"[map] источник не найден: {ident}", file=sys.stderr)
                    return EXIT_USAGE
                wanted = [src]
            else:
                wanted = reg.sources(enabled_only=True)
            if not wanted:
                print("[map] нет включённых источников: добавьте командой sources add")
                return EXIT_OK
            limits = {}
            if getattr(args, "max_files", None):
                limits["max_files"] = int(args.max_files)
            if getattr(args, "max_seconds", None):
                limits["max_seconds"] = float(args.max_seconds)
            results = [gm.scan(src, limits=limits or None) for src in wanted]
            if args.json:
                _print({"scans": [r.to_dict() for r in results]}, True)
                return EXIT_OK
            for res in results:
                print(f"[map] {res.root}")
                print(f"  статус:   {res.status}")
                print(f"  файлов:   {res.files}  секретных мест: {res.secrets}  пропущено: {res.skipped}")
                print(f"  отпечаток: {res.fingerprint[:16] if res.fingerprint else '(нет)'}")
                if res.reason:
                    print(f"  причина:  {res.reason}")
                for err in res.errors[:5]:
                    print(f"  ошибка:   {err}")
            return EXIT_OK
        if action == "find":
            tokens = [t for t in str(getattr(args, "text", "") or "").split() if t]
            rows = gm.find(tokens, limit=int(getattr(args, "limit", 50) or 50))
            if args.json:
                _print({"query": tokens, "count": len(rows), "files": rows}, True)
                return EXIT_OK
            print(f"[map] найдено файлов по имени/пути: {len(rows)}")
            for row in rows:
                print(f"  {row['root']}/{row['rel_path']}  ({row['size']} б)")
            return EXIT_OK
        # status
        gm.sync_sources(reg)
        data = gm.status()
        if args.json:
            _print(data, True)
            return EXIT_OK
        print(f"[map] хранилище: {data['storage']}")
        print(f"  источников: {data['count']}, включено: {data['enabled']}, файлов: {data['files']}, секретных мест: {data['secrets']}")
        for row in data["sources"]:
            mark = "вкл" if row["enabled"] else "выкл"
            print(f"  id={row['id']:<3} {mark:>3}  файлов={row['files']:<7} секретов={row['secrets']:<4} {row['root']}")
            if row.get("last_scan_at"):
                print(f"        скан: {row['last_scan_at']}  статус: {row.get('scan_status') or '—'}")
        return EXIT_OK
    except SourcesError as exc:
        print(f"[map] {exc}", file=sys.stderr)
        return EXIT_USAGE
    finally:
        gm.close()


def cmd_route(args: argparse.Namespace) -> int:
    """Маршрут без конфига корпуса: где лежит и что отвечает.

    Отдельная команда нужна потому, что вопрос «какой индекс использовать»
    задаётся ДО выбора корпуса. `query route` остаётся для тех, у кого корпус
    уже выбран: там ответ идёт в общем конверте с ревизией и свежестью.
    """
    from .route import route

    data = route(
        getattr(args, "text", "") or "",
        limit=int(getattr(args, "limit", 10) or 10),
        verify=bool(getattr(args, "verify", True)),
    )
    if args.json:
        _print(data, True)
        return EXIT_OK
    print(f"[route] запрос: {data['query']!r}")
    print(f"  слов: {', '.join(data['tokens']) or '(нет)'}")
    print(f"  совпадений в карте: {data['map_hits']}, разработок в реестре: {data['corpora']}")
    if not data["candidates"]:
        print("  кандидатов нет")
    for cand in data["candidates"]:
        kind = "корпус" if cand["type"] == "corpus" else "источник"
        name = cand.get("category") or cand.get("root")
        print(f"\n  [{kind}] {name}  score={cand['score']:.2f}")
        if cand.get("root"):
            print(f"    корень: {cand['root']}")
        if cand.get("file_hits"):
            print(f"    файлов по запросу: {cand['file_hits']}")
        local = cand.get("local_index")
        if local:
            age = local.get("age_seconds")
            age_text = f"{(age or 0) / 3600:.1f} ч назад" if age is not None else "время неизвестно"
            print(f"    индекс: {local.get('rev_id')}  режим: {local.get('capability') or '—'}  обновлён: {age_text}")
            if local.get("fingerprint_match") is True:
                print("    отпечаток: совпадает (факты актуальны)")
            elif local.get("fingerprint_match") is False:
                print("    отпечаток: РАЗОШЁЛСЯ (факты могут быть устаревшими)")
        else:
            print("    локального индекса нет")
        for reason in cand.get("why") or []:
            print(f"    причина: {reason}")
    recommended = data.get("recommended")
    if recommended:
        print(f"\n  рекомендовано: {recommended.get('category')}  ({recommended.get('root')})")
        print("  дальше: ensure этого каталога, затем search/symbol по нему")
    for note in data.get("notes") or []:
        print(f"  примечание: {note}")
    return EXIT_OK


def cmd_ensure(args: argparse.Namespace) -> int:
    """Привести RAGRAF в соответствие проекту, из которого идёт запрос.

    Зачем отдельная команда. Сторож контрольных сумм уже работает, но только
    для выбранного корпуса: конфиг надо знать заранее. Агент, впервые
    обратившийся к новому проекту, корпуса не знал и RAGRAF не использовал.
    Эта команда закрывает разрыв: по каталогу проекта она сама находит корпус,
    актуализирует отставший индекс или создаёт новый.

    Работает с одним аргументом — каталогом, поэтому её можно вызывать
    первым шагом любой задачи, не выбирая конфиг заранее.
    """
    from . import ensure as ensure_mod

    if getattr(args, "all", False):
        # `ensure --all [--stale-only]` (этап 4 задания 11.12.2026): обойти
        # ВСЕ корпуса реестра. `--stale-only` берёт только те, чью свежесть не
        # удалось доказать дешёвой сверкой отпечатка; счётчик прогонов держит
        # очередь индексации (не больше двух на машину).
        results = ensure_mod.ensure_all(stale_only=bool(getattr(args, "stale_only", False)))
        if args.json:
            _print({"all": results}, True)
            return EXIT_OK
        print(f"корпусов в реестре: {len(results)}")
        for item in results:
            mark = "обновлён" if item.get("indexed") else "пропущен"
            print(f"  {item['corpus'][:32]:<32} {mark:<9} {item['status']:<10} {item.get('reason','')[:70]}")
        return EXIT_OK

    outcome = ensure_mod.ensure(
        Path(args.root),
        create=not args.no_create,
        index=not args.no_index,
        force_reindex=args.force,
        with_vectors=not getattr(args, "no_vectors", False),
    )
    data = outcome.to_dict()

    if args.json:
        _print(data, True)
        return EXIT_OK if data["status"] != "error" else EXIT_ERROR

    labels = {
        "actual": "индекс актуален",
        "reindexed": "индекс отставал и пересобран",
        "created": "корпус создан и проиндексирован",
        "catalog_mismatch": "индекс построен, но учёт разошёлся с индексом",
        "not_a_project": "каталог не является проектом: корпус не создавался",
        "error": "ОШИБКА",
    }
    print(f"[ensure] {labels.get(data['status'], data['status'])}")
    print(f"  каталог:    {data['root']}")
    if data["category"]:
        print(f"  разработка: {data['category']}")
    if data["config"]:
        print(f"  конфиг:     {data['config']}")
    if data["rev_id"]:
        print(f"  ревизия:    {data['rev_id']}")
    if data["files"]:
        print(f"  файлов:     {data['files']}")
    if data["reindex_mode"]:
        print(f"  режим пересбора: {data['reindex_mode']} "
              f"({data['reindex_seconds']:.1f} с)")
    if data["reason"]:
        print(f"  причина:    {data['reason']}")
    for note in data["notes"]:
        print(f"  примечание: {note}")
    if data.get("parse_warning"):
        # Отдельной строкой, а не в списке примечаний: это не деталь, а причина,
        # по которой поиску можно не верить.
        print(f"  ! РАЗБОР: {data['parse_warning']}")
    print(f"  время:      {data['seconds']:.2f} с")
    return EXIT_OK if data["status"] != "error" else EXIT_ERROR

def cmd_feedback(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Локальный черновик отчёта о пользе. Сеть не используется."""
    from . import feedback

    data = feedback.build(cfg, days=int(getattr(args, "days", 30) or 30))
    if args.json:
        _print(data, True)
        return EXIT_OK
    print(f"[feedback] черновик сохранён: {data['path']}")
    print("  ничего не отправлено: fork, ветку и PR создаёт владелец\n")
    print(data["report"])
    return EXIT_OK


def cmd_analytics(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Экспорт и удаление локальной аналитики. Сеть не используется."""
    from . import analytics

    action = str(getattr(args, "action", "export") or "export")
    if action == "delete":
        if not getattr(args, "yes", False):
            print("удаление журнала требует подтверждения: добавьте --yes\n"
                  "перед удалением создаётся резервная копия в catalog/analytics/",
                  file=sys.stderr)
            return EXIT_USAGE
        data = analytics.delete(cfg)
        if args.json:
            _print(data, True)
        else:
            print(f"[analytics] удалено вызовов: {data['deleted_calls']}, "
                  f"сессий: {data['deleted_sessions']}")
            print(f"  резервная копия: {data['backup']}")
        return EXIT_OK
    data = analytics.export(cfg, days=int(getattr(args, "days", 30) or 30),
                            out=getattr(args, "out", None))
    if args.json:
        _print(data, True)
    else:
        print(f"[analytics] экспорт сохранён: {data['path']}")
        print("  ничего не отправлено: файл локальный")
    return EXIT_OK


def cmd_status(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    from .facade import Facade

    # Идентичность обязательна: без неё каждая проверка состояния добавляла в
    # журнал запись `tool=unknown, agent=unknown` (измерено: 42 за три часа).
    fc = Facade(cfg, tool="cli", agent=_agent_from_env()[0],
                agent_kind=_agent_from_env()[1], task=_task_from_env())
    try:
        data = fc.op_index_status()
    finally:
        fc.close()
    _print(data, args.json)
    return EXIT_OK


def cmd_drop(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Удалить данные текущей ревизии из хранилищ (история сохраняется)."""
    from .revisions import ControlStore

    cs = ControlStore(cfg)
    try:
        rev = cs.current_rev()
        if not rev:
            print("активной ревизии нет")
            return EXIT_OK
        cs._purge_rev_data(rev)
        cs.conn.execute("UPDATE rev_history SET state = 'rotated' WHERE rev_id = ?", (rev,))
        cs.conn.commit()
        if cfg.rev_file.exists():
            cfg.rev_file.unlink()
        print(f"данные ревизии {rev} удалены (запись в истории сохранена)")
    finally:
        cs.close()
    return EXIT_OK


def cmd_compact(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Политика хранения `.ragraf`: план (по умолчанию) или выполнение очистки.

    Зачем команда, а не только настройка. Политика «что удаляется вместе с
    ревизией» до этого жила в коде ротации и не имела ни отчёта, ни способа
    посмотреть числа до удаления. Замер 30.10.2026: `.ragraf` занимал 26 829 МБ,
    из них 17 831 МБ — артефакты CPG ревизий, данных которых в хранилищах уже
    нет; увидеть это можно было только обходом диска.

    Порядок, который команда НЕ даёт нарушить: `--apply` без `--yes` — отказ.
    Отказ печатает, что нужно раньше: план, бэкап и согласие владельца.
    """
    from .facade import Facade

    apply = bool(getattr(args, "apply", False))
    if apply and not bool(getattr(args, "yes", False)):
        print("очистка меняет диск необратимо и требует подтверждения:\n"
              "  1) `ragraf compact --plan` — числа до;\n"
              "  2) копия .ragraf вне дерева (бэкап);\n"
              "  3) `ragraf compact --apply --yes`.", file=sys.stderr)
        return EXIT_USAGE
    vacuum: bool | None = None
    if bool(getattr(args, "vacuum", False)):
        vacuum = True
    if bool(getattr(args, "no_vacuum", False)):
        vacuum = False
    fc = Facade(cfg, tool="cli", agent=_agent_from_env()[0],
                agent_kind=_agent_from_env()[1], task=_task_from_env())
    try:
        data = fc.op_compact(apply=apply, vacuum=vacuum,
                             retain=getattr(args, "retain", None))
    finally:
        fc.close()
    if args.json:
        _print(data, True)
        return EXIT_OK if data.get("found") else EXIT_ERROR
    _print_compact(data, apply)
    return EXIT_OK if data.get("found") else EXIT_ERROR


def _print_compact(answer: dict, applied: bool) -> None:
    """Печать ответа `compact`: числа до/после и что именно удалено."""
    if answer.get("error"):
        print(f"[compact] ОТКАЗ: {answer['error']}", file=sys.stderr)
        return
    result = answer.get("result") or {}
    if applied:
        before = result.get("before") or {}
        after = result.get("after") or {}
        print(f"[compact] очистка выполнена за {result.get('seconds')} с")
        for label in ("graph", "lexvec", "control", "cpg"):
            one = before.get(label) or {}
            two = after.get(label) or {}
            freed = (result.get("freed_mb") or {}).get(label)
            print(f"  {label:8s} {one.get('mb')} МБ → {two.get('mb')} МБ "
                  f"(освобождено {freed} МБ)")
        print(f"  всего освобождено: {result.get('freed_total_mb')} МБ")
        active = result.get("active") or {}
        print(f"  активная ревизия: {active.get('rev')} — числа до {active.get('before')}, "
              f"после {active.get('after')}")
        rows = result.get("removed_rows") or {}
        for label, counters in rows.items():
            total = sum(int(v) for v in counters.values())
            print(f"  строк удалено из {label}: {total} ({len(counters)} таблиц)")
        cpg = result.get("cpg_removed") or {}
        print(f"  артефактов CPG удалено: файлов {cpg.get('bins')}, каталогов Joern "
              f"{cpg.get('workspaces')}, выгрузок {cpg.get('exports')}")
        temp = result.get("temp_removed") or {}
        print(f"  временных файлов удалено: {temp.get('files')}")
        for label, item in (result.get("vacuum") or {}).items():
            if item.get("ran"):
                print(f"  VACUUM {label}: {item.get('before_mb')} → {item.get('after_mb')} МБ "
                      f"за {item.get('seconds')} с")
            else:
                print(f"  VACUUM {label}: не выполнялся — {item.get('reason')}")
        left = result.get("orphans_left") or []
        print(f"  хвоста ротации осталось: {len(left)} ревизий"
              + (f" ({', '.join(left[:5])})" if left else ""))
        return

    policy = result.get("policy") or {}
    print(f"[compact] план, ничего не изменено — {result.get('project')} "
          f"({result.get('root')})")
    print(f"  политика: хранить ревизий {policy.get('retain_revs')}, артефактов CPG "
          f"{policy.get('storage_keep_cpg_revs')} ревизий, предел tmp "
          f"{policy.get('storage_tmp_max_mb')} МБ, возраст {policy.get('storage_tmp_age_hours')} ч, "
          f"порог VACUUM {policy.get('storage_vacuum_free_percent')} %")
    print(f"  ревизий в хранилищах: {result.get('revisions_in_stores')}; "
          f"хранятся: {', '.join(result.get('revisions_kept') or [])}")
    # Незапечатанные ревизии — данные прерванных прогонов: их не читает никто, и без этой
    # строки уборка выглядела бы как «удалить старую историю» (замер 23.11.2026:
    # прерванная ревизия оставалась навсегда, 3 604 строки переживали успешный прогон).
    unsealed = result.get("revisions_unsealed") or []
    if unsealed:
        print(f"  прерванных прогонов в хранилищах: {len(unsealed)} "
              f"({', '.join(unsealed[:5])}{'…' if len(unsealed) > 5 else ''}) — "
              f"их данные подлежат удалению, читать их нельзя")
    for label, entry in (result.get("stores") or {}).items():
        print(f"  {label:8s} {entry.get('mb')} МБ "
              f"(свободных страниц {entry.get('free_mb')} МБ)")
    cpg = result.get("cpg") or {}
    print(f"  cpg      {cpg.get('mb')} МБ: файлов CPG {cpg.get('bins')}, каталогов Joern "
          f"{cpg.get('workspaces')}, выгрузок {cpg.get('exports')}, tmp "
          f"{round(int(cpg.get('tmp_bytes') or 0) / 1_048_576, 1)} МБ")
    orphans = result.get("orphans") or {}
    print(f"  хвост ротации: {orphans.get('revisions')} ревизий, "
          f"{orphans.get('rows_total')} строк — {orphans.get('rows')}")
    temp = result.get("temp") or {}
    print(f"  временные выгрузки старше {temp.get('age_hours')} ч: {temp.get('files')} файлов; "
          f"временные каталоги сверх предела: "
          f"{round(int(temp.get('overflow_bytes') or 0) / 1_048_576, 1)} МБ")
    print(f"  артефактов CPG к удалению: {cpg.get('remove_revs')} ревизий, "
          f"{cpg.get('remove_mb')} МБ")
    for label, needed in (result.get("vacuum") or {}).items():
        reason = (result.get("vacuum_reason") or {}).get(label, "")
        print(f"  VACUUM {label}: {'да' if needed else 'нет'} — {reason}")
    print(f"  предполагается освободить: "
          f"{round(int(result.get('delete_bytes') or 0) / 1_048_576, 1)} МБ "
          f"(строки вернёт только VACUUM)")
    print("  выполнение: `ragraf compact --apply --yes` после бэкапа")


def cmd_selftest(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Самопроверка окружения: зависимости, парсер, вектор, инструменты."""
    from .pipeline import collect_extractor_versions

    versions = collect_extractor_versions(cfg)
    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "ok": ok, "detail": detail})

    add("python", True, versions.get("python", "?"))
    add("tree_sitter", versions.get("tree_sitter") != "MISSING", versions.get("tree_sitter", "?"))
    add("php_grammar", versions.get("tree_sitter_php_grammar") == "available",
        versions.get("tree_sitter_php_grammar", "?"))
    add("sqlite_vec", versions.get("sqlite_vec") != "MISSING", versions.get("sqlite_vec", "?"))
    add("fastembed", versions.get("fastembed") != "MISSING", versions.get("fastembed", "?"))
    add("tiktoken", versions.get("tiktoken") != "MISSING", versions.get("tiktoken", "?"))

    # FTS5 и загрузка расширений
    import sqlite3

    conn = sqlite3.connect(":memory:")
    fts = conn.execute("SELECT sqlite_compileoption_used('ENABLE_FTS5')").fetchone()[0]
    add("fts5", bool(fts), "ENABLE_FTS5=1" if fts else "FTS5 недоступен")
    conn.close()

    # vec0 в реальном соединении
    from . import store as st

    probe = st.connect(cfg.ragraf_dir / "selftest.sqlite")
    ok_vec = st.try_load_extension(probe, "vec0")
    add("vec0_loadable", ok_vec, "sqlite-vec загружен" if ok_vec else "расширение не загружено")
    probe.close()
    try:
        (cfg.ragraf_dir / "selftest.sqlite").unlink(missing_ok=True)
    except OSError:
        pass

    add("joern", versions.get("joern") != "MISSING", versions.get("joern", "?"))
    add("java", versions.get("java") != "MISSING", versions.get("java", "?"))

    from .embeddings import Embedder

    emb = Embedder(cfg)
    status = emb.status()
    add("embedding_model", status.available, status.reason or f"{status.model} доступна")

    data = {"op": "selftest", "version": __version__, "checks": checks,
            "versions": versions, "all_ok": all(c["ok"] for c in checks)}
    if args.json:
        print(util.dumps(data, indent=2))
    else:
        print(f"RAGRAF {__version__} — самопроверка")
        for c in checks:
            mark = "OK  " if c["ok"] else "НЕТ "
            print(f"  [{mark}] {c['check']:<18} {c['detail']}")
        print(f"  версии: {util.dumps({k: v for k, v in versions.items() if k not in ('python',)})}")
        print(f"  итог: {'всё доступно' if data['all_ok'] else 'есть недоступные компоненты (не критично для базового слоя)'}")
    return EXIT_OK


# --------------------------------------------------------------------------
# Разбор аргументов
# --------------------------------------------------------------------------



def cmd_secrets(args: argparse.Namespace) -> int:
    """Хранилище секретов: значения, права агентов, аудит.

    Значение НИКОГДА не берётся из аргумента командной строки: аргумент виден
    в истории оболочки и в списке процессов. Источники — stdin (по умолчанию),
    переменная окружения или файл.
    """
    import json as _json

    from . import vault as vault_mod
    from . import vault_ops

    action = str(getattr(args, "action", None) or "list")
    actor = vault_ops.cli_actor()
    box = vault_mod.Vault()

    def emit(data) -> int:
        print(_json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return 0

    def agents_list() -> list[str]:
        raw = str(getattr(args, "agents", "") or "")
        return [part.strip() for part in raw.replace(";", ",").split(",") if part.strip()]

    try:
        if action == "init":
            return emit(vault_mod.init_master_key(force=bool(args.force)))
        if action == "policy":
            return emit(box.policy())
        if action == "list":
            data = box.list(actor=actor, query=str(args.query or ""),
                            kind=str(args.kind or ""), tag=str(args.tag or ""),
                            limit=int(args.limit), include_hidden=bool(actor.admin))
            if args.json:
                return emit(data)
            print(f"секретов: {data['count']}"
                  f" (скрыто от вас: {data['hidden']})")
            for item in data["items"]:
                flags = []
                if item["expired"]:
                    flags.append("просрочен")
                elif item["expiring_soon"]:
                    flags.append(f"истекает через {item['days_left']} дн")
                mode = item["visibility"]
                if mode == "listed":
                    mode = "только " + ", ".join(item["agents"])
                elif mode == "owner_only":
                    mode = "только автор"
                print(f"  {item['name']:<34} {item['kind']:<18} "
                      f"{item['masked']:<6} {mode:<22} "
                      f"добавил: {item['created_by'] or '—'} "
                      f"{item['created_at']}")
                if flags:
                    print(f"      ! {', '.join(flags)}")
            return 0
        if action == "show":
            data = box.show(str(args.name or ""), actor=actor)
            return emit(data)
        if action == "reveal":
            data = box.reveal(str(args.name or ""), actor=actor,
                              reason=str(args.reason or ""))
            if args.json:
                return emit(data)
            # Значение — единственное, что идёт в stdout без обёртки: команду
            # используют в конвейере, и обёртка там была бы мусором.
            print(data["value"])
            print(f"получено: {data['name']} · причина: {data['reason'] or '—'}",
                  file=sys.stderr)
            return 0
        if action == "set":
            value = _secret_value_from(args)
            meta = box.set(
                str(args.name or ""), value, actor=actor,
                kind=str(args.kind or "password"),
                service=str(args.service or ""), label=str(args.label or ""),
                owner=str(args.owner or ""), note=str(args.note or ""),
                tags=[t for t in str(args.tags or "").split(",") if t.strip()],
                project=str(args.project or ""), visibility=args.visibility,
                agents=agents_list(), expires_at=str(args.expires or ""),
                captured=bool(args.captured),
            )
            return emit(meta)
        if action == "rm":
            return emit(box.delete(str(args.name or ""), actor=actor))
        if action == "grant":
            return emit(box.grant(str(args.name or ""), agents_list(),
                                  mode=args.visibility, actor=actor))
        if action == "revoke":
            return emit(box.revoke(str(args.name or ""), agents_list(),
                                   actor=actor))
        if action == "check":
            report = box.check()
            print(_json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report.get("ok") else EXIT_ERROR
        if action == "rotate":
            return emit(box.rotate_key(actor=actor))
        if action == "export":
            phrase = _phrase_from(args)
            return emit(box.export(str(args.out or "secrets.export.json"),
                                   phrase, actor=actor))
        if action == "import":
            phrase = _phrase_from(args)
            return emit(box.import_(str(args.out or ""), phrase, actor=actor))
        if action == "audit":
            # Проверка целостности и подписанная выгрузка — то, что спрашивает
            # внешний аудитор. Обе команды работают без конфигурации корпуса.
            if getattr(args, "verify", False):
                report = box.verify_audit()
                print(_json.dumps(report, ensure_ascii=False, indent=2))
                if not report.get("ok"):
                    for item in report.get("broken", []):
                        print(f"  · запись {item.get('id')}: {item.get('problem')}",
                              file=sys.stderr)
                return 0 if report.get("ok") else EXIT_ERROR
            if getattr(args, "export", None):
                result = box.export_audit(
                    str(args.export), actor=actor,
                    sign=not bool(getattr(args, "no_sign", False)))
                print(_json.dumps(result, ensure_ascii=False, indent=2))
                if result.get("signature_error"):
                    print(f"подпись не поставлена: {result['signature_error']}",
                          file=sys.stderr)
                    return EXIT_ERROR
                return 0 if result.get("ok") else EXIT_ERROR
            return emit(box.audit_rows(limit=int(args.limit),
                                       name=str(args.name or "")))
        print(f"неизвестное действие: {action}", file=sys.stderr)
        return EXIT_USAGE
    except vault_mod.VaultError as exc:
        print(f"{exc.code}: {exc.message}", file=sys.stderr)
        return EXIT_ERROR


def _secret_value_from(args: argparse.Namespace) -> str:
    """Значение для `secrets set`: env, файл или stdin. Не аргумент."""
    import os as _os
    from pathlib import Path as _Path

    var = getattr(args, "from_env", None)
    if var:
        value = _os.environ.get(str(var))
        if value is None:
            raise RuntimeError(f"переменная окружения {var} не задана")
        return value
    path = getattr(args, "from_file", None)
    if path:
        return _Path(str(path)).read_text(encoding="utf-8").rstrip("\r\n")
    return sys.stdin.read().rstrip("\r\n")


def _phrase_from(args: argparse.Namespace) -> str:
    """Парольная фраза снимка — тоже только из окружения или stdin."""
    import os as _os

    var = getattr(args, "passphrase_env", None)
    if var:
        value = _os.environ.get(str(var))
        if value:
            return value
        raise RuntimeError(f"переменная окружения {var} не задана")
    return sys.stdin.readline().rstrip("\r\n")

def cmd_edition(args: argparse.Namespace) -> int:
    """Показать действующее издание и что ему разрешено.

    Зачем команда. Слой изданий отвечает на вопрос, который задаётся ДО работы —
    «что этой сборке разрешено», — и по конверту ответа это видно только
    косвенно. Здесь показывается ПОЛНОЕ состояние: заявленное издание, чем оно
    ограничено, состояние лицензии по подписи, действующие возможности и то, что
    объявлено, но в сборке не написано.

    Ответ собирается тем же кодом, что и поле `edition` в конверте
    (`src/ragraf/edition.py`), поэтому показанное здесь не может разойтись с
    ответом агенту.

    Код возврата: 0 — слой разрешён; 1 — не разрешён (причина названа);
    2 — недопустимые аргументы.
    """
    from . import edition as edition_mod

    # Отпечаток установки — сторона покупателя, и она НЕ гейтована изданием:
    # этим установка называет себя, чтобы получить купленную лицензию. Требовать
    # платное издание, чтобы попросить платное издание, — замкнутый круг
    # (измерено 22.11.2026). Подпись остаётся в закрытом модуле.
    if getattr(args, "fingerprint", False):
        install = edition_mod.install_fingerprint()
        text = json.dumps(install, ensure_ascii=False, indent=2)
        target = str(getattr(args, "out", "") or "").strip()
        if target:
            path = Path(target)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text + "\n", encoding="utf-8", newline="\n")
            print(f"отпечаток записан: {path}")
            print(f"digest: {install['digest']}")
        else:
            print(text)
        return EXIT_OK

    declared = (args.declared or "").strip() or None
    state = edition_mod.resolve(
        declared=declared,
        license_file=args.license or None,
        baseline_file=args.baseline or None,
        public_key=getattr(args, "public_key", None),
    )
    payload = state.to_dict()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return EXIT_OK if payload["resolved"] else EXIT_ERROR

    print(f"издание:       {payload['edition']}")
    print(f"заявлено:      {payload['declared']}")
    print(f"разрешено:     {'да' if payload['resolved'] else 'НЕТ — причина ниже'}")
    print(f"возможностей:  {len(payload['features'])}")
    for name in payload["features"]:
        print(f"  · {name}")
    lic = payload["license"]
    print(f"лицензия:      {lic['state']}")
    print(f"  причина:     {lic['reason']}")
    if lic.get("licensee"):
        print(f"  получатель:  {lic['licensee']}")
    if lic.get("expires_at"):
        print(f"  срок:        {lic['expires_at']}")
    if payload["missing"]:
        print(f"объявлено, но недоступно: {len(payload['missing'])}")
        for item in payload["missing"]:
            absent = item.get("absent_operations") or []
            tail = f"; нет операций: {', '.join(absent)}" if absent else ""
            print(f"  · {item['name']} ({item['edition']}): {item.get('reason', '')}{tail}")
    for note in payload["notes"]:
        print(f"примечание:    {note}")
    print(f"базовая линия: {payload['baseline']}")
    return EXIT_OK if payload["resolved"] else EXIT_ERROR


def _print_edges(res: dict, with_evidence: bool, limits: list | None = None) -> None:
    """Текстовый вывод рёбер символа: направления, доказательства, координаты.

    Вынесено отдельной функцией, потому что этим отвечают две команды:
    `query edge_evidence` и `edges --fqn … --evidence`. Два формата одного
    ответа разошлись бы так же, как когда-то разошлись два списка операций.
    """
    print(f"  цель {res.get('target')}  {res.get('path')}:{res.get('start_line')}")
    count = res.get("count") or {}
    ev = res.get("evidence") or {}
    print(f"  рёбер: исходящих {count.get('out', 0)}, входящих {count.get('in', 0)}; "
          f"подтверждено CPG {ev.get('confirmed', 0)}, выведено {ev.get('derived', 0)} "
          f"из {ev.get('total', 0)} ({(ev.get('derived_share') or 0) * 100:.1f} %)")
    for title, key, arrow in (("исходящие", "out", "->"), ("входящие", "in", "<-")):
        items = res.get(key) or []
        if not items:
            continue
        print(f"  {title}:")
        for it in items[:20]:
            tail = ""
            if with_evidence:
                how = f"/{it['evidence_how']}" if it.get("evidence_how") else ""
                tail = (f"  {it.get('evidence_kind')}{how}  {it.get('path')}:{it.get('line')}"
                        + ("" if it.get("evidence_ok") else "  [координата не сверена]"))
            print(f"    {arrow} {it.get('other')}  ({it.get('edge_kind')})"
                  f"  conf={it.get('confidence')}{tail}")
        if len(items) > 20:
            print(f"    … ещё {len(items) - 20} (полный список — с --json)")
    for line in (limits or []):
        print(f"  · {line}")


def cmd_edges(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Рёбра символа: `ragraf edges --fqn <имя> [--evidence] [--kind …]`.

    Зачем отдельная команда, если есть `query edge_evidence`. Вопрос «что за
    связи у этой функции и чем они подтверждены» задаётся чаще остальных, а
    `query` требует помнить имя операции. Команда — тонкая обёртка: вся работа
    в `Facade.op_edge_evidence`, чтобы ответ не разошёлся с MCP-инструментом.
    """
    from .facade import Facade

    fqn = args.fqn or args.name or ""
    if not fqn:
        print("нужен символ: --fqn <имя>", file=sys.stderr)
        return EXIT_USAGE
    fc = Facade(cfg, tool="cli", agent=_agent_from_env()[0],
                agent_kind=_agent_from_env()[1], task=_task_from_env())
    try:
        data = fc.op_edge_evidence(fqn, kind=args.kind, limit=args.limit)
    finally:
        fc.close()
    if args.json:
        _print(data, True)
        return _exit_code("edge_evidence", data)
    if not data.get("found"):
        _print(data, False)
        return _exit_code("edge_evidence", data)
    _print_edges(data.get("result") or {}, bool(args.evidence), data.get("limits"))
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ragraf",
        description="RAGRAF — вспомогательная база знаний о коде для LLM-агентов",
    )
    # --project необязателен: команда init работает без конфига.
    # Для остальных команд он требуется, и это проверяется в main().
    p.add_argument("--project", "-p", required=False, default=None,
                   help="путь к конфигурации корпуса (config/revoap.yaml)")
    p.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    # Тот же режим, что `brief` у MCP-инструментов: убрать книжку учёта,
    # не трогая факты. Политика «CLI первым» требует, чтобы дешёвый ответ
    # был у ОБОИХ каналов, иначе агент в терминале платит полную книжку.
    p.add_argument("--brief", action="store_true",
                   help="краткий ответ: без служебной части (факты остаются)")
    p.add_argument("--version", action="version", version=f"ragraf {__version__}")

    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("index", help="полная индексация корпуса")
    pi.add_argument("--no-vectors", action="store_true", help="без векторного слоя (быстрее)")
    pi.add_argument("--light", dest="no_vectors", action="store_true",
                    help="лёгкий профиль: без векторного слоя (то же, что index.light_profile=true)")
    pi.add_argument("--limit-files", type=int, default=None, help="ограничить число файлов (пилотная ревизия)")
    # Документный граф: проход по документам через LLM. Флаг выключен по
    # умолчанию, потому что это ПЛАТНЫЕ обращения и первая стадия, которая
    # ходит в сеть. Без флага поведение индексации не меняется ни на байт.
    pi.add_argument("--doc-graph", dest="doc_graph", action="store_true",
                    help="собрать документный граф (извлечение фактов через LLM)")
    pi.set_defaults(func=cmd_index)

    pr = sub.add_parser("reindex", help="переиндексация + архивация журнала расхождений")
    pr.add_argument("--no-vectors", action="store_true")
    pr.add_argument("--light", dest="no_vectors", action="store_true",
                    help="лёгкий профиль: без векторного слоя")
    pr.add_argument("--limit-files", type=int, default=None)
    pr.add_argument("--doc-graph", dest="doc_graph", action="store_true",
                    help="собрать документный граф (извлечение фактов через LLM)")
    pr.set_defaults(func=cmd_reindex)

    pd = sub.add_parser("drift", help="обнаружить различия индекса и кода (индекс не меняется)")
    pd.add_argument("--scan", action="store_true", help="полное сравнение по хэшам")
    pd.add_argument("--detected-by", default="compare",
                    choices=["hook:session-start", "compare", "git-diff", "db-schema-diff", "manual"])
    pd.add_argument("--note", default=None)
    pd.set_defaults(func=cmd_drift)

    pq = sub.add_parser("query", help="операции фасада (фиксированный набор)")
    pq.add_argument("op", choices=OPS)
    pq.add_argument("text", nargs="?", default=None)
    # W1 (замер 30.11.2026): чтение само не пересобирает индекс. Флаг —
    # единственный способ разрешить пересбор в ходе запроса; без него ответ
    # несёт `stale` и причину, а ревизия не меняется.
    pq.add_argument("--reindex-on-stale", dest="reindex_on_stale",
                    action="store_true",
                    help="разрешить переиндексацию при чтении (по умолчанию — только пометка stale)")
    # W7: сквозные метки замера. Идут в журнал RAGRAF_MEASURE вместе с вызовом.
    pq.add_argument("--phase", default="", help="метка фазы замера (W7)")
    pq.add_argument("--query-id", dest="query_id", default="",
                    help="метка вопроса замера (W7)")
    # Корпус ОДНОГО вызова (этап 1 много-корпусного режима): имя из реестра или
    # путь к конфигу. Сессионный корпус (`-p`) при этом не меняется.
    pq.add_argument("--corpus", action="append", default=[],
                    help="корпус вызова: имя разработки из реестра или путь к конфигу "
                         "(можно повторить — но операция обслуживает один)")
    pq.add_argument("--corpora", default="",
                    help="то же списком через запятую; для `search_corpora` — полный список")
    pq.add_argument("--context", default="",
                    help="search_corpora: имя набора `contexts` из конфигурации корпуса")
    pq.add_argument("--workers", type=int, default=8,
                    help="search_corpora: потолок потоков (не больше 8)")
    pq.add_argument("--budget-ms", dest="budget_ms", type=int, default=4000,
                    help="search_corpora: бюджет времени на весь обход")
    pq.add_argument("--no-stale-check", dest="no_stale_check", action="store_true",
                    help="search_corpora: не проверять свежесть (только поиск)")
    pq.add_argument("--check-stale", dest="check_stale", action="store_true",
                    help="corpora_map: сверить отпечатки входа (дорого, обход деревьев)")
    pq.add_argument("--with-snapshot", dest="with_snapshot", action="store_true",
                    help="corpora_map: прочитать снимки статуса (файл на корпус)")
    # W6: исчерпывающий перебор. Регулярное выражение по индексу, ВСЕ
    # совпадения с адресами `путь:строка:текст` — то, чего не давал `search`
    # (топ выдачи) и ради чего писался внешний `survey.py` (42 адреса вне индекса).
    # Имена флагов не пересекаются с `--regex` у `search_multi` (там это
    # переключатель, а здесь — само выражение).
    pq.add_argument("--grep", dest="grep_pattern", default="",
                    help="grep: регулярное выражение по тексту индекса")
    pq.add_argument("--all-hits", dest="all_hits", action="store_true",
                    help="grep: все совпадения, а не первые N")
    pq.add_argument("--lines", dest="lines_format", action="store_true",
                    help="grep: компактный вывод `путь:строка:текст`")
    pq.add_argument("--name")
    pq.add_argument("--fqn")
    pq.add_argument("--target")
    pq.add_argument("--path")
    pq.add_argument("--doc", default=None,
                    help="doc_status/doc_validate: документ (путь или doc_id)")
    pq.add_argument("--locator", default=None,
                    help="doc_get/doc_crop: адрес чанка документа (path:12, path:page=1, …)")
    pq.add_argument("--quote", default="",
                    help="doc_crop: цитата, вокруг которой вырезать кроп (PDF/слайд)")
    pq.add_argument("--dpi", type=int, default=110,
                    help="doc_crop: плотность рендера PDF (по умолчанию 110)")
    pq.add_argument("--inline", action="store_true",
                    help="doc_crop: вернуть картинку data-URI внутри ответа")
    pq.add_argument("--table")
    pq.add_argument("--manifest", default=None,
                    help="contract_drift: путь к YAML-манифесту замысла "
                         "(по умолчанию contracts.yaml в корне корпуса); "
                         "embedder_manifest: путь к JSON или JSON-строка манифеста GGUF-эмбеддера")
    pq.add_argument("--save", action="store_true",
                    help="embedder_manifest: сохранить валидный манифест в control.sqlite")
    pq.add_argument("--declared-source", dest="source", default=None,
                    choices=["manifest", "anchors", "both"],
                    help="contract_drift: откуда берётся замысел — манифест, "
                         "якоря в комментариях или оба (манифест главнее)")
    pq.add_argument("--scope")
    pq.add_argument("--depth", type=int, default=None)
    # Допустимые значения --mode зависят от операции (MODE_CHOICES). Общий
    # фиксированный список не годился: `table_usage --mode write` и
    # `class_usage --mode missing` из инструкции проекта отклонялись
    # argparse ещё до запуска операции.
    pq.add_argument("--mode", default=None, choices=MODE_ALL)
    pq.add_argument("--level", type=int, default=0,
                    help="уровень иерархии сообществ (0 — нижний)")
    pq.add_argument("--max-passages", dest="max_passages", type=int, default=0,
                    help="сколько пассажей видит модель в answer (0 — 8)")
    # Провенанс факта (fact_store): вид источника, ссылка, время, автор.
    pq.add_argument("--fact-source-kind", dest="fact_source_kind", default="",
                    choices=["stated", "derived", "document", "system", ""],
                    help="вид источника факта (без него — legacy с предупреждением)")
    pq.add_argument("--fact-source-ref", dest="fact_source_ref", default="",
                    help="URL, путь или идентификатор источника")
    pq.add_argument("--fact-stated-at", dest="fact_stated_at", type=float, default=0.0,
                    help="когда утверждено (unix-время)")
    pq.add_argument("--fact-author", dest="fact_author", default="",
                    help="кто утверждает")
    # Recheck: пути и заявки (по строке на элемент). Имена с префиксом
    # recheck-: `--paths` уже занят invariant_mutation.
    pq.add_argument("--recheck-paths", dest="recheck_paths", default="",
                    help="recheck: пути через запятую или с новой строки")
    pq.add_argument("--claims", dest="claims", default="",
                    help="recheck: заявки путь:строка или путь:строка|иголка (по строке)")
    pq.add_argument("--min-size", dest="min_size", type=int, default=0,
                    help="минимум файлов в сообществе (0 — 1)")
    pq.add_argument("--action", default=None,
                    help="policy_trace: имя действия, решение о котором нужно проследить")
    pq.add_argument("--entity", default="",
                    help="route_question: стартовый узел обхода графа для цепочки "
                         "(fqn или имя); без него обход не выполняется")
    pq.add_argument("--direction", default="back",
                    choices=list(OP_CHOICES[("slice", "direction")]))
    pq.add_argument("--style", default="compact",
                    choices=list(OP_CHOICES[("code", "style")]))
    pq.add_argument("--detail", default="normal",
                    choices=list(OP_CHOICES[("repo_map", "detail")]))
    pq.add_argument("--hard", action="store_true", help="только доказанные связи")
    # Этап 10: порог достоверности — решение, а не тайна. Зашитое значение
    # остаётся по умолчанию, но ответ называет и значение, и правило отсечения.
    pq.add_argument("--min-confidence", dest="min_confidence", type=float, default=None,
                    help="порог достоверности связей 0..1 (по умолчанию 0.5; "
                         "доказанные связи не отсекаются)")
    pq.add_argument("--budget", type=int, default=2000, help="бюджет токенов для repo_map")
    pq.add_argument("--no-verify", dest="verify", action="store_false", default=True,
                    help="route: не сверять отпечаток рекомендованного корпуса")
    pq.add_argument("--limit", type=int, default=50)
    pq.add_argument("--full", action="store_true",
                    help="symbol/dead_code: полные записи всех попаданий "
                         "(по умолчанию при многих совпадениях — компактный "
                         "список name — kind — path:line); search/code/callers/"
                         "live_read: снять потолок бюджета ответа (budget.truncated=false)")
    pq.add_argument("--since", type=int, default=None)
    pq.add_argument("--since-rev", default=None,
                    help="diff: ревизия, с которой сравнивать (по умолчанию предыдущая)")
    pq.add_argument("--date", default=None,
                    help="doc_asof: дата действия (ГГГГ-ММ-ДД или ДД.ММ.ГГГГ)")
    pq.add_argument("--asof", "--at", dest="asof", default=None,
                    help="doc_search/doc_get/entity_neighbors/doc_relations: "
                         "редакция на дату (ГГГГ-ММ-ДД или ДД.ММ.ГГГГ); "
                         "fact_asof: момент — число эпохи или ГГГГ-ММ-ДД")
    pq.add_argument("--fact", default=None, help="dependents: идентификатор факта")
    pq.add_argument("--changed", default=None,
                    help="stale_cascade: что изменилось — факты или адреса "
                         "через запятую")
    pq.add_argument("--apply", action="store_true",
                    help="stale_cascade: поставить пометки "
                         "(по умолчанию только отчёт)")
    pq.add_argument("--clear-marks", dest="clear_marks", action="store_true",
                    help="stale_cascade: закрыть пометки после пересчёта")
    pq.add_argument("--include-superseded", dest="include_superseded",
                    action="store_true",
                    help="doc_search: показать заменённые редакции")
    pq.add_argument("--no-stated", dest="include_stated", action="store_false",
                    default=True,
                    help="dependents: только выводы (derived), без утверждений человека")
    pq.add_argument("--tags", default="", help="note: метки через запятую")
    pq.add_argument("--task", default=None, help="note/notes: метка задачи")
    # Память фактов: поля ключа и значения — отдельными аргументами, а не JSON.
    # Причина: ответ должен собираться из явных значений, чтобы журнал вызова
    # (и разбор `pin_break`) видел операцию, а не разобранный произвол.
    pq.add_argument("--subject", default="", help="fact_store: subject ключа факта")
    pq.add_argument("--predicate", default="", help="fact_store: predicate ключа факта")
    pq.add_argument("--value", default="", help="fact_store/fact_replace: значение факта")
    pq.add_argument("--namespace", default="", help="факты: пространство имён")
    pq.add_argument("--scope-id", dest="scope_id", default="",
                    help="факты: область видимости (проект/домен/тенант); "
                         "без него — область сессии")
    pq.add_argument("--cross-scope", dest="cross_scope", default="",
                    help="факты: причина доступа к чужой области (пишется в аудит)")
    pq.add_argument("--scopes", default="",
                    help="fact_recall_many: области через запятую")
    pq.add_argument("--consent-ref", dest="consent_ref", default="",
                    help="source_add: ссылка на согласие/основание")
    pq.add_argument("--source-id", dest="source_id", default="",
                    help="source_import/source_status: идентификатор источника")
    pq.add_argument("--confidence", type=float, default=None,
                    help="факты: достоверность 0..1")
    pq.add_argument("--ttl-days", dest="ttl_days", type=int, default=None,
                    help="факты: срок жизни в сутках (0 — бессрочно)")
    pq.add_argument("--ttl-class", dest="ttl_class", default="",
                    help="fact_store: класс срока (identity 0, topic 90, stance 180, "
                         "tone 14, link 365, rule 0); явный --ttl-days переопределяет")
    pq.add_argument("--candidates", default="",
                    help="fact_consolidate: JSON-список кандидатов-выводов")
    pq.add_argument("--max-outputs", dest="max_outputs", type=int, default=3,
                    help="fact_consolidate: не больше N выводов за прогон (1..3)")
    pq.add_argument("--confirm-derived-depth", dest="confirm_derived_depth",
                    action="store_true", default=False,
                    help="fact_consolidate: подтвердить derived_depth > 1")
    pq.add_argument("--fact-id", dest="fact_id", default="",
                    help="факты: идентификатор записи")
    pq.add_argument("--include-expired", dest="include_expired", action="store_true",
                    help="fact_recall: показать истёкшие")
    pq.add_argument("--include-pending", action="store_true", default=False,
                    help="fact_recall: показать кандидатов pending")
    pq.add_argument("--reason", default="",
                    help="fact_replace/fact_forget/fact_supersede: причина действия")
    pq.add_argument("--valid-to", dest="valid_to", default="",
                    help="fact_replace/fact_supersede: когда новое значение перестаёт действовать (ГГГГ-ММ-ДД или число эпохи)")
    pq.add_argument("--rubric", default="",
                    help="answer_rubric/answer_validator_regressions: путь к рубрике "
                         "(по умолчанию bench/answer_rubric.yaml)")
    pq.add_argument("--answers", default="",
                    help="answer_rubric: файл сохранённых ответов (YAML/JSON)")
    pq.add_argument("--generations", default="",
                    help="answer_validator_regressions: файл сырых генераций (текст + пассажи)")
    pq.add_argument("--live", action="store_true",
                    help="answer_rubric: вызвать answer по каждому сценарию")
    pq.add_argument("--expected-version", dest="expected_version", type=int, default=0,
                    help="факты: версия, на которой основано решение; изменилась — отказ")
    pq.add_argument("--importance", type=int, default=None,
                    help="факты: важность 1..10 (fact_store по умолчанию 5; fact_replace без него не меняет)")
    pq.add_argument("--order-by", dest="order_by", default="updated",
                    help="fact_recall: updated|confidence|relevance|importance")
    pq.add_argument("--drift-sample", dest="drift_sample", type=int, default=50,
                    help="embedding_drift: сколько чанков пробовать (1..200, по умолчанию 50)")
    pq.add_argument("--threshold", type=float, default=None,
                    help="embedding_drift: порог минимального косинуса (по умолчанию 0.999)")
    pq.add_argument("--seeds", default="",
                    help="ranking: семена PPR — имена/fqn через запятую (пусто — глобальный PageRank)")
    pq.add_argument("--top", type=int, default=20,
                    help="ranking: сколько узлов в топе (по умолчанию 20)")
    pq.add_argument("--reverse", action="store_true",
                    help="ranking: по входящим связям (кто вызывает семя), а не по исходящим")
    pq.add_argument("--damping", type=float, default=0.85,
                    help="ranking: коэффициент затухания 0<d<1 (по умолчанию 0.85)")
    pq.add_argument("--iterations", type=int, default=30,
                    help="ranking: число итераций (по умолчанию 30)")
    # Каталог навыков. Отдельные `--chars` и `--offset`, а не общий `--limit`:
    # у `--limit` умолчание 50 (его ждут операции чтения), и страница навыка по
    # умолчанию в 50 символов — тихая обрезка вместо явного выбора.
    pq.add_argument("--file", default="", help="skill_reference: имя файла справки")
    # bench_run: доверие к числу — baseline, split (dev|holdout|all), seed.
    pq.add_argument("--baseline", dest="baseline", default="",
                    help="bench_run: JSON прошлого прогона для парного bootstrap")
    pq.add_argument("--split", dest="split", default="dev",
                    choices=["dev", "holdout", "all"],
                    help="bench_run: какие вопросы исполнять (по умолчанию dev)")
    pq.add_argument("--seed", dest="seed", type=int, default=0,
                    help="bench_run: зерно bootstrap (0 — константа)")
    pq.add_argument("--read-position", dest="read_position", type=int, default=1,
                    help="bench_run: сколько первых чанков выдачи читает модель "
                         "для precision на позиции чтения (по умолчанию 1)")
    pq.add_argument("--offset", type=int, default=0,
                    help="skill_load: с какого символа тела читать")
    pq.add_argument("--chars", type=int, default=0,
                    help="skill_load: сколько символов отдать (0 — всё тело)")
    # Обмен навыками. `--bundle`/`--out` уже есть в этой группе (набор
    # аттестации и приёмник лицензии), поэтому имена те же: у обмена бандл —
    # это каталог набора, а `--out` — куда его собрать.
    pq.add_argument("--uri", default="", help="skill_entry: URI навыка вида "
                                               "skill://<источник>/<имя>/SKILL.md")
    pq.add_argument("--skill-dir", dest="skill_dir", default="",
                    help="skill_sources/skill_export: явный каталог навыков "
                         "(можно несколько через запятую)")
    pq.add_argument("--skill-source", dest="skill_source", default="",
                    help="skill_export: источник навыков через запятую "
                         "(corpus, autoclaw, deepseek-harness, multitool, ...)")
    pq.add_argument("--skills", default="",
                    help="skill_export: имена навыков через запятую")
    pq.add_argument("--instructions", default="",
                    help="skill_export: файл инструкций агента (AGENTS.md)")
    pq.add_argument("--agent-id", dest="agent_id", default="",
                    help="skill_export: идентификатор агента в бандле")
    pq.add_argument("--agent-name", dest="agent_name", default="",
                    help="skill_export: имя и описание агента")
    pq.add_argument("--agent-body", dest="agent_body", default="",
                    help="skill_export: файл с телом профиля агента")
    pq.add_argument("--to", default="",
                    help="skill_import: харнесс-получатель (slug из integrations)")
    pq.add_argument("--materialize", action="store_true",
                    help="skill_import: копировать навыки в каталог клиента, "
                         "а не регистрировать путь бандла")
    pq.add_argument("--on-conflict", dest="on_conflict", default="skip",
                    help="skill_import: skip | overwrite | keep-both")
    pq.add_argument("--project-dir", dest="project_dir", action="store_true",
                    help="skill_import: писать в проектный каталог, не в глобальный")
    pq.add_argument("--no-agent", dest="with_agent", action="store_false",
                    default=True,
                    help="skill_import: не создавать файл агента")
    pq.add_argument("--http-catalog", dest="http_catalog", action="store_true",
                    help="skill_export: записать HTTP-каталог рядом с бандлом "
                         "(opencode index.json + agentskills well-known)")
    pq.add_argument("--base-url", dest="base_url", default="",
                    help="skill_export: внешний адрес каталога для ссылок "
                         "well-known (если он публикуется за прокси)")
    pq.add_argument("--signing-key", dest="signing_key", default="",
                    help="skill_sign: файл ключа Ed25519 (по умолчанию — "
                         "catalog/audit-signing.key или RAGRAF_SIGNING_KEY)")
    # P2-2: готовый ответ вместо структурного результата. Оболочка (op, ревизия,
    # capability, found) остаётся — это контракт, по которому клиент понимает,
    # на какую ревизию опирается ответ.
    pq.add_argument("--answer", action="store_true",
                    help="вернуть сформулированный ответ со ссылками (P2-2)")
    pq.add_argument("--entry-ids", default=None)
    # Внешний доступ (ПРОМТ-И7). Значений доступа среди аргументов нет
    # намеренно: код авторизации — одноразовое утверждение провайдера, а
    # значение доступа к приёмнику берётся из переменной окружения.
    pq.add_argument("--code", default="", help="sso_login: код авторизации")
    pq.add_argument("--state", default="", help="sso_login: state начатой попытки входа")
    pq.add_argument("--provider", default="", help="sso_login: вид провайдера")
    pq.add_argument("--redirect-uri", dest="redirect_uri", default="",
                    help="sso_login: адрес возврата")
    pq.add_argument("--groups", default="", help="sso_map_roles: группы через запятую")
    pq.add_argument("--source-kind", dest="source_kind", default="all",
                    help="siem_export: access | secrets | all")
    # `--dry-run` ОДИН на всю команду: у `siem_export` он означает «собрать, но
    # не отправлять», у `quality_prune` — «только перечень». Умолчание `None`
    # разводит смыслы: у отправки None читается как «нет», у прореживания —
    # как «да, сухой прогон». Второй аргумент с тем же именем ронял сборку
    # разбора аргументов целиком (argparse: conflicting option string).
    pq.add_argument("--dry-run", dest="dry_run", action="store_true", default=None,
                    help="siem_export: собрать набор, но не отправлять; "
                         "quality_prune: только перечень (по умолчанию)")
    # Офлайн-лицензия и аттестация (ПРОМТ-И8). Значения доступа среди аргументов
    # нет и здесь: приёмка проверяет подпись и отпечаток установки, а ключ подписи
    # берётся из каталога состояния или из переменной окружения.
    pq.add_argument("--request", default="", help="license_offline: файл заявки")
    pq.add_argument("--out", default="", help="license_offline/attest_bundle: приёмник")
    pq.add_argument("--edition", dest="edition_name", default="",
                    help="license_offline: запрашиваемое издание")
    pq.add_argument("--licensee", default="", help="license_offline: лицензиат")
    pq.add_argument("--days", type=int, default=365, help="license_offline: срок в днях")
    pq.add_argument("--public-key", dest="public_key", default="",
                    help="license_offline: доверенный открытый ключ")
    pq.add_argument("--attest-verify", dest="attest_verify", action="store_true",
                    help="attest_bundle: проверить готовый набор, а не собрать")
    pq.add_argument("--bundle", default="", help="attest_bundle: каталог набора")
    pq.add_argument("--tree", default="", help="attest_bundle: дерево поставки")
    pq.add_argument("--with-sbom", dest="with_sbom", action="store_true",
                    help="attest_bundle: включить SBOM")
    pq.add_argument("--no-editions", dest="with_editions", action="store_false",
                    default=True, help="attest_bundle: не включать карту изданий")
    pq.add_argument("--gate-report", dest="gate_report", default="",
                    help="attest_bundle: отчёт гейта порч")
    pq.add_argument("--no-sign", dest="sign", action="store_false", default=True,
                    help="attest_bundle: не подписывать манифест")
    # Контур качества (ПРОМТ-И9). `--no-record` нужен затем, чтобы прогон
    # можно было повторить, не засоряя журнал: сравнение идёт по `digest`.
    pq.add_argument("--op-name", dest="op_name", default="",
                    help="contract_pin_approve: какую операцию подтвердить; "
                         "contract_pin_history: чью историю показать; "
                         "contract_pin_sample: какие операции пробовать "
                         "(через запятую, пусто — все из списка)")
    pq.add_argument("--all-ops", dest="all_ops", action="store_true",
                    help="contract_pin_approve: подтвердить описание всех операций")
    pq.add_argument("--approved-by", dest="approved_by", default="",
                    help="contract_pin_approve: кто подтверждает (обязательно); "
                         "contract_pin_sample: кто принимает новое поведение "
                         "(обязательно при mode=accept)")
    pq.add_argument("--pin-note", dest="pin_note", default="",
                    help="contract_pin_approve: пометка к пину "
                         "(имя отличается от --note других подкоманд)")
    pq.add_argument("--contract-kind", dest="contract_kind", default="",
                    choices=["", "op", "tool", "all"],
                    help="contract_pin_approve: какой контракт подтвердить "
                         "(op — операции, tool — инструменты MCP, all — оба; "
                         "по умолчанию op); contract_pin_history: за каким "
                         "контрактом следить (пусто или all — оба)")
    pq.add_argument("--sample-mode", dest="sample_mode", default="compare",
                    choices=["take", "compare", "accept"],
                    help="contract_pin_sample: take — записать пробу поведения, "
                         "compare — сверить с записанной (по умолчанию), "
                         "accept — принять новое поведение (требует --approved-by)")
    pq.add_argument("--only-changed", dest="only_changed", action="store_true",
                    help="contract_pin_sample: только пробы, разошедшиеся при "
                         "последней сверке")
    pq.add_argument("--except", dest="except_ops", default="",
                    help="contract_pin_sample: исключить операции (через запятую)")
    pq.add_argument("--before", default="",
                    help="contract_diff: манифест описаний ДО выпуска (ops_pins.json)")
    pq.add_argument("--after", default="",
                    help="contract_diff: манифест описаний ПОСЛЕ выпуска")
    pq.add_argument("--root", default="",
                    help="preflight: каталог для осмотра (по умолчанию корень корпуса)")
    pq.add_argument("--sample", type=int, default=50,
                    help="preflight: сколько файлов разобрать для замера времени")
    pq.add_argument("--label", default="", help="quality_suite: пометка прогона")
    pq.add_argument("--no-record", dest="no_record", action="store_true",
                    help="quality_suite: измерить, но не записывать прогон")
    pq.add_argument("--session", default="",
                    help="quality_suite/quality_trace: сеанс, чьи кейсы поведения проверяются")
    pq.add_argument("--trace-action", dest="trace_action", default="list",
                    choices=["save", "list", "replay"],
                    help="quality_trace: что сделать с трассой сбоя")
    pq.add_argument("--case-id", dest="case_id", default="",
                    help="quality_trace: кейс, чей сбой записывается")
    pq.add_argument("--trace-id", dest="trace_id", type=int, default=0,
                    help="quality_trace: трасса для повтора")
    pq.add_argument("--from-run", dest="from_run", type=int, default=0,
                    help="quality_diff/quality_pair: номер прогона «от»")
    pq.add_argument("--to-run", dest="to_run", type=int, default=0,
                    help="quality_diff/quality_pair: номер прогона «до»")
    pq.add_argument("--reruns", dest="reruns", default="",
                    help="quality_pair: JSON {case_id: [статусы повторов]} или "
                         "{case_id: {statuses, owner}} для классификации флипа")
    # Прореживание журнала прогонов (ПРОМТ-И10). Три аргумента, и все три
    # названы явно: `--keep`, `--dry-run` (по умолчанию включён), `--confirm`.
    # Отдельный `--no-dry-run` нужен потому, что argparse не умеет «флаг,
    # включённый по умолчанию», и без него удаление требовало бы двух команд.
    pq.add_argument("--keep", type=int, default=None,
                    help="quality_prune: сколько последних прогонов оставить "
                         "(по умолчанию — из предела журнала)")
    pq.add_argument("--no-dry-run", dest="dry_run", action="store_false",
                    help="quality_prune: выполнять удаление (нужен ещё --confirm)")
    pq.add_argument("--confirm", dest="confirm", action="store_true",
                    help="quality_prune: подтверждение необратимого удаления")
    # Инварианты (этап 30, уровень pro). Проба — JSON-строкой: у пяти видов
    # пробы разные поля, и общий набор флагов сделал бы неверное сочетание
    # возможным. `--anchor` — адрес происхождения `путь:строка`.
    pq.add_argument("--key", default="",
                    help="invariant_*: ключ инварианта (например corpus.self-exclude)")
    pq.add_argument("--statement", default="",
                    help="invariant_pin: утверждение, которое обязано держаться")
    pq.add_argument("--probe", default="",
                    help="invariant_pin: проба JSON (symbol|edge|index|command|manual)")
    pq.add_argument("--provenance", default="",
                    help="invariant_pin: откуда утверждение (doctrine|measured|test|owner|file)")
    pq.add_argument("--anchor", default="",
                    help="invariant_*: адрес происхождения `путь:строка`; у release — путь")
    pq.add_argument("--unpin-mode", dest="unpin_mode", default="release",
                    choices=["release", "retire"],
                    help="invariant_unpin: release — ограничение убрано; "
                         "retire — утверждение никогда не было инвариантом")
    pq.add_argument("--paths", default="",
                    help="invariant_mutation: область мутации (шаблоны через запятую)")
    pq.add_argument("--mutation-action", dest="mutation_action", default="begin",
                    choices=["begin", "commit", "abort", "list"],
                    help="invariant_mutation: begin — объявить и снять копию, "
                         "commit — проверить и откатить при нарушении, "
                         "abort — вернуть снимок без проверки, list — список")
    pq.add_argument("--mutation-id", dest="mutation_id", default="",
                    help="invariant_mutation: id открытой мутации")
    pq.add_argument("--on-violation", dest="on_violation", default="rollback",
                    choices=["rollback", "accept"],
                    help="invariant_mutation: что делать при нарушении на commit")
    pq.add_argument("--include-retired", dest="include_retired", action="store_true",
                    help="invariant_list: показать снятые и отозванные")
    pq.add_argument("--reindex", dest="reindex", action="store_true",
                    help="freshness: явно разрешить переиндексацию при "
                         "расхождении (пишет reindex_seconds и rev_change); "
                         "invariant_verify/invariant_mutation: пересобрать "
                         "индекс перед проверкой (с записью прогона в реестр)")
    pq.add_argument("--start", type=int, default=None)
    pq.add_argument("--end", type=int, default=None)
    pq.add_argument("--kind", default=None,
                    help="search: вид чанка (file, symbol, table, route, doc); "
                         "edge_evidence: вид ребра (calls, calls_heuristic, …, all)")
    pq.add_argument("--note", default=None)
    # `search --with-text`: текст хитов из индекса одним вызовом. Замер rev-0031:
    # без него за 20 хитов приходилось читать 20 файлов вторым шагом.
    pq.add_argument("--with-text", action="store_true",
                    help="добавить к каждому хиту поиска фрагмент текста из индекса")
    pq.add_argument("--queries", default=None,
                    help="search_multi: несколько запросов через `|`")
    pq.add_argument("--regex", action="store_true",
                    help="search_multi: считать запрос регулярным выражением")
    pq.add_argument("--text-width", type=int, default=160,
                    help="длина фрагмента в символах (с --with-text)")
    # neighbors: сколько хитов брать из каждого соседа, каким стеком сравнивать
    # и сколько общих языков достаточно. Разделены явно: у поиска по одному
    # корпусу этих понятий нет, а у кросс-корпусного — есть.
    pq.add_argument("--per-corpus", dest="per_corpus", type=int, default=5,
                    help="neighbors: сколько хитов брать из каждого соседа")
    pq.add_argument("--stack", default=None,
                    help="neighbors: стек через запятую вместо измеренного (php,sql)")
    pq.add_argument("--min-shared", dest="min_shared", type=int, default=1,
                    help="neighbors: сколько общих языков считается соседством")
    pq.add_argument("--no-text", dest="nb_text", action="store_false", default=True,
                    help="neighbors: не добавлять фрагмент текста к хитам")
    # `code --source`: по умолчанию текст берётся из индекса, `disk` — прежнее
    # поведение (чтение рабочего дерева).
    pq.add_argument("--source", default="auto",
                    choices=list(OP_CHOICES[("code", "source")]))
    pq.add_argument("--include-containers", action="store_true",
                    help="вернуть вложенные спаны (класс-контейнер отдаётся шапкой)")
    pq.add_argument("--columns", default=None,
                    help="write_check: список колонок через запятую")
    pq.add_argument("--values", default=None, help="write_check: сколько значений в запросе")
    pq.add_argument("--operation", default="insert", choices=["insert", "update", "delete"],
                    help="write_check: вид записи")
    pq.add_argument("--force", dest="force_check", action="store_true",
                    help="freshness: проверить минуя кэш; excludes: разрешить потерю файлов кода")
    # P3 (§3.2/§3.4): гейт и отчёт по задаче.
    pq.add_argument("--payload", default=None,
                    help="gate: JSON вызова (файл, '-' для stdin или строка)")
    pq.add_argument("--gate-mode", dest="gate_mode", default=None,
                    choices=["warn", "ask", "deny", "off"],
                    help="gate: режим решения (по умолчанию из RAGRAF_GATE_MODE или ask)")
    pq.add_argument("--hook", action="store_true",
                    help="gate: ответ в формате хука DSH (stdout JSON, отказ — код 2)")
    pq.add_argument("--format", dest="report_format", default="markdown",
                    choices=["markdown", "json"],
                    help="task_stats: вид отчёта")
    pq.add_argument("--clear", action="store_true",
                    help="task_set: снять метку задачи")
    pq.set_defaults(func=cmd_query)

    ps = sub.add_parser("status", help="состояние индекса")
    ps.set_defaults(func=cmd_status)

    pe = sub.add_parser("edges",
                        help="рёбра символа: направления и вид доказательства")
    pe.add_argument("--fqn", default=None, help="символ (или --name)")
    pe.add_argument("--name", default=None)
    pe.add_argument("--kind", default=None,
                    help="вид ребра (calls, calls_heuristic, …, all); по умолчанию "
                         "только рёбра вызовов")
    pe.add_argument("--evidence", action="store_true",
                    help="печатать вид доказательства и координату у каждого ребра")
    pe.add_argument("--limit", type=int, default=200)
    # `--json` объявлен и здесь: глобальный флаг разбирается ДО подкоманды, а
    # `ragraf edges --fqn X --json` — обычная форма записи, и отказ на неё
    # читался бы как «команда сломана».
    pe.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    pe.set_defaults(func=cmd_edges)

    pdr = sub.add_parser("drop", help="удалить данные текущей ревизии (история сохраняется)")
    pdr.set_defaults(func=cmd_drop)

    pco = sub.add_parser("compact", help="политика хранения: объём, хвост ротации, VACUUM")
    pco.add_argument("--plan", action="store_true",
                     help="только числа, ничего не менять (поведение по умолчанию)")
    pco.add_argument("--apply", action="store_true",
                     help="выполнить очистку; требует --yes")
    pco.add_argument("--yes", action="store_true",
                     help="подтверждение необратимой очистки")
    pco.add_argument("--vacuum", action="store_true",
                     help="выполнить VACUUM независимо от порога свободных страниц")
    pco.add_argument("--no-vacuum", action="store_true",
                     help="не выполнять VACUUM даже при превышении порога")
    pco.add_argument("--retain", type=int, default=None,
                     help="сколько последних ревизий хранить (по умолчанию retain_revs)")
    pco.set_defaults(func=cmd_compact)

    pst = sub.add_parser("selftest", help="самопроверка окружения")
    pst.set_defaults(func=cmd_selftest)

    pu = sub.add_parser("usage", help="статистика обращений и оценка эффекта внедрения")
    pu.add_argument("--reset", action="store_true",
                    help="очистить журнал обращений (для чистого замера «до/после»)")
    # Фильтры по агенту: владелец хочет видеть как каждого агента отдельно,
    # так и все агенты AutoClaw вместе, и при этом общую картину.
    pu.add_argument("--agent", default=None,
                    help="только этот агент: имя, например `usage --agent AutoClaw` "
                         "(алиас --agent-name; известные имена — из вывода `usage`)")
    pu.add_argument("--agent-name", dest="agent", default=None,
                    help="алиас --agent: имя агента (usage --agent-name AutoClaw)")
    pu.add_argument("--agent-kind", default=None,
                    help="только это семейство: autoclaw, external, internal")
    pu.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                    help="машиночитаемая сводка (только отфильтрованные строки)")
    # Метка задачи: собирает статистику по ОДНОЙ задаче, хотя каждый вызов
    # инструмента запускает отдельный процесс. Значение по умолчанию пустое —
    # тогда показываются все задачи.
    pu.add_argument("--task", default=None,
                    help="только эта задача (метка RAGRAF_TASK)")
    pu.set_defaults(func=cmd_usage)

    pfb = sub.add_parser("feedback", help="локальный отчёт о пользе (без сети)")
    pfb.add_argument("--days", type=int, default=30, help="период отчёта в днях")
    pfb.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    pfb.set_defaults(func=cmd_feedback)

    pan = sub.add_parser("analytics", help="экспорт и удаление локальной аналитики")
    pan.add_argument("action", choices=["export", "delete"], nargs="?", default="export")
    pan.add_argument("--days", type=int, default=30)
    pan.add_argument("--out", default=None, help="куда записать JSON (по умолчанию catalog/analytics/)")
    pan.add_argument("--yes", action="store_true",
                     help="подтвердить удаление журнала (копия создаётся обязательно)")
    pan.add_argument("--json", action="store_true")
    pan.set_defaults(func=cmd_analytics)

    pdb = sub.add_parser("db", help="сбор структуры живых баз и примеров строк")
    pdb.add_argument("--probe-only", action="store_true",
                     help="только проверить подключение, ничего не собирать")
    pdb.add_argument("--dialect", choices=["mysql", "postgresql"],
                     help="перекрыть диалект из настроек")
    pdb.add_argument("--enabled", dest="enabled", action="store_true", default=None,
                     help="включить сбор на этот запуск")
    pdb.add_argument("--no-enabled", dest="enabled", action="store_false",
                     help="выключить сбор на этот запуск")
    pdb.add_argument("--samples", dest="samples", action="store_true", default=None,
                     help="собрать примеры строк (по умолчанию — как в настройках)")
    pdb.add_argument("--no-samples", dest="samples", action="store_false",
                     help="не собирать примеры строк")
    pdb.add_argument("--json", action="store_true")
    pdb.set_defaults(func=cmd_db, needs_config=True)

    preg = sub.add_parser("register", help="зарегистрировать разработку в реестре")
    preg.add_argument("--category", default=None, help="имя разработки (по умолчанию имя проекта)")
    preg.set_defaults(func=cmd_register)

    # init — ЕДИНСТВЕННАЯ команда без --project: она его и создаёт.
    pinit = sub.add_parser(
        "init",
        help="создать конфигурацию корпуса для нового проекта",
        description=("Осматривает каталог проекта и собирает конфигурацию корпуса: "
                     "языки, включения, исключения, пороги. Работает без готового "
                     "конфига — этим и отличается от остальных команд."),
    )
    pinit.add_argument("root", help="каталог проекта")
    pinit.add_argument("--name", default=None,
                       help="имя разработки (по умолчанию имя каталога)")
    pinit.add_argument("--config", default=None,
                       help="куда записать конфиг (по умолчанию в config/)")
    pinit.add_argument("--force", action="store_true",
                       help="перезаписать существующий конфиг")
    pinit.set_defaults(func=cmd_init, needs_config=False)

    pchk = sub.add_parser("check", help="сверить контрольную сумму и реиндексировать при изменениях")
    pchk.add_argument("--category", default=None, help="имя разработки")
    pchk.add_argument("--no-reindex", action="store_true", help="только проверить, не индексировать")
    pchk.set_defaults(func=cmd_check)

    pens = sub.add_parser(
        "ensure",
        help="найти корпус по каталогу проекта, актуализировать или создать его",
    )
    pens.add_argument("root", nargs="?", default=".",
                      help="каталог проекта (по умолчанию текущий)")
    pens.add_argument("--no-create", action="store_true",
                      help="не создавать корпус для незнакомого каталога")
    pens.add_argument("--no-index", action="store_true",
                      help="только проверить состояние, не индексировать")
    pens.add_argument("--force", action="store_true",
                      help="проверить свежесть минуя кэш")
    pens.add_argument("--all", action="store_true",
                    help="обойти все корпуса реестра (с --stale-only — только отставшие)")
    pens.add_argument("--stale-only", dest="stale_only", action="store_true",
                    help="с --all: пересобирать только те, чью свежесть не доказать дёшево")
    pens.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    pens.add_argument("--no-vectors", action="store_true",
                      help="индексировать без векторного слоя (нет загрузки модели)")
    pens.add_argument("--light", dest="no_vectors", action="store_true",
                      help="лёгкий профиль: без векторного слоя")
    pens.set_defaults(func=cmd_ensure, needs_config=False)

    pcat = sub.add_parser("catalog", help="реестр разработок: что индексировано и с какими суммами")
    pcat.set_defaults(func=cmd_catalog, needs_config=False)

    # Список корпусов с метаданными — первый шаг выбора для `--corpus`
    # (этап 1). Фасады не открываются: только реестр.
    pcorp = sub.add_parser("corpora", help="корпусов в реестре: ревизия, файлы, корень")
    pcorp.set_defaults(func=cmd_corpora, needs_config=False)

    # Замки: состояние и уборка брошенных. Существует потому, что брошенный
    # замок — невидимый в работе сбой: корпус просто отвечает «уже идёт»,
    # и без отдельной команды это ищется глазами в `catalog/locks/`.
    plocks = sub.add_parser("locks", help="замки индексации и реестра: кто держит, что брошено")
    plocks.add_argument("--clear", action="store_true",
                        help="снять брошенные замки (держатель мёртв или замок не читается)")
    plocks.add_argument("--force", action="store_true",
                        help="снять и те, чей процесс жив, но молчит: нужна причина (--reason)")
    plocks.add_argument("--reason", default="", help="причина принудительного снятия")
    plocks.add_argument("--older-than", type=float, default=None,
                        help="порог молчания в секундах для --force (по умолчанию любой)")
    plocks.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    plocks.set_defaults(func=cmd_locks, needs_config=False)

    # --- живые MCP-серверы: штатный перезапуск после правки кода ---
    psrv = sub.add_parser(
        "server",
        help="живые MCP-серверы: статус и перезапуск после правки кода")
    ssub = psrv.add_subparsers(dest="server_action")
    sst = ssub.add_parser(
        "status",
        help="живые серверы, их отпечаток сборки и расхождение с диском")
    sst.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    sst.set_defaults(func=cmd_server)
    srs = ssub.add_parser(
        "restart",
        help="завершить серверы: клиент поднимет их на новом коде")
    srs.add_argument("--reason", default="", help="причина перезапуска (в отчёт)")
    srs.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    srs.set_defaults(func=cmd_server)
    psrv.set_defaults(func=cmd_server, server_action="status")

    # --- «Я это ты»: разрешённые корни и карта метаданных (G0) ---
    psrc = sub.add_parser("sources", help="разрешённые корни для карты метаданных")
    psrc.add_argument("action", choices=["list", "add", "remove", "enable", "disable",
                                         "priority", "secrets"], nargs="?", default="list")
    psrc.add_argument("ident", nargs="?", default=None,
                      help="id или путь источника (для remove/enable/disable/priority)")
    psrc.add_argument("value", nargs="?", default=None, help="значение приоритета")
    psrc.add_argument("--root", default=None, help="путь к каталогу (для add)")
    psrc.add_argument("--kind", choices=["project", "folder", "share"], default=None)
    psrc.add_argument("--priority", type=int, default=0)
    psrc.add_argument("--note", default="")
    psrc.add_argument("--network", action="store_true",
                      help="разрешить сетевой (UNC) корень: без флага такой путь отклоняется")
    psrc.add_argument("--source", type=int, default=None, help="id источника (для secrets)")
    psrc.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    psrc.set_defaults(func=cmd_sources, needs_config=False)

    pmap = sub.add_parser("map", help="карта метаданных разрешённых корней")
    pmap.add_argument("action", choices=["status", "scan", "find"], nargs="?", default="status")
    pmap.add_argument("text", nargs="?", default="", help="запрос для find")
    pmap.add_argument("--source", default=None, help="id или путь источника (для scan)")
    pmap.add_argument("--max-files", type=int, default=None)
    pmap.add_argument("--max-seconds", type=float, default=None)
    pmap.add_argument("--limit", type=int, default=50)
    pmap.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    pmap.set_defaults(func=cmd_map, needs_config=False)

    # Маршрут без конфига: вопрос «какой индекс использовать» задаётся до
    # выбора корпуса. С конфигом доступен и `query route`.
    proute = sub.add_parser("route", help="куда идти за ответом: карта и локальные индексы")
    proute.add_argument("text", nargs="?", default="", help="что ищем")
    proute.add_argument("--limit", type=int, default=10)
    proute.add_argument("--no-verify", dest="verify", action="store_false", default=True,
                        help="не сверять отпечаток рекомендованного корпуса")
    proute.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    proute.set_defaults(func=cmd_route, needs_config=False)

    # --- хранилище секретов (решение владельца 2026-10-24) ---
    psec = sub.add_parser(
        "secrets",
        help="хранилище секретов: значения, права агентов, аудит",
    )
    psec.add_argument("action", nargs="?", default="list",
                      choices=["init", "set", "list", "show", "reveal", "rm",
                               "grant", "revoke", "check", "rotate", "export",
                               "import", "policy", "audit"])
    psec.add_argument("name", nargs="?", default="", help="имя секрета")
    psec.add_argument("--kind", default=None,
                      help="тип: password, token, api_key, private_key, "
                           "certificate, connection_string, ssh_key, webhook, "
                           "note, other")
    psec.add_argument("--service", default="", help="к какому сервису относится")
    psec.add_argument("--label", default="", help="человеческое название")
    psec.add_argument("--owner", default="", help="кто отвечает за значение")
    psec.add_argument("--note", default="", help="заметка без значения")
    psec.add_argument("--tags", default="", help="метки через запятую")
    psec.add_argument("--project", default="", help="корпус или проект")
    psec.add_argument("--visibility", default=None,
                      choices=["all", "listed", "owner_only"],
                      help="кому доступна запись")
    psec.add_argument("--agents", default="",
                      help="имена агентов через запятую (для listed)")
    psec.add_argument("--expires", default="", help="срок: 2027-01-31T00:00:00Z")
    psec.add_argument("--reason", default="", help="причина выдачи (аудит)")
    psec.add_argument("--captured", action="store_true",
                      help="сохранено как встреченное (нужно включённое сохранение)")
    psec.add_argument("--from-env", default=None,
                      help="взять значение из переменной окружения")
    psec.add_argument("--from-file", default=None,
                      help="взять значение из файла")
    psec.add_argument("--passphrase-env", default=None,
                      help="переменная с парольной фразой для export/import")
    psec.add_argument("--out", default=None, help="файл снимка для export/import")
    psec.add_argument("--query", default="", help="поиск по имени и метаданным")
    psec.add_argument("--tag", default="", help="фильтр по метке")
    psec.add_argument("--limit", type=int, default=50)
    psec.add_argument("--force", action="store_true", help="перезаписать ключ")
    psec.add_argument("--verify", action="store_true",
                      help="audit: пересчитать цепочку хэшей журнала")
    psec.add_argument("--export", default=None,
                      help="audit: выгрузить журнал файлом JSONL с подписью")
    psec.add_argument("--no-sign", action="store_true",
                      help="audit --export: не подписывать выгрузку")
    psec.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    psec.set_defaults(func=cmd_secrets, needs_config=False)

    # --- издание продукта (слой изданий) ---
    ped = sub.add_parser(
        "edition",
        help="какое издание действует, что ему разрешено и чем это подтверждено",
    )
    ped.add_argument("--declared", default="",
                     help="проверить это заявленное издание вместо настройки")
    ped.add_argument("--license", default=None,
                     help="файл лицензии (по умолчанию catalog/edition.license)")
    ped.add_argument("--baseline", default=None,
                     help="файл базовой линии изданий (по умолчанию в пакете)")
    ped.add_argument("--public-key", default=None,
                     help="доверенный открытый ключ лицензии (base64); "
                          "\"-\" — не доверять ни одному ключу")
    ped.add_argument("--fingerprint", action="store_true",
                     help="отпечаток установки для заявки на лицензию "
                          "(работает на любом издании, включая Community)")
    ped.add_argument("--out", default="",
                     help="edition --fingerprint: записать отпечаток в файл")
    # --json здесь НЕ объявляется: он уже есть у главного разбора, а значение
    # подпарсера перебило бы его, и машиночитаемый вывод молча не включался.
    ped.set_defaults(func=cmd_edition, needs_config=False)

    pdg = sub.add_parser("docgraph",
                         help="документный граф: состояние слоя и план прогона")
    dsub = pdg.add_subparsers(dest="docgraph_action", required=True)
    dstatus = dsub.add_parser("status", help="что настроено и что собрано")
    dstatus.set_defaults(func=cmd_docgraph, needs_config=True)
    dbuild = dsub.add_parser("build", help="прогон извлечения (этап 2)")
    dbuild.add_argument("--dry-run", dest="dry_run", action="store_true",
                        help="только план: сколько чанков и вызовов, без сети")
    dbuild.add_argument("--limit", type=int, default=None,
                        help="ограничить число чанков в прогоне")
    dbuild.set_defaults(func=cmd_docgraph, needs_config=True)
    dthemes = dsub.add_parser("themes",
                              help="построить темы слоя (бесплатно, без модели)")
    dthemes.add_argument("--summaries", action="store_true",
                         help="собрать и сводки тем (платно: обращение к LLM на тему)")
    dthemes.add_argument("--limit", type=int, default=None,
                         help="сколько тем сводить (по умолчанию все, до предела)")
    dthemes.set_defaults(func=cmd_docgraph, needs_config=True)

    # --- резервные копии хранилища секретов ---
    # Команда стоит последней в разборе намеренно: вставка в середину сдвинула
    # бы адреса `cli.py:строка` в документации (их проверяет чекер).
    pbak = sub.add_parser(
        "backup",
        help="резервные копии хранилища секретов: состояние, копия, восстановление",
    )
    pbak.add_argument("action", nargs="?", default="status",
                      choices=("status", "run", "restore", "path"),
                      help="status — что настроено и когда копировалось; run — сделать "
                           "копии, которым пора; restore — вернуть хранилище из архива; "
                           "path — куда пишутся копии")
    pbak.add_argument("--force", action="store_true",
                      help="run: сделать копию даже при неизменном содержимом; "
                           "restore: заменить существующий ключ")
    pbak.add_argument("--kind", default="",
                      help="run: только этот тип (daily|weekly|monthly|yearly)")
    pbak.add_argument("--archive", default=None, help="restore: файл копии .zip")
    pbak.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    pbak.set_defaults(func=cmd_backup, needs_config=False)

    return p




def _run_without_config(args: argparse.Namespace, func, on_success=None) -> int:
    """Выполнить команду, которой конфигурация корпуса не требуется.

    Таких команд четыре, и у каждой своя причина: `init` конфиг создаёт,
    `catalog` читает реестр целиком, `selftest` проверяет окружение,
    `ensure` сам находит корпус по каталогу. Раньше их общий случай был
    написан только для `init`, а остальные требовали `--project` — из-за
    этого документированный первый шаг `ragraf.py catalog` не работал.

    Про `selftest` отдельно. Он назван в этом списке, но `needs_config=False`
    для него НЕ выставлен (см. разбор аргументов), и это не опечатка: сам
    тест требует конфигурацию корпуса — ему нужны пути к хранилищам и
    параметры эмбеддингов, которые берутся только из неё. Поэтому вызов
    `ragraf selftest` без `--project` отвергается кодом 2 с подсказкой,
    а не падает внутри. Формулировка в этом списке сохранена как описание
    общего механизма: команд без конфига — три.
    """
    try:
        code = int(func(args))
    except KeyboardInterrupt:
        print("прервано", file=sys.stderr)
        return EXIT_ERROR
    except IndexNotBuilt as exc:
        return _index_not_built(exc)
    except Exception as exc:
        print(f"ошибка выполнения: {type(exc).__name__}: {exc}", file=sys.stderr)
        if os.environ.get("RAGRAF_DEBUG"):
            raise
        return EXIT_ERROR
    if on_success is not None:
        on_success()
    return code


def _force_utf8_output() -> None:
    """Сделать вывод UTF-8, не полагаясь на локаль процесса.

    Зачем. На этой машине дочерний процесс, запущенный из Python без
    явной кодировки, получает cp1252. Весь текст RAGRAF — русский, поэтому
    `--help` и любой ответ с русским текстом падали в argparse с
    `UnicodeEncodeError: 'charmap' codec can't encode characters` и кодом 1:
    агент видел трассировку вместо справки и считал инструмент сломанным.

    `PYTHONIOENCODING` спасает только при непустом окружении, но внешний
    вызов может его и не поставить, поэтому потоки перенастраиваются явно.
    Ошибка замены не глушится: если потока нет (например вывод перенаправлен
    в объект без `reconfigure`), это нормальный случай и он игнорируется.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def _remember_interpreter() -> None:
    """Запомнить интерпретатор, на котором RAGRAF УСПЕШНО выполнился.

    Зачем. Внешние инструменты (например функция RAGRAF в SagaAI) должны
    запускать дочерний процесс тем же интерпретатором, иначе не найдут
    зависимости RAGRAF. В проекте SagaAI это давало ошибку
    «не установлен PyYAML»: там свой `.venv` без нужных пакетов.

    Путь записывается в файл `.interpreter` рядом с конфигом, а не
    в переменную окружения: переменную процесса не видно из другого
    процесса, а файл читается всегда.

    Почему запись только при успехе. Раньше файл перезаписывался в самом
    начале `main`, ДО разбора аргументов и загрузки конфига. Тогда неудачный
    запуск чужим интерпретатором (без PyYAML) записывал в маркер путь, который
    не работает, и этот маркер оставался таким навсегда: каждый следующий
    вызов инструмента падал с «ошибка конфигурации», хотя рабочий Python
    на машине есть. Теперь маркер — свидетельство работающего интерпретатора,
    а не след последней попытки.
    """
    import pathlib as _pathlib
    import sys as _sys

    try:
        target = _pathlib.Path(__file__).resolve().parents[2] / ".interpreter"
        current = (target.read_text(encoding="utf-8").strip()
                   if target.is_file() else "")
        me = _sys.executable or ""
        # Лишняя запись не нужна: файл не должен дёргать сторожей свежести
        # и обновлять время изменения без причины.
        if current == me:
            return
        target.write_text(me, encoding="utf-8", newline="\n")
    except Exception:
        # Неудача записи не должна мешать работе RAGRAF: это вспомогательные
        # сведения, а не часть индексации.
        pass


def main(argv: list[str] | None = None) -> int:
    # Зависимости проверяются ДО разбора аргументов: если интерпретатор без
    # PyYAML, любая операция ответила бы ConfigError без причины (bootstrap).
    from .bootstrap import ensure_runtime

    ensure_runtime("ragraf", sys.argv[1:] if argv is None else list(argv))
    # UTF-8 на вывод ставится ДО разбора аргументов: иначе справка и любой
    # русский текст падают с UnicodeEncodeError при не-UTF8 локали процесса.
    _force_utf8_output()

    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # Код 0 — это `--help`: вызов не отклонён, и шуметь не о чем.
        if int(getattr(exc, "code", 0) or 0) != 0:
            _note_bad_arguments(list(sys.argv[1:] if argv is None else argv))
        raise

    # Краткий вид ответа включается один раз на вызов и действует на все
    # ответы, которые печатает `_print`.
    global _BRIEF
    _BRIEF = bool(getattr(args, "brief", False))

    # Команды, которым конфигурация корпуса не нужна, выполняются без неё:
    # у `init` её ещё нет, `catalog` и `selftest` работают с реестром и
    # окружением целиком, `ensure` сам находит корпус по каталогу.
    # Признак ставится в разборе аргументов (`needs_config=False`).
    if getattr(args, "needs_config", True) is False:
        func = getattr(args, "func", None)
        # Маркер интерпретатора пишется только после успешного выполнения:
        # иначе один неудачный запуск чужим Python ломал бы все следующие.
        if func is cmd_init:
            return _recorded_without_config(args, func, _remember_interpreter)
        return _recorded_without_config(args, func)

    try:
        cfg = load_config(_resolve_project_arg(args.project))
    except ConfigError as exc:
        print(f"ошибка конфигурации: {exc}", file=sys.stderr)
        if args.project is None:
            print("подсказка: конфиг корпуса не указан. Для известного проекта "
                  "конфиг берётся из реестра командой:\n"
                  "  python tools/ragraf.py ensure <каталог проекта>\n"
                  "для незнакомого каталога — тем же ensure, он создаст корпус;\n"
                  "вручную конфиг создаётся так:\n"
                  "  python tools/ragraf.py init <каталог проекта>",
                  file=sys.stderr)
        return EXIT_USAGE
    except (TypeError, OSError):
        # Аргумент --project не указан: load_config получает None и падает
        # внутри. Это должно быть ПОНЯТНОЙ подсказкой, а не трассировкой:
        # агент видит трассировку как поломку инструмента и отказывается
        # от RAGRAF вместо того, чтобы создать конфигурацию.
        print("не указан проект: нужен аргумент --project.\n"
              "Для известного проекта конфиг находится по каталогу, а отставший\n"
              "индекс актуализируется — одной командой:\n"
              "  python tools/ragraf.py ensure <каталог проекта>\n"
              "Она же создаст корпус, если каталог ещё не заведён.\n"
              "Вручную конфигурация создаётся командой init:\n"
              "  python tools/ragraf.py init <каталог проекта>",
              file=sys.stderr)
        if os.environ.get("RAGRAF_DEBUG"):
            raise
        return EXIT_USAGE
    try:
        code = _recorded_run(args, args.func, cfg)
    except KeyboardInterrupt:
        print("прервано", file=sys.stderr)
        return EXIT_ERROR
    except IndexNotBuilt as exc:
        return _index_not_built(exc)
    except Exception as exc:
        print(f"ошибка выполнения: {type(exc).__name__}: {exc}", file=sys.stderr)
        if os.environ.get("RAGRAF_DEBUG"):
            raise
        return EXIT_ERROR
    # Маркер интерпретатора обновляется только успешным запуском — см.
    # _remember_interpreter: иначе один неудачный запуск чужим Python
    # ломал бы все следующие вызовы инструмента.
    _remember_interpreter()
    return code


# ---------------------------------------------------------------------------
# Документный граф: команда стоит В КОНЦЕ файла намеренно. Вставка в
# середину сдвинула бы номера строк, на которые ссылаются документы и две
# копии навыка (`tools/check_line_refs.py` держит шесть таких ссылок).
# ---------------------------------------------------------------------------
def _docgraph_denial() -> str:
    """Причина отказа по возможности `doc-graph` или пустая строка.

    Общая для двух путей запуска прохода (`docgraph build` и `index --doc-graph`):
    гейт, реализованный в одном из них, был бы половиной гейта.
    """
    from . import edition as edition_mod

    return edition_mod.feature_denial("doc-graph")


def _run_docgraph_build(cfg: ProjectConfig, limit: int | None = None) -> dict:
    """Выполнить проход извлечения по активной ревизии.

    Проход — платная часть продукта, поэтому здесь стоит ТА ЖЕ проверка издания,
    что и у операций чтения. Без неё гейт закрывал бы чтение и открывал запись:
    `docgraph build` строил бы слой под Community, а `entity_neighbors` его не
    показывал.

    Ревизия берётся из паспорта (`rev.json`) — той же, по которой отвечают
    операции чтения. Проход пишет слой В АКТИВНУЮ ревизию: так же поступает
    живой слой баз (`cmd_db`), и второй ревизии ради фактов никто не заводит.
    """
    from . import docgraph as docgraph_mod
    from . import docgraph_extract as extract_mod
    from .facade import Facade

    denial = _docgraph_denial()
    if denial:
        return {
            "op": "docgraph_build", "index_rev": "", "collected": False,
            "skipped": False, "code": "edition_refused", "reason": denial,
            "llm": {"state": "unknown", "configured": False,
                    "reason": "проверка не выполнялась: проход не разрешён изданием"},
            "stats": {"chunks": 0, "calls": 0, "cache_hits": 0, "entities": 0,
                      "mentions": 0, "relations": 0,
                      "would_write": {"entities": 0, "mentions": 0, "relations": 0},
                      "rejected": {}},
            "notes": [denial], "seconds": 0.0,
            "fingerprint": {"current": "", "recorded": "", "matches": False},
        }

    facade = Facade(cfg, tool="cli", telemetry=False, watch=False)
    try:
        rev = facade.current_rev()
    finally:
        facade.close()
    if not rev:
        return {
            "op": "docgraph_build", "index_rev": "", "collected": False,
            "skipped": False, "code": "no_revision",
            "reason": "в корпусе нет активной ревизии: сначала `ragraf index`",
            "llm": {"state": "unknown", "configured": False,
                    "reason": "проверка не выполнялась"},
            "stats": {"chunks": 0, "calls": 0, "cache_hits": 0, "entities": 0,
                      "mentions": 0, "relations": 0,
                      "would_write": {"entities": 0, "mentions": 0, "relations": 0},
                      "rejected": {}},
            "notes": [], "seconds": 0.0,
            "fingerprint": docgraph_mod.current_fingerprint(),
        }
    return extract_mod.run(cfg, str(rev), limit=limit)


def _run_docgraph_themes(cfg: ProjectConfig, *, summaries: bool = False,
                         limit: int | None = None) -> dict:
    """Построить темы слоя: кластеры бесплатны, сводки — только по флагу.

    Гейт тот же, что у прохода извлечения: темы читают слой, который объявлен
    возможностью `doc-graph`. Разница только в цене: кластеры считаются без
    модели и без сети, поэтому их можно пересобирать сколько нужно.
    """
    from . import llm as llm_mod
    from . import settings as settings_mod
    from . import store
    from . import themes as themes_mod
    from .facade import Facade

    denial = _docgraph_denial()
    result: dict = {"op": "docgraph_themes", "index_rev": "", "collected": False,
                    "code": "", "reason": "", "themes": 0, "summaries": 0,
                    "notes": [], "limits": {"min_weight": themes_mod.MIN_WEIGHT_DEFAULT,
                                            "max_size": themes_mod.MAX_SIZE}}
    if denial:
        result.update(code="edition_refused", reason=denial, notes=[denial])
        return result

    facade = Facade(cfg, tool="cli", telemetry=False, watch=False)
    try:
        rev = facade.current_rev()
    finally:
        facade.close()
    result["index_rev"] = str(rev or "")
    if not rev:
        result.update(code="no_revision",
                      reason="в корпусе нет активной ревизии: сначала `ragraf index`")
        return result

    conn = None
    try:
        conn = store.connect(cfg.lexvec_db)
        built = themes_mod.build(conn, rev)
        result["themes"] = int(built.get("stored") or 0)
        result["stats"] = {key: built.get(key) for key in
                           ("mentions", "edges", "kept_edges", "components")}
        if built.get("reason"):
            result["notes"].append(str(built["reason"]))
        result["collected"] = bool(built.get("themes"))
        if summaries and built.get("themes"):
            values = dict(settings_mod.DEFAULTS)
            try:
                values.update(dict(settings_mod.SettingsStore().load()))
            except Exception:  # noqa: BLE001 — настройки не имеют права ронять команду
                pass
            client = llm_mod.LLMClient(cfg, config=llm_mod.config_from_settings(values))
            state = client.status()
            if not state.get("configured"):
                result.update(code=themes_mod.DEGRADE_NO_LLM,
                              reason=str(state.get("reason") or "LLM не настроен"))
                result["notes"].append(themes_mod.describe_degraded(
                    themes_mod.DEGRADE_NO_LLM, result["reason"]))
            else:
                summary_stats = themes_mod.summaries(
                    conn, rev, client,
                    limit=int(limit) if limit else themes_mod.MAX_THEMES,
                    model=str(values.get("llm_model") or ""))
                result["summaries"] = int(summary_stats.get("written") or 0)
                result["notes"].extend(str(n) for n in summary_stats.get("notes") or [])
                if summary_stats.get("reason"):
                    result["notes"].append(str(summary_stats["reason"]))
        return result
    except Exception as exc:  # noqa: BLE001 — отказ обязан быть текстом
        result.update(code="themes_failed", reason=f"{type(exc).__name__}: {exc}")
        return result
    finally:
        if conn is not None:
            conn.close()


def cmd_docgraph(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Документный граф: состояние слоя и план прогона.

    Две подкоманды, и обе без сети. `status` отвечает, что настроено и что
    собрано; `build --dry-run` считает вход будущего прогона — именно тогда он и
    нужен, когда LLM ещё не настроен.

    Извлечения на этом этапе нет, поэтому `build` без `--dry-run` отказывает
    кодом 2 с названной причиной. Молча ничего не сделать значило бы выдать
    несобранный слой за собранный — тот самый класс дефекта, ради которого
    заведено правило «нет данных и не собрано различаются полем и причиной».
    """
    from . import docgraph as docgraph_mod

    action = str(getattr(args, "docgraph_action", "") or "status")
    try:
        if action == "status":
            data = docgraph_mod.build_status(cfg)
        elif action == "themes":
            data = _run_docgraph_themes(cfg,
                                        summaries=bool(getattr(args, "summaries", False)),
                                        limit=getattr(args, "limit", None))
        elif getattr(args, "dry_run", False):
            data = docgraph_mod.build_plan(cfg, limit=getattr(args, "limit", None))
        else:
            data = _run_docgraph_build(cfg, limit=getattr(args, "limit", None))
    except Exception as exc:  # noqa: BLE001 — отказ обязан быть текстом, а не трассировкой
        print(f"docgraph: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if args.json:
        _print(data, True)
    else:
        _print_docgraph(data)
    # Код возврата называет ФАКТ, и только у сборки. У `status` и сухого
    # прогона он всегда успешный: это отчёты, а не работа. Молчаливый ноль при
    # отказе провайдера означал бы «всё хорошо» там, где не собрано ничего.
    if action == "build" and not getattr(args, "dry_run", False):
        return EXIT_OK if data.get("collected") else EXIT_ERROR
    return EXIT_OK


def _print_docgraph(data: dict) -> None:
    """Текстовый ответ `docgraph`: состояние, отпечаток, слой, план.

    Печатается то же, что отдаётся в JSON, и теми же словами: два формата одного
    ответа расходятся ровно так, как когда-то разошлись два списка операций.
    """
    op = data.get("op")
    llm = data.get("llm") or {}
    print(f"[{op}] ревизия {data.get('index_rev') or '—'} "
          f"состояние {data.get('capability')}")
    print(f"  LLM: {llm.get('state')} "
          f"({'настроен' if llm.get('configured') else 'НЕ настроен'}), "
          f"провайдер {llm.get('provider')}, модель {llm.get('model') or '—'}, "
          f"адрес {llm.get('base_url')}")
    if llm.get("reason"):
        print(f"    причина: {llm['reason']}")
    fp = data.get("fingerprint") or {}
    if isinstance(fp, dict):
        parts = fp.get("parts") or {}
        print(f"  отпечаток: {str(fp.get('current') or '')[:16]}… "
              f"записан: {'да' if fp.get('recorded') else 'нет'} "
              f"совпадает: {'да' if fp.get('matches') else 'нет'}")
        if parts:
            print(f"    вход: модель {parts.get('model') or '—'}, "
                  f"промпт {parts.get('prompt_version') or '—'}, "
                  f"температура {parts.get('temperature')}, "
                  f"извлечение {parts.get('extraction')}")
    layer = data.get("layer") or {}
    if layer:
        print(f"  слой: документов {layer.get('documents', 0)}, "
              f"чанков {layer.get('chunks', 0)}, "
              f"сущностей {layer.get('entities', 0)}, "
              f"упоминаний {layer.get('mentions', 0)}, "
              f"отношений {layer.get('relations', 0)}, "
              f"тем {layer.get('themes', 0)}, "
              f"сводок {layer.get('summaries', 0)}")
    stats = data.get("stats") or {}
    if stats:
        would = stats.get("would_write") or {}
        print(f"  проход: чанков {stats.get('chunks', 0)}, "
              f"отправлено {stats.get('chunks_sent', 0)}, "
              f"вызовов {stats.get('calls', 0)}, из кэша {stats.get('cache_hits', 0)}")
        print(f"  слой: сущностей {stats.get('entities', 0)}, "
              f"упоминаний {stats.get('mentions', 0)}, "
              f"отношений {stats.get('relations', 0)}"
              + ("" if not would.get("entities") else
                 f"; к записи было: сущностей {would.get('entities')}, "
                 f"упоминаний {would.get('mentions')}, "
                 f"отношений {would.get('relations')}")
              + (" (пропущено: вход не изменился)" if data.get("skipped") else ""))
        rejected = stats.get("rejected") or {}
        if rejected:
            print("  отказы разбора: " + ", ".join(
                f"{k}={v}" for k, v in sorted(rejected.items())))
    if (data.get("op") == "docgraph_build" and not data.get("collected")
            and data.get("reason")):
        print(f"  НЕ СОБРАНО ({data.get('code') or 'код не назван'}): {data['reason']}")
    plan = data.get("plan") or {}
    if plan:
        print(f"  план: чанков {plan.get('chunks')} "
              f"(в прогон {plan.get('chunks_selected')}), "
              f"вызовов {plan.get('calls_estimated')}, "
              f"знаков {plan.get('chars')} (~{plan.get('tokens_estimated')} токенов), "
              f"в кэше уже {plan.get('cached_rows')}")
    integrity = data.get("integrity") or {}
    if integrity:
        verdict = "норма" if integrity.get("ok") else "НАРУШЕНИЯ"
        print(f"  целостность слоя: {verdict}, "
              f"проблем {len(integrity.get('problems') or [])}")
        if integrity.get("reason"):
            print(f"    {integrity['reason']}")
    for note in data.get("notes") or []:
        print(f"  · {note}")


def cmd_backup(args: argparse.Namespace) -> int:
    """Резервные копии хранилища секретов: состояние, копия, восстановление."""
    import json as _json

    from . import backups as backups_mod

    action = str(getattr(args, "action", None) or "status")

    def emit(data: dict) -> int:
        if getattr(args, "json", False):
            print(_json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return EXIT_OK

    if action == "path":
        data = backups_mod.status()
        print(data["root"])
        return emit(data)

    if action == "run":
        kinds = [item.strip() for item in str(getattr(args, "kind", "") or "").split(",")
                 if item.strip()] or None
        report = backups_mod.run(force=bool(getattr(args, "force", False)), kinds=kinds)
        if getattr(args, "json", False):
            return emit(report)
        if not report.get("ok"):
            print(f"копия не сделана: {report.get('reason')}", file=sys.stderr)
            return EXIT_ERROR
        for path in report.get("written") or []:
            print(f"записано: {path}")
        for item in report.get("skipped") or []:
            print(f"пропущено ({item['kind']}): {item['reason']}")
        if not report.get("written") and not report.get("skipped"):
            print(f"нечего делать: {report.get('reason')}")
        return EXIT_OK

    if action == "restore":
        archive = getattr(args, "archive", None)
        if not archive:
            restorable = backups_mod.recent_files(backups_mod.settings_values()["root"])
            print("укажите --archive; доступные копии:")
            for item in restorable:
                print(f"  {item['path']}  ({item['bytes']} Б, {item['at']})")
            return EXIT_USAGE
        result = backups_mod.restore(Path(archive), force=bool(getattr(args, "force", False)))
        if getattr(args, "json", False):
            print(_json.dumps(result, ensure_ascii=False, indent=2, default=str))
            return EXIT_OK if result.get("ok") else EXIT_ERROR
        if not result.get("ok"):
            print(f"восстановление не выполнено: {result.get('reason')}", file=sys.stderr)
            return EXIT_ERROR
        print("восстановлено: " + ", ".join(result.get("restored") or []))
        if result.get("safeguard"):
            print(f"прежнее состояние сохранено: {result['safeguard']}")
        return EXIT_OK

    # status
    data = backups_mod.status()
    if getattr(args, "json", False):
        return emit(data)
    vault = data["vault"]
    print(f"хранилище: {vault['db']} ({vault['db_bytes']} Б)")
    print(f"ключ:      {vault['key']} — {'есть' if vault['key_exists'] else 'НЕТ'}")
    print(f"копии:     {data['root']}" +
          ("  (путь по умолчанию)" if data["root_is_default"] else "") +
          ("" if data["root_exists"] else "  — каталога ещё нет"))
    for kind in data["kinds"]:
        state = "вкл." if kind["enabled"] else "выкл."
        last = kind.get("at") or "—"
        period = kind.get("period") or "—"
        due = "пора" if kind["due"] else "не пора"
        print(f"  {kind['kind']:<8} {state:<5} период {period:<10} последняя {last} ({due})")
    for item in data["recent"][:8]:
        print(f"  · {item['kind']}: {item['path']} — {item['bytes']} Б, {item['at']}")
    return EXIT_OK


def _record_cli_measure(args: argparse.Namespace, code: int, ms: float) -> None:
    """Строка замера W7 на CLI-команду (ab-v2-journal-complete).

    Раньше замер писали только query-операции (фасад), а non-query CLI
    (`ensure`, `index`, `catalog`, `usage`, …) не оставляли следа вовсе —
    полноту журнала A/B было нечем посчитать. `query` сюда не входит: там
    строки пишет фасад по операциям, и вторая строка была бы дублем.
    Ошибка записи называет себя в stderr и НЕ меняет код возврата команды.
    """
    try:
        cmd = str(getattr(args, "cmd", "") or "")
        if not cmd or cmd == "query":
            return
        from . import measure as measure_mod

        if not measure_mod.enabled():
            return
        measure_mod.record(
            op=cmd, payload="", ms=ms, found=(code == EXIT_OK), stale=False,
            rev="", exit_code=int(code), args_text=cmd, hits=None,
            accepted=1 if code == EXIT_OK else 0,
        )
    except Exception as exc:  # noqa: BLE001 — журнал не ломает команду
        print(f"[ragraf-measure] запись команды не выполнена: "
              f"{type(exc).__name__}: {exc}", file=sys.stderr)


def _recorded_without_config(args: argparse.Namespace, func, on_success=None) -> int:
    """`_run_without_config` + строка замера (ab-v2-journal-complete)."""
    t0 = time.perf_counter()
    code = _run_without_config(args, func, on_success)
    _record_cli_measure(args, code, (time.perf_counter() - t0) * 1000.0)
    return code


def _recorded_run(args: argparse.Namespace, func, cfg: ProjectConfig) -> int:
    """Выполнить команду CLI с конфигом и записать строку замера.

    Исключение не глотается: оно уходит в прежние обработчики `main`, а в
    журнале остаётся строка с кодом ошибки (INTERNAL). Код возврата прежний.
    """
    t0 = time.perf_counter()
    exit_code = EXIT_ERROR
    try:
        code = int(func(args, cfg))
        exit_code = code
        return code
    finally:
        _record_cli_measure(args, exit_code, (time.perf_counter() - t0) * 1000.0)


if __name__ == "__main__":
    raise SystemExit(main())
