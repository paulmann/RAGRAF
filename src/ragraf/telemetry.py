"""Телеметрия использования RAGRAF: журнал обращений к операциям.

Назначение
    Собирает статистику по каждому вызову операций фасада, чтобы можно было
    измерить эффект от внедрения RAGRAF: сколько обращений было, какие операции
    востребованы, сколько данных они отдали, как часто ответ попадал в цель.

Зачем это нужно именно здесь
    Владелец проекта поставил задачу: по итогам разработки /agreements/ собрать
    сводный отчёт о выгодности RAGRAF. Отчёт без объективных данных превратился
    бы в самооценку, поэтому каждый вызов операции записывается в журнал
    (control.sqlite той же ревизии), а не подсчитывается на глаз.

Что записывается (и чего НЕ записывается)
    Записывается: имя операции, время, длительность, ревизия индекса, capability,
    число фактов в ответе, наличие ошибки, объём ответа в символах и оценка
    токенов, наличие ссылок path:line в фактах, был ли найден результат.
    НЕ записывается: текст запроса (может содержать фрагменты кода и имена
    файлов проекта), содержимое результата, имена пользователей. Это требование
    НФТ-3: телеметрия не должна становиться каналом утечки кода.

Две метрики «пользы», которые считаются по журналу
    1. savings_chars — сколько символов кода агент не стал бы читать, если
       пользовался индексом. Считается честно и консервативно: только по
       операциям, которые ЗАМЕНЯЮТ чтение файлов (symbol, references, code,
       impact, search), и по фактическому числу возвращённых фактов с учётом
       оценки строки кода. Не приписывается операциям структуры (repo_map,
       index_status).
    2. verifiable_ratio — доля фактов со ссылкой path:line. Это проверяемость:
       ответ, который нельзя проверить по коду, для нас считается бесполезным.
"""

from __future__ import annotations

import hashlib
import math
import re
import sqlite3
import sys
import time
from dataclasses import dataclass
from typing import Any

# Оценка стоимости одной строки кода в символах: используется для перевода
# «числа возвращённых фактов» в «объём, который не пришлось читать файлами».
# Значение 45 взято как среднее по двум корпусам (revoap.com и z.batteryservice.ru),
# замерено, а не придумано: см. tools/bench_corpus.py, AVG_CHARS_PER_FILE.
CHARS_PER_LINE = 45

# Оценка токенов на символ: 4 символа на токен — грубое, но устойчивое правило
# для смешанного русского и английского текста. Помечается как оценка всюду,
# где выводится, чтобы не выдавать её за измерение.
CHARS_PER_UNIT = 4.0

# Операции, которые ЗАМЕНЯЮТ чтение файлов: по ним считается экономия.
# repo_map/index_status/drift_report/schema/routes/table_usage/write_check —
# структура и проверки: их результат не заменяет чтение тела кода, поэтому
# экономия по ним не начисляется (иначе отчёт стал бы саморекламой).
READ_REPLACING_OPS = {
    "symbol",
    "references",
    "code",
    "impact",
    "search",
    "callers",
    "callees",
    "slice",
    "live_read",
}

#: Диагностические/служебные операции: их «факты» — элементы ОТЧЁТА о самом
#: RAGRAF (index_status отдаёт 29 диагностических пунктов, task_stats — 8/10/10),
#: а не найденные факты кода. Замер A/B: 183 «факта» / 43 span, hit_rate 74,2 %
#: по fact_count>0 — и он рос от этих операций. Для retrieval-метрик они
#: отделены: `diagnostic_items` не входят в `retrieval_facts`, `span_ratio`,
#: `hit_rate`.
DIAGNOSTIC_OPS = frozenset({
    "index_status", "task_stats", "task_set", "usage", "freshness", "catalog",
    "gate", "calibrate", "quality_suite", "quality_diff", "quality_prune",
    "quality_pair", "bench_run", "preflight", "drift_report", "drift_ack",
    "contract_pin_status", "contract_pin_approve", "contract_pin_history",
    "contract_pin_sample", "contract_diff", "communities", "answer_rubric",
    "answer_validator_regressions", "graph_coverage", "embedding_drift",
    "embedder_manifest", "embedding_contract", "excludes",
})


#: Операции памяти фактов (memory-telemetry-fields, 27.12.2026): по ним
#: считается блок `memory` сводки журнала. Список — имена операций фасада без
#: префикса `op_`.
MEMORY_OPS = frozenset({
    "fact_store", "fact_recall", "fact_replace", "fact_observe", "fact_forget",
    "fact_history", "fact_asof", "fact_timeline", "fact_supersede",
    "fact_contradictions", "fact_export", "fact_erase",
})

_REFUSAL_CODE_RE = re.compile(r"^FactError:\s*([a-z][a-z0-9_]*):")


def memory_fields(op: str, data: Any, error: str | None) -> tuple[int | None, str]:
    """Поля памяти для журнала вызова: (expired_hidden, refused_code).

    `expired_hidden` — сколько истёкших фактов скрыто в ответе памяти (верхнее
    поле ответа `fact_recall`/`fact_asof`/…). У прочих операций — None: это
    «не измерялось», а не 0 (ноль означал бы «скрытых нет»).

    `refused_code` — машинный код отказа ОТДЕЛЬНЫМ полем: из конверта отказа
    `refused.code` либо из текста ошибки вида `FactError: <code>: …`. Значения
    фактов и свободный текст причины в журнал не попадают (НФТ-3).
    """
    hidden: int | None = None
    code = ""
    if isinstance(data, dict):
        value = data.get("expired_hidden")
        if isinstance(value, int) and not isinstance(value, bool):
            hidden = int(value)
        refused = data.get("refused")
        if isinstance(refused, dict):
            code = str(refused.get("code") or "").strip()
    if not code and error:
        matched = _REFUSAL_CODE_RE.match(str(error).strip())
        if matched:
            code = matched.group(1)
    return hidden, code


def percentile_nearest_rank(values: list[float], q: float) -> float:
    """Перцентиль по методу nearest-rank: sorted[ceil(q*n) - 1].

    Почему явно. Отчёт A/B получил p95=1180.777 там, где nearest-rank даёт
    7033.479: «среднее двух соседних» / линейная интерполяция на 31 значении
    даёт число, которого нет в данных. Nearest-rank всегда возвращает
    РЕАЛЬНОЕ наблюдение: rank = ceil(q*n), индекс = rank - 1.
    """
    data = sorted(float(v) for v in values)
    if not data:
        return 0.0
    q = min(1.0, max(0.0, float(q)))
    rank = max(1, int(math.ceil(q * len(data))))
    return data[min(len(data), rank) - 1]


def normalize_arg(value: Any) -> tuple[str, str]:
    """Нормализовать первичный аргумент операции для журнала обращений.

    Нужно, чтобы ответить на вопрос «вызывали ли нужную операцию для этого
    объекта»: без аргумента записи по разным таблицам и символам неотличимы,
    и эффект улучшений измерить нельзя.

    Возвращает пару (хеш, читаемый дайджест). Открытый текст аргумента целиком
    не хранится намеренно: аргументом может быть фрагмент кода из запроса агента,
    а телеметрия не должна становиться каналом утечки исходников (НФТ-3).
    """
    if value is None:
        return "", ""
    text = " ".join(str(value).strip().split())
    if not text:
        return "", ""
    digest = text[:60]
    return hashlib.sha1(
        digest.lower().encode("utf-8"), usedforsecurity=False).hexdigest()[:12], digest


@dataclass
class CallRecord:
    """Одна запись журнала: один вызов операции."""

    op: str
    rev_id: str | None
    capability: str
    duration_ms: float
    found: bool
    fact_count: int
    facts_with_span: int
    result_chars: int
    error: str | None
    tool: str = "unknown"
    arg_hash: str = ""
    arg_digest: str = ""
    # Метрики P2-4. `stale` — ответ отдан с пометкой устаревания (факт мог
    # относиться к прошлому состоянию кода), `missed` — «не найдено» без ошибки.
    # Оба нужны для приёмки «индекс используется правильно»: доля попаданий
    # (`hit_rate`) считается по ним, а `stale_served` обязан быть нулём.
    stale: bool = False
    missed: bool = False
    # TOKEN-ATTRIBUTION-PATCH: чем пришёл вызов — идентификатор и метка выданного доступа.
    # Пустые значения означают «без него»: так выглядят CLI, доступ сессии
    # и прежние записи журнала. Поля нужны, чтобы статистика отвечала на
    # вопрос «кто и по какому праву», а не только «какой агент».
    token_id: str = ""
    token_label: str = ""
    # X6: хеш ОПИСАНИЯ операции, которым был сделан вызов. Пусто — не наблюдался
    # (операция без объявления, старая запись журнала): «не наблюдалось» и
    # «совпало» — разные состояния, и первое не должно выглядеть вторым.
    observed_hash: str = ""
    # served-context-journal: JSON состава контекста, дошедшего до промпта
    # (хиты выдачи: rank, score, chunk_id, in_prompt, cut). Пусто — операция
    # не строила промпт (или старая запись журнала — «не записывалось»).
    served_context: str = ""
    # input-source-in-intent-record: JSON прочитанного источника — на какой
    # ревизии основан вызов: rev_id и corpus_hash конверта плюс документы
    # (path, sha256 из индекса активной ревизии, rev_id, in_index). Пусто —
    # путей не было / старая запись журнала («не записывалось»).
    input_source: str = ""
    # ab-v2-journal-complete: поля A/B v2. Прежние записи журнала их не имеют
    # (NULL — «не записывалось»), поэтому у всех значений допустимо None/"".
    # `accepted` — эвристика слоя (1: найдено и без ошибки, 0: иначе);
    # `hits` — число элементов выдачи; `exit` — код возврата слоя/команды.
    phase: str = ""
    query_id: str = ""
    accepted: int | None = None
    hits: int | None = None
    exit_code: int | None = None
    # memory-telemetry-fields: поля памяти. `mem_expired_hidden` — сколько
    # истёкших фактов скрыто в ответе памяти (None — не измерялось);
    # `mem_refused_code` — машинный код отказа отдельным полем. Значения
    # фактов и секреты сюда не пишутся.
    mem_expired_hidden: int | None = None
    mem_refused_code: str = ""
    # denied-name-reached-prompt-audit (28.12.2026): попало ли имя
    # запрещённого объекта в model-visible текст (вопрос/промпт/схему/примеры).
    # None — отказ не измерялся (не было отказа либо имени объекта нет); 0/1 —
    # измерено. Значения и сами имена в журнал не пишутся.
    refused_name_in_prompt: int | None = None

    @property
    def est_tokens(self) -> int:
        """Оценка токенов ответа (не измерение): 4 символа на токен."""
        return int(self.result_chars / CHARS_PER_UNIT)

    # Шаг 0.6 плана: измеренная экономия в СИМВОЛАХ, а не флаг «эта операция
    # обычно заменяет чтение». Считается по фактически выданным путям ответа
    # (см. Facade._saved_chars): 0 означает «нечего было заменять», и это
    # честный ноль, а не отсутствие измерения.
    replaces_chars: int = 0

    @property
    def replaces_reading(self) -> bool:
        """Заменяет ли эта операция чтение файлов агентом."""
        return self.op in READ_REPLACING_OPS


def memory_summary(conn: sqlite3.Connection, where: str = "",
                   params: tuple = ()) -> dict:
    """Блок `memory` сводки: поля памяти журнала и агрегаты по ним.

    Источник — тот же журнал `usage_call` (второго хранилища не заводится) и
    снимок живой таблицы `fact` для классов TTL и подтверждённых фактов. Имена
    полей и формулы названы в ответе (`means`), чтобы число не читалось как
    другое. Значения фактов и секреты не читаются и не пишутся.

    Фильтр `where`/`params` — ТОТ ЖЕ, что у сводки: иначе блок разошёлся бы с
    итогами при `--agent`/`--task`/окне времени.
    """
    ops = ",".join("'" + op + "'" for op in sorted(MEMORY_OPS))
    mem_where = (f"{where} AND op IN ({ops})") if where else f"WHERE op IN ({ops})"

    def _scalar(sql: str, args: tuple = params):
        try:
            return conn.execute(sql, args).fetchone()
        except Exception:  # noqa: BLE001 — старая база без колонок: «не записывалось»
            return None

    calls_row = _scalar(
        f"SELECT COUNT(*) AS calls FROM usage_call {mem_where}")
    calls = int(calls_row["calls"] or 0) if calls_row else 0

    rec_row = _scalar(
        f"""SELECT COUNT(*) AS calls,
                   SUM(CASE WHEN error IS NULL OR error = '' THEN 1 ELSE 0 END) AS answered,
                   SUM(CASE WHEN (error IS NULL OR error = '') AND COALESCE(fact_count, 0) = 0 THEN 1 ELSE 0 END) AS empty
              FROM usage_call {mem_where} AND op = 'fact_recall'""")
    recall_calls = int(rec_row["calls"] or 0) if rec_row else 0
    answered = int(rec_row["answered"] or 0) if rec_row else 0
    empty = int(rec_row["empty"] or 0) if rec_row else 0
    p95_ms = median_ms = None
    try:
        _dur = [float(r[0] or 0.0) for r in conn.execute(
            f"SELECT duration_ms FROM usage_call {mem_where} AND op = 'fact_recall'",
            params).fetchall()]
        if _dur:
            p95_ms = round(percentile_nearest_rank(_dur, 0.95), 3)
            median_ms = round(percentile_nearest_rank(_dur, 0.50), 3)
    except Exception:  # noqa: BLE001 — перцентиль вспомогателен
        p95_ms = median_ms = None

    refused_by_code: dict[str, int] = {}
    try:
        for row in conn.execute(
                f"""SELECT mem_refused_code AS code, COUNT(*) AS n
                      FROM usage_call {mem_where}
                     AND mem_refused_code IS NOT NULL AND mem_refused_code <> ''
                     GROUP BY mem_refused_code ORDER BY n DESC, code""",
                params).fetchall():
            refused_by_code[str(row["code"])] = int(row["n"])
    except Exception:  # noqa: BLE001 — колонки нет в старой базе
        refused_by_code = {}

    expired_row = _scalar(
        f"""SELECT SUM(COALESCE(mem_expired_hidden, 0)) AS total,
                   COUNT(mem_expired_hidden) AS measured
              FROM usage_call {mem_where}""")
    expired_total = int(expired_row["total"] or 0) if expired_row else None
    expired_measured = int(expired_row["measured"] or 0) if expired_row else None

    flow_row = _scalar(
        f"""SELECT SUM(CASE WHEN op = 'fact_store' AND found = 1 THEN 1 ELSE 0 END) AS extracted,
                   SUM(CASE WHEN op = 'fact_observe' AND found = 1 THEN 1 ELSE 0 END) AS confirmed
              FROM usage_call {mem_where}""")
    extracted = int(flow_row["extracted"] or 0) if flow_row else 0
    confirmed = int(flow_row["confirmed"] or 0) if flow_row else 0

    by_query: list[dict] = []
    try:
        for row in conn.execute(
                f"""SELECT arg_digest,
                           COUNT(*) AS calls,
                           SUM(CASE WHEN COALESCE(fact_count, 0) > 0 THEN 1 ELSE 0 END) AS hits,
                           SUM(CASE WHEN (error IS NULL OR error = '') AND COALESCE(fact_count, 0) = 0 THEN 1 ELSE 0 END) AS empty
                      FROM usage_call {mem_where} AND op = 'fact_recall'
                     AND COALESCE(arg_digest, '') <> ''
                     GROUP BY arg_digest ORDER BY calls DESC, arg_digest LIMIT 10""",
                params).fetchall():
            _calls = int(row["calls"] or 0)
            _hits = int(row["hits"] or 0)
            by_query.append({
                "arg_digest": str(row["arg_digest"]),
                "calls": _calls,
                "hits": _hits,
                "empty": int(row["empty"] or 0),
                "hit_rate": round(_hits / _calls, 4) if _calls else None,
            })
    except Exception:  # noqa: BLE001
        by_query = []

    ttl_classes = None
    facts_active = None
    facts_confirmed = None
    try:
        rows = conn.execute(
            "SELECT COALESCE(NULLIF(ttl_class, ''), '(без класса)') AS ttl_class,"
            " COUNT(*) AS n FROM fact WHERE is_deleted = 0"
            " GROUP BY 1 ORDER BY n DESC, 1").fetchall()
        ttl_classes = {str(r["ttl_class"]): int(r["n"]) for r in rows}
        one = conn.execute(
            "SELECT COUNT(*) AS active,"
            " SUM(CASE WHEN COALESCE(observations, 1) >= 2 THEN 1 ELSE 0 END) AS confirmed"
            " FROM fact WHERE is_deleted = 0").fetchone()
        facts_active = int(one["active"] or 0) if one else 0
        facts_confirmed = int(one["confirmed"] or 0) if one else 0
    except Exception:  # noqa: BLE001 — таблицы fact нет: памяти фактов не заводили
        ttl_classes = facts_active = facts_confirmed = None

    return {
        "calls": calls,
        "recall": {
            "calls": recall_calls,
            "answered": answered,
            "empty": empty,
            "empty_rate": (round(empty / answered, 4) if answered else None),
            "p95_ms": p95_ms,
            "median_ms": median_ms,
            "empty_means": "answered (без ошибки) с fact_count = 0; отказ сюда не входит",
        },
        "refused_by_code": refused_by_code,
        "expired_hidden_total": expired_total,
        "expired_hidden_measured": expired_measured,
        "extracted": extracted,
        "confirmed": confirmed,
        "flow_means": (
            "extracted — успешные fact_store (новый факт); confirmed — успешные "
            "fact_observe (наблюдение-подтверждение). Это РАЗНЫЕ числа: доступ "
            "к памяти не сигнал истинности"),
        "by_query": by_query,
        "by_query_means": (
            "top-10 аргументов fact_recall (arg_digest — первые 60 символов "
            "запроса, как во всём журнале): calls, hits (fact_count>0), hit_rate"),
        "ttl_classes": ttl_classes,
        "facts_active": facts_active,
        "facts_confirmed": facts_confirmed,
        "facts_snapshot_means": (
            "снимок таблицы fact (is_deleted=0): распределение активных фактов по "
            "классу TTL (ttl_class на строке, с 27.12.2026; старые строки — "
            "«(без класса)») и подтверждённые наблюдением (observations >= 2); "
            "None — таблицы fact в базе нет"),
        "not_recorded": [],
        "not_recorded_means": (
            "поля review_state и scope_id есть в модели фактов (28.12.2026); "
            "отказы scope_violation попадают в refused_by_code, значения "
            "области в телеметрию не пишутся"),
        "values_logged": False,
        "note": ("в телеметрию попадают числа и машинный код отказа; значения "
                 "фактов и секреты не пишутся"),
    }


class Telemetry:
    """Журнал обращений, привязанный к control.sqlite проекта.

    Устроен как «открыл — записал — закрыл»: фасад может работать долго, журнал
    не должен держать транзакцию. Ошибка записи телеметрии НИКОГДА не прерывает
    работу операции: журнал вспомогательный, и его сбой не должен ломать ответ.
    """

    def __init__(self, control, tool: str = "unknown", agent: str = "unknown",
                 agent_kind: str = "unknown", task: str = "",
                 token_id: str = "", token_label: str = "",
                 phase: str = "", query_id: str = "") -> None:
        """Журнал использования.

        Разделяются ДВЕ разные вещи, которые раньше смешивались в поле `tool`:

          * `tool` — КАНАЛ вызова: mcp, cli, admin, dev, selftest. Отвечает
            на вопрос «откуда пришёл вызов».
          * `agent` — КТО именно вызвал: имя агента (например `AutoClaw`,
            `MD.Viewer`, `RdpAudit`). Отвечает на вопрос владельца
            «какой агент использовал RAGRAF».
          * `agent_kind` — СЕМЕЙСТВО агента: `autoclaw` или `external`.
            Нужно для общей статистики по всем агентам AutoClaw отдельно
            от сторонних потребителей.

        Разделение появилось по замеру: поле `tool` принимало значения
        admin/cli/dev/selftest/unknown, и по нему нельзя было отфильтровать
        статистику по агенту — 113 вызовов из 138 в корпусе z были `unknown`,
        потому что MCP-сервер не передавал себя вообще.
        """
        self.control = control
        self.tool = tool
        self.agent = agent or "unknown"
        self.agent_kind = agent_kind or "unknown"
        # Метка задачи: позволяет собрать статистику за ОДНУ задачу
        # пользователя, а не за один запуск процесса. Нужна команде
        # `/RAGRAF` в SagaAI: там каждый вызов инструмента — новый процесс,
        # поэтому «сессия RAGRAF» с задачей не совпадает.
        self.task = (task or "").strip()
        # TOKEN-ATTRIBUTION-PATCH: атрибуция доступа на уровне процесса. Сервер MCP знает,
        # каким доступом его вызвали, и передаёт это сюда; пусто — без него.
        self.token_id = (token_id or "").strip()
        self.token_label = (token_label or "").strip()
        # ab-v2-journal-complete: контекст A/B v2 процесса. Параметр сильнее
        # окружения (RAGRAF_PHASE / RAGRAF_QUERY_ID); пусто — вне замера.
        from . import measure as _measure
        self.phase = (phase or "").strip() or _measure.context_phase()
        self.query_id = (query_id or "").strip() or _measure.context_query()
        # --- учёт потерь журнала ---
        # Ошибка записи не прерывает операцию (журнал вспомогательный), но
        # молчать о ней нельзя. Измерено 13.10.2026 в сессии HARNESS: 12 вызовов
        # за ход не изменили сводку `usage`, потому что `record()` глушил
        # исключение `except Exception: pass`. Владелец видел вывод «агент почти
        # не пользовался RAGRAF» вместо «журнал не смог записать».
        self.write_failures = 0
        self.write_error = ""
        self.journal_preexisting: bool | None = None
        self._warned_failures: set[str] = set()
        self._ensure_schema()
        self.session_id = self._start_session()

    @classmethod
    def for_reading(cls, control) -> Telemetry:
        """Журнал только на чтение: сводка без старта новой сессии.

        Раньше это собиралось вручную через `Telemetry.__new__` в фасаде, и
        любое новое поле (например `write_failures`) там оказывалось
        неинициализированным. Одна точка создания убирает этот класс ошибок.
        """
        reading = cls.__new__(cls)
        reading.control = control
        reading.tool = "reader"
        reading.agent = "reader"
        reading.agent_kind = "internal"
        reading.task = ""
        reading.token_id = ""
        reading.token_label = ""
        reading.phase = ""
        reading.query_id = ""
        reading.write_failures = 0
        reading.write_error = ""
        reading._warned_failures = set()
        reading.session_id = ""
        # Был ли журнал ДО создания схемы (W8). "Таблица создана сейчас" и
        # "таблица была и пуста" — разные ответы: в первом случае журнал
        # никогда не вёлся, и нули в сводке означают не «мало пользовались».
        try:
            from . import store as store_mod

            reading.journal_preexisting = store_mod.table_exists(
                control.conn, "usage_call")
        except Exception:  # noqa: BLE001
            reading.journal_preexisting = None
        reading._ensure_schema()
        return reading

    def _note_failure(self, where: str, exc: BaseException) -> None:
        """Запомнить потерянную запись и сказать об этом в stderr.

        Каждый ВИД ошибки печатается один раз: иначе долгоживущий сервер зальёт
        диагностику повторами одного и того же отказа.
        """
        self.write_failures += 1
        self.write_error = f"{where}: {type(exc).__name__}: {exc}"
        key = f"{where}:{type(exc).__name__}"
        if key in self._warned_failures:
            return
        self._warned_failures.add(key)
        try:
            sys.stderr.write(
                f"[ragraf-telemetry] запись в журнал не удалась: {self.write_error} "
                "(повторов этого вида больше не будет)\n"
            )
            sys.stderr.flush()
        except Exception:  # noqa: BLE001 — диагностика не должна ронять операцию
            pass

    def _write(self, where: str, sql: str, params: tuple) -> bool:
        """Записать строку журнала, пережив кратковременную блокировку базы.

        `busy_timeout=10000` уже стоит на соединении, но одного его мало:
        административная панель и MCP-сервер пишут в ОДИН журнал контрольной
        базы, и при конкуренции вызов всё равно получает
        `database is locked`. Три коротких повтора снимают дрожание, а если не
        помогли — потеря попадает в счётчик, а не исчезает бесследно.
        """
        for attempt in range(3):
            try:
                self.control.conn.execute(sql, params)
                self.control.conn.commit()
                return True
            except sqlite3.OperationalError as exc:
                # Откат обязателен: `sqlite3` открывает транзакцию ДО оператора,
                # поэтому неудачная запись оставляет соединение «в транзакции».
                # Если до неё в этой же транзакции успела пройти другая запись,
                # блокировка записи журнала остаётся за процессом НАВСЕГДА:
                # замерено 13.10.2026 — живой MCP-сервер держал control.sqlite,
                # и ни переиндексация, ни второй сервер, ни тесты записать не
                # могли (Restart Manager показал держателя — pid сервера).
                self._rollback()
                if attempt == 2:
                    self._note_failure(where, exc)
                    return False
                time.sleep(0.05 * (2 ** attempt))
            except Exception as exc:  # noqa: BLE001 — журнал не ломает операцию
                self._rollback()
                self._note_failure(where, exc)
                return False
        return False

    def _rollback(self) -> None:
        """Снять незавершённую транзакцию: иначе соединение держит блокировку."""
        try:
            self.control.conn.rollback()
        except Exception:  # noqa: BLE001 — откат не должен ломать операцию
            pass

    def _ensure_schema(self) -> None:
        # На хранилище только для чтения схему не создаём и не мигрируем:
        # прав нет, а попытка падала бы при создании фасада и делала чтение
        # статистики невозможным (измерено 15.10.2026 на чужом каталоге
        # `.ragraf` без права записи). Читателю нужны колонки, а не их создание.
        if getattr(self.control, "readonly", False):
            return
        self.control.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS usage_call (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id    TEXT,
                ts            REAL NOT NULL,
                op            TEXT NOT NULL,
                rev_id        TEXT,
                capability    TEXT,
                duration_ms   REAL,
                found         INTEGER,
                fact_count    INTEGER,
                facts_with_span INTEGER,
                result_chars  INTEGER,
                est_tokens    INTEGER,
                replaces      INTEGER,
                error         TEXT,
                tool          TEXT,
                arg_hash      TEXT,
                arg_digest    TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_usage_call_op ON usage_call(op);
            CREATE INDEX IF NOT EXISTS idx_usage_call_session ON usage_call(session_id);

            CREATE TABLE IF NOT EXISTS usage_session (
                session_id    TEXT PRIMARY KEY,
                started_at    REAL NOT NULL,
                tool          TEXT,
                agent         TEXT,
                agent_kind    TEXT,
                note          TEXT
            );
            """
        )
        self.control.conn.commit()
        # Догоняющая миграция: колонки агента добавляются к существующим
        # таблицам — прежние журналы не должны требовать удаления.
        # Это важно: в корпусах уже накоплена история (190 сессий в z,
        # 59 в revoap), и терять её ради новой колонки нельзя.
        for column, table in (("agent", "usage_session"),
                              ("agent_kind", "usage_session"),
                              ("task", "usage_session"),
                              ("agent", "usage_call"),
                              ("agent_kind", "usage_call"),
                              ("task", "usage_call"),
                              ("tool", "usage_call")):
            try:
                self.control.conn.execute(
                    f"ALTER TABLE {table} ADD COLUMN {column} TEXT"
                )
            except Exception:
                pass   # колонка уже есть: это норма при повторном запуске
        # Числовые метрики P2-4: `stale` (ответ отдан с пометкой устаревания) и
        # `missed` (не найдено). Отдельный список, потому что тип INTEGER, а не
        # TEXT, и смешивать их в одном цикле значило бы положить числа в текст.
        # Шаг 0.6: измеренная экономия символов рядом с прежним флагом.
        # Догоняющая миграция: старые журналы не требуют удаления, у прежних
        # записей значение NULL и в сводке считается как «не измерялось».
        # X6: наблюдаемый хеш описания. Колонка добавляется к существующим
        # журналам; у старых записей NULL — «не наблюдалось», и это названо.
        try:
            self.control.conn.execute(
                "ALTER TABLE usage_call ADD COLUMN observed_hash TEXT")
        except Exception:
            pass   # колонка уже есть: это норма при повторном запуске
        # served-context-journal: состав контекста, дошедшего до промпта.
        try:
            self.control.conn.execute(
                "ALTER TABLE usage_call ADD COLUMN served_context TEXT")
        except Exception:
            pass   # колонка уже есть: это норма при повторном запуске
        # input-source-in-intent-record: прочитанный источник вызова (id
        # документа, ревизия, хеш) — догоняющая колонка; старые строки NULL.
        try:
            self.control.conn.execute(
                "ALTER TABLE usage_call ADD COLUMN input_source TEXT")
        except Exception:
            pass   # колонка уже есть: это норма при повторном запуске
        for column in ("stale", "missed", "replaces_chars"):
            try:
                self.control.conn.execute(
                    f"ALTER TABLE usage_call ADD COLUMN {column} INTEGER"
                )
            except Exception:
                pass
        # memory-telemetry-fields (27.12.2026): поля памяти в журнале вызовов.
        for column, ddl in (("mem_expired_hidden", "INTEGER"),
                            ("mem_refused_code", "TEXT"),
                            ("refused_name_in_prompt", "INTEGER")):
            try:
                self.control.conn.execute(
                    f"ALTER TABLE usage_call ADD COLUMN {column} {ddl}")
            except Exception:
                pass   # колонка уже есть: это норма при повторном запуске
        # Индексы по агенту: без них фильтрация статистики по агенту
        # делала бы полный перебор журнала.
        for index_sql in (
            "CREATE INDEX IF NOT EXISTS idx_usage_call_agent "
            "ON usage_call(agent)",
            "CREATE INDEX IF NOT EXISTS idx_usage_call_task "
            "ON usage_call(task)",
            "CREATE INDEX IF NOT EXISTS idx_usage_session_agent "
            "ON usage_session(agent)",
        ):
            try:
                self.control.conn.execute(index_sql)
            except Exception:
                pass
        self.control.conn.commit()
        # Догоняющая миграция: колонки аргумента добавляются к уже существующей
        # таблице — прежние журналы не должны требовать удаления.
        for column in ("arg_hash", "arg_digest"):
            try:
                self.control.conn.execute(f"ALTER TABLE usage_call ADD COLUMN {column} TEXT")
            except Exception:
                pass   # колонка уже есть: это норма при повторном запуске
        # ab-v2-journal-complete: поля A/B v2 (phase, query_id, accepted, hits,
        # exit). Прежние журналы не требуют удаления: у старых строк NULL —
        # «не записывалось», и доля заполненных считается честно (journal_completeness).
        for column in ("phase", "query_id"):
            for table in ("usage_call", "usage_session"):
                try:
                    self.control.conn.execute(
                        f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
                except Exception:
                    pass
        for column in ("accepted", "hits", "exit"):
            try:
                self.control.conn.execute(
                    f"ALTER TABLE usage_call ADD COLUMN {column} INTEGER")
            except Exception:
                pass
        # replaces-flag-requires-span (24.12.2026): `replaces` — только
        # проверенная замена (операция заменяет чтение, факт найден и есть
        # span); `replaces_claimed` — намерение операции (из READ_REPLACING_OPS)
        # независимо от результата. У старых строк replaces_claimed NULL —
        # тогда «заявленным» считается прежний replaces (замер круга 2: 29
        # заявлено, 26 подтверждено, 3 пустых references/symbol).
        try:
            self.control.conn.execute(
                "ALTER TABLE usage_call ADD COLUMN replaces_claimed INTEGER")
        except Exception:
            pass
        try:
            self.control.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_usage_call_ab "
                "ON usage_call(phase, query_id)")
        except Exception:
            pass
        # TOKEN-ATTRIBUTION-PATCH
        # Догоняющая миграция колонок доступа: прежние журналы не требуют
        # удаления — тот же приём, которым добавлялись agent/task/arg_hash.
        # Пустое значение означает «без него» и в сводке видно отдельной
        # строкой, чтобы разница не выглядела потерей данных.
        for column, table in (("token_id", "usage_call"),
                              ("token_label", "usage_call"),
                              ("token_id", "usage_session"),
                              ("token_label", "usage_session")):
            try:
                self.control.conn.execute(
                    f"ALTER TABLE {table} ADD COLUMN {column} TEXT")
            except Exception:
                pass   # колонка уже есть: норма при повторном запуске
        try:
            self.control.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_usage_call_token_id "
                "ON usage_call(token_id)"
            )
        except Exception:
            pass
        self.control.conn.commit()
        # Индекс по аргументу создаётся ПОСЛЕ добавления колонки: попытка создать
        # его в executescript выше падала на существующей таблице без колонки и
        # прерывала всю догоняющую миграцию (найдено прогоном на живом корпусе).
        try:
            self.control.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_usage_call_arg ON usage_call(op, arg_hash)"
            )
        except Exception:
            pass
        self.control.conn.commit()

    def set_task(self, name: str) -> None:
        """Обновить метку задачи у ЖИВОГО процесса (MCP) после `task_set`.

        Сервер MCP читает `RAGRAF_TASK` один раз при старте, а названная через
        `task_set` метка живёт в состоянии гейта. Без этого метода вызовы того
        же процесса после `task_set` писались бы со старой меткой (или без неё).
        """
        wanted = (name or "").strip()
        if wanted == self.task:
            return
        self.task = wanted
        if not self.session_id or getattr(self.control, "readonly", False):
            return
        try:
            self._write("usage_session",
                        "UPDATE usage_session SET task = ? WHERE session_id = ?",
                        (wanted, self.session_id))
        except Exception:  # noqa: BLE001 — журнал вспомогательный
            pass

    def _start_session(self) -> str:
        """Открыть сессию использования.

        Сессия = один запуск инструмента (CLI-вызов или запуск сервера MCP).
        Без неё «сколько было обращений» смешивалось бы между разными задачами.

        На хранилище только для чтения сессия НЕ открывается: записать её
        нельзя, а выдуманный номер сессии попал бы в ответ как существующий.
        """
        sid = f"s{int(time.time() * 1000)}-{id(self) % 100000:05d}"
        if getattr(self.control, "readonly", False):
            return ""
        self._write(
            "usage_session",
            "INSERT INTO usage_session(session_id, started_at, tool, agent,"
            " agent_kind, task, note, token_id, token_label, phase, query_id)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (sid, time.time(), self.tool, self.agent, self.agent_kind,
             self.task, "", self.token_id, self.token_label,
             getattr(self, "phase", "") or None,
             getattr(self, "query_id", "") or None),
        )
        return sid

    def record(self, rec: CallRecord) -> None:
        """Записать вызов. Сбой записи не влияет на результат операции.

        Агент пишется в КАЖДЫЙ вызов, а не только в сессию. Причина:
        сессия — это запуск процесса, а за одним процессом MCP может стоять
        несколько агентов (если сервер поднят один на хост). Храня агента
        в обоих местах, можно отвечать и на вопрос «сколько сессий у агента»,
        и на «сколько вызовов от агента», а они могут расходиться.
        """
        from . import measure as _measure
        phase = (rec.phase or getattr(self, "phase", "") or "").strip() \
            or _measure.context_phase() or None
        query_id = (rec.query_id or getattr(self, "query_id", "") or "").strip() \
            or _measure.context_query() or None
        # replaces-flag-requires-span: заявленная замена (операция из списка
        # заменяющих) и подтверждённая (факт найден и есть ссылка span>0) —
        # разные вещи. В колонку `replaces` пишется только подтверждённая:
        # пустой ответ references/symbol не «заменил чтение».
        claimed = 1 if rec.replaces_reading else 0
        verified = 1 if (rec.replaces_reading and rec.found
                         and int(rec.facts_with_span or 0) > 0) else 0
        self._write(
            "usage_call",
            """INSERT INTO usage_call(session_id, ts, op, rev_id, capability, duration_ms,
                       found, fact_count, facts_with_span, result_chars, est_tokens,
                       replaces, replaces_claimed, replaces_chars, error, tool, agent,
                       agent_kind, task,
                       arg_hash, arg_digest, token_id, token_label,
                       stale, missed, observed_hash, served_context, input_source,
                       phase, query_id, accepted, hits, exit,
                       mem_expired_hidden, mem_refused_code, refused_name_in_prompt)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                self.session_id,
                time.time(),
                rec.op,
                rec.rev_id,
                rec.capability,
                rec.duration_ms,
                1 if rec.found else 0,
                rec.fact_count,
                rec.facts_with_span,
                rec.result_chars,
                rec.est_tokens,
                verified,
                claimed,
                int(getattr(rec, "replaces_chars", 0) or 0),
                rec.error,
                rec.tool,
                self.agent,
                self.agent_kind,
                self.task,
                rec.arg_hash,
                rec.arg_digest,
                # ACCESS-FALLBACK-PATCH: доступ, названный вызовом, имеет приоритет; если
                # его нет — берётся доступ ПРОЦЕССА. Это разные вещи:
                # CallRecord описывает вызов, а Telemetry знает контекст
                # процесса (агент, семейство, задачу, доступ). Без подстановки
                # метка терялась: обёртка фасада доступа не заполняет, и в
                # статистике всё выглядело как «без доступа» (измерено).
                rec.token_id or self.token_id,
                rec.token_label or self.token_label,
                1 if rec.stale else 0,
                1 if rec.missed else 0,
                rec.observed_hash or None,
                rec.served_context or None,
                rec.input_source or None,
                phase,
                query_id,
                None if rec.accepted is None else (1 if rec.accepted else 0),
                None if rec.hits is None else int(rec.hits),
                None if rec.exit_code is None else int(rec.exit_code),
                None if rec.mem_expired_hidden is None else int(rec.mem_expired_hidden),
                (rec.mem_refused_code or "").strip() or None,
                (None if rec.refused_name_in_prompt is None
                 else (1 if int(rec.refused_name_in_prompt) else 0)),
            ),
        )

    # ---------------- сводка ----------------

    def summary(self, since_session: bool = False, agent: str | None = None,
                agent_kind: str | None = None, task: str | None = None,
                scope: str = "", session_id: str | None = None,
                since_ts: float | None = None,
                until_ts: float | None = None) -> dict:
        """Сводка по журналу: общая, по сессии или по агенту.

        Три режима, которые нужны владельцу:
          * без параметров — ОБЩАЯ статистика по всем агентам;
          * `agent="AutoClaw"` — только этот агент;
          * `agent_kind="autoclaw"` — все агенты AutoClaw вместе.

        Фильтры добавляются в WHERE, а не фильтруют выборку в Python:
        иначе на большом журнале пришлось бы читать все строки ради
        нескольких. Индексы по agent создаются в _ensure_schema.
        """
        where = ""
        params: tuple = ()
        # `scope` — явный выбор контекста (B7). Измеренный дефект: поле
        # `calls_in_session` всегда было `null`, а спросить «сколько вызовов
        # сделала ЭТА сессия» было нечем — интегратор не мог проверить свои же
        # вызовы и делал вывод «RAGRAF не используется» по пустой сводке.
        # scope="session" — по сессии процесса (или по переданному session_id),
        # scope="agent" — по агенту процесса, scope="all" — по всему журналу.
        scope = (scope or "").strip().lower()
        if scope not in ("", "all", "session", "agent"):
            scope = ""
        if scope == "agent" and not agent and not agent_kind:
            agent = self.agent
        sid = (session_id or "").strip()
        if scope == "session" or (since_session and not scope):
            where = "WHERE session_id = ?"
            params = (sid or self.session_id,)
        if agent:
            # Специальный случай: агент `unknown` — это НЕ строка `unknown`
            # в базе, а записи с NULL (старые, до появления поля) и пустые.
            # Без этого условия фильтр `agent='unknown'` возвращал 0 вызовов,
            # хотя в разбивке их 138: владелец видел строку
            # `unknown — 138 вызовов`, выбирал её и получал пусто.
            if agent == "unknown":
                cond = ("(agent IS NULL OR agent = '' OR agent = 'unknown')")
                where = (where + " AND " if where else "WHERE ") + cond
            else:
                where = (where + " AND " if where else "WHERE ") + "agent = ?"
                params = params + (agent,)
        if agent_kind:
            if agent_kind == "unknown":
                cond = ("(agent_kind IS NULL OR agent_kind = '' "
                        "OR agent_kind = 'unknown')")
                where = (where + " AND " if where else "WHERE ") + cond
            else:
                where = ((where + " AND " if where else "WHERE ")
                         + "agent_kind = ?")
                params = params + (agent_kind,)
        if task:
            # Пустая метка задачи (NULL) собирается отдельно, как и у агента:
            # записи до появления поля не имеют значения вовсе.
            if task in ("unknown", "(без задачи)", "-"):
                where = ((where + " AND " if where else "WHERE ")
                         + "(task IS NULL OR task = '')")
            else:
                where = (where + " AND " if where else "WHERE ") + "task = ?"
                params = params + (task,)

        conn = self.control.conn
        # ab-v2-journal-complete: согласованный снимок по границе ts. Окно
        # [since_ts, until_ts] (epoch, включительно) отсекает всё, что записано
        # позже границы, — иначе сводка руки A/B, снятая в разное время,
        # расходится с журналом замера, обрезанным по той же границе.
        if since_ts is not None:
            where = (where + " AND " if where else "WHERE ") + "ts >= ?"
            params = params + (float(since_ts),)
        if until_ts is not None:
            where = (where + " AND " if where else "WHERE ") + "ts <= ?"
            params = params + (float(until_ts),)
        total = conn.execute(
            f"SELECT COUNT(*) AS c FROM usage_call {where}", params
        ).fetchone()["c"]

        by_op = [
            dict(r)
            for r in conn.execute(
                f"""SELECT op,
                           COUNT(*)                       AS calls,
                           SUM(found)                     AS found_calls,
                           SUM(fact_count)                AS facts,
                           SUM(facts_with_span)           AS with_span,
                           SUM(result_chars)              AS chars,
                           SUM(CASE WHEN COALESCE(replaces, 0) = 1 AND COALESCE(facts_with_span, 0) > 0 THEN result_chars ELSE 0 END) AS replacing_chars,
                           SUM(COALESCE(replaces_chars, 0)) AS replaces_candidates_chars,
                           ROUND(AVG(duration_ms), 2)     AS avg_ms,
                           SUM(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END) AS errors,
                           SUM(COALESCE(stale, 0))        AS stale_served,
                           SUM(COALESCE(missed, 0))       AS misses
                      FROM usage_call {where}
                     GROUP BY op ORDER BY calls DESC""",
                params,
            ).fetchall()
        ]

        sessions = conn.execute(
            "SELECT COUNT(*) AS c FROM usage_session"
        ).fetchone()["c"]
        # Сессии считаются С УЧЁТОМ ФИЛЬТРА. В первой версии число сессий
        # бралось без фильтра, и при `--agent AutoClaw` выводилось «сессий 61»
        # при нуле вызовов — читатель решил бы, что агент работал,
        # но ничего не вызвал. Это разные величины: общее число сессий
        # печатается отдельно ниже, как sessions_total_all.
        sessions_filtered = sessions
        try:
            sess_where = ""
            sess_params: tuple = ()
            # Сессии считаются по тому же контексту, что и вызовы: при
            # scope="session" фильтр по session_id берётся из уже собранного
            # WHERE, иначе число сессий разошлось бы с числом вызовов.
            if where.startswith("WHERE session_id"):
                sess_where = "WHERE session_id = ?"
                sess_params = params
            if agent:
                # Та же логика, что и для вызовов: `unknown` — это NULL.
                if agent == "unknown":
                    sess_where = ("WHERE (agent IS NULL OR agent = '' "
                                  "OR agent = 'unknown')")
                else:
                    sess_where = "WHERE agent = ?"
                    sess_params = (agent,)
            if agent_kind:
                if agent_kind == "unknown":
                    cond = ("(agent_kind IS NULL OR agent_kind = '' "
                            "OR agent_kind = 'unknown')")
                    sess_where = ((sess_where + " AND " if sess_where else "WHERE ")
                                  + cond)
                else:
                    sess_where = ((sess_where + " AND " if sess_where else "WHERE ")
                                  + "agent_kind = ?")
                    sess_params = sess_params + (agent_kind,)
            if task:
                if task in ("unknown", "(без задачи)", "-"):
                    sess_where = ((sess_where + " AND " if sess_where else "WHERE ")
                                  + "(task IS NULL OR task = '')")
                else:
                    sess_where = ((sess_where + " AND " if sess_where else "WHERE ")
                                  + "task = ?")
                    sess_params = sess_params + (task,)
            if sess_where:
                sessions_filtered = conn.execute(
                    f"SELECT COUNT(*) AS c FROM usage_session {sess_where}",
                    sess_params,
                ).fetchone()["c"]
        except Exception:
            sessions_filtered = sessions

        # Запросы по объектам: какие именно таблицы и символы запрашивались.
        # Без этого нельзя измерить эффект улучшений (например U1: сверяли ли
        # схему перед правкой конкретной таблицы).
        by_arg = [
            dict(r)
            for r in conn.execute(
                f"""SELECT op, arg_digest,
                           COUNT(*)   AS calls,
                           SUM(found) AS found_calls
                      FROM usage_call {where}
                     GROUP BY op, arg_digest
                     ORDER BY calls DESC LIMIT 25""",
                params,
            ).fetchall()
        ]

        facts = sum(r["facts"] or 0 for r in by_op)
        with_span = sum(r["with_span"] or 0 for r in by_op)
        chars = sum(r["chars"] or 0 for r in by_op)
        replacing = sum(r["replacing_chars"] or 0 for r in by_op)
        replaces_candidates = sum(int(r.get("replaces_candidates_chars") or 0)
                                  for r in by_op)
        errors = sum(r["errors"] or 0 for r in by_op)
        # Метрики приёмки «индекс используется всегда» (пункт 3.4 ТЗ):
        # `stale_served` — сколько ответов отдано с пометкой устаревания
        # (обязано быть нулём), `misses` — сколько раз индекс честно ответил
        # «не найдено», `hit_rate` — доля вызовов, принёсших хотя бы один факт.
        stale_served = sum(int(r.get("stale_served") or 0) for r in by_op)
        misses = sum(int(r.get("misses") or 0) for r in by_op)
        # replaces-flag-requires-span: два счётчика заменяющих вызовов.
        # `replaces_verified` (и replacing_output_chars) — только вызовы, где
        # факт найден и есть span (facts_with_span > 0); `replaces_claimed` —
        # заявленные операцией заменяющего списка (у старых строк колонки
        # replaces_claimed нет — берётся прежний replaces). Формулы названы.
        try:
            _rc = conn.execute(
                f"""SELECT
                      SUM(CASE WHEN COALESCE(replaces, 0) = 1
                                AND COALESCE(facts_with_span, 0) > 0
                               THEN 1 ELSE 0 END) AS verified_calls
                      FROM usage_call {where}""",
                params,
            ).fetchone()
            replaces_verified = int(_rc["verified_calls"] or 0) if _rc else 0
        except Exception:
            replaces_verified = 0
        try:
            _rq = conn.execute(
                f"""SELECT
                      SUM(CASE WHEN COALESCE(replaces_claimed, replaces, 0) = 1
                               THEN 1 ELSE 0 END) AS claimed_calls,
                      SUM(CASE WHEN COALESCE(replaces_claimed, replaces, 0) = 1
                               THEN COALESCE(result_chars, 0) ELSE 0 END) AS claimed_chars
                      FROM usage_call {where}""",
                params,
            ).fetchone()
            replaces_claimed = int(_rq["claimed_calls"] or 0) if _rq else 0
            replaces_claimed_chars = int(_rq["claimed_chars"] or 0) if _rq else 0
        except Exception:
            # Старая база без колонки replaces_claimed: заявленное = прежний replaces.
            try:
                _rq = conn.execute(
                    f"""SELECT
                          SUM(CASE WHEN COALESCE(replaces, 0) = 1
                                   THEN 1 ELSE 0 END) AS claimed_calls,
                          SUM(CASE WHEN COALESCE(replaces, 0) = 1
                                   THEN COALESCE(result_chars, 0) ELSE 0 END) AS claimed_chars
                          FROM usage_call {where}""",
                    params,
                ).fetchone()
                replaces_claimed = int(_rq["claimed_calls"] or 0) if _rq else 0
                replaces_claimed_chars = int(_rq["claimed_chars"] or 0) if _rq else 0
            except Exception:
                replaces_claimed = replaces_claimed_chars = 0
        # query-id-conformance-gate: полнота (любой непустой query_id) и
        # СООТВЕТСТВИЕ формату (Qnn или явно named:) — разные доли. Замер
        # круга 2: completeness 1.0 при 33/50 Qnn (0.66), 16 «-» и 1 свободный
        # текст. «Свободный текст» перечисляется в предупреждениях.
        query_id_warnings: list[str] = []
        try:
            from . import measure as _measure_q

            _qrows = [{"query_id": r["query_id"]}
                      for r in conn.execute(
                          f"SELECT query_id FROM usage_call {where}", params).fetchall()]
            _qstats = _measure_q.query_id_stats(_qrows)
            query_id_conformance = _qstats["conformance"]
            query_id_conforming = _qstats["conforming"]
            query_id_missing = _qstats["missing"]
            query_id_labels = _qstats["labels"]
            if _qstats["missing"]:
                query_id_warnings.append(
                    f"query_id не назван («-» или пусто): {_qstats['missing']} "
                    f"строк из {_qstats['total']}")
            if _qstats["labels"]:
                _label_txt = ", ".join(
                    f"«{k}» ({v})" for k, v in _qstats["labels"].items())
                query_id_warnings.append(
                    f"query_id свободным текстом (не Qnn и не named:): {_label_txt}")
        except Exception:
            query_id_conformance = None
            query_id_conforming = query_id_missing = 0
            query_id_labels = {}
        # `saved_calls`: вызов, который ЗАМЕНИЛ чтение файла или поиск по нему.
        # Считается по журналу: операция из списка `READ_REPLACING_OPS`, вернувшая
        # хотя бы один факт. Вызов без фактов ничего не заменил — он лишь показал,
        # что искать там нечего, и в это число не входит.
        try:
            saved_row = conn.execute(
                f"""SELECT SUM(CASE WHEN COALESCE(replaces, 0) = 1
                                     AND COALESCE(facts_with_span, 0) > 0
                                THEN 1 ELSE 0 END) AS saved
                      FROM usage_call {where}""",
                params,
            ).fetchone()
            saved_calls = int(saved_row["saved"] or 0) if saved_row else 0
        except Exception:
            saved_calls = 0
        # served-context-journal: сколько вызовов записало состав контекста,
        # дошедшего до промпта. Ноль на старой базе (нет колонки или записей
        # ещё не было) — это «не записывалось», а не ошибка.
        try:
            served_sql = (
                f"SELECT COUNT(*) AS c FROM usage_call {where} "
                + ("AND " if where else "WHERE ")
                + "served_context IS NOT NULL AND served_context <> ''")
            served_row = conn.execute(served_sql, params).fetchone()
            served_context_calls = int(served_row["c"] or 0) if served_row else 0
        except Exception:
            served_context_calls = 0
        # input-source-in-intent-record: сколько вызовов записали прочитанный
        # источник (usage_call.input_source). Ноль на старой базе — «не
        # записывалось», а не ошибка.
        try:
            source_sql = (
                f"SELECT COUNT(*) AS c FROM usage_call {where} "
                + ("AND " if where else "WHERE ")
                + "input_source IS NOT NULL AND input_source <> ''")
            source_row = conn.execute(source_sql, params).fetchone()
            input_source_calls = int(source_row["c"] or 0) if source_row else 0
        except Exception:
            input_source_calls = 0
        # ab-v2-journal-complete: journal_completeness — доля вызовов выборки,
        # у которых заполнены phase, query_id и exit. Старые строки (NULL) в
        # долю не входят: «не записывалось» не равно «записано пустым».
        try:
            jc_sql = (
                f"SELECT COUNT(*) AS c FROM usage_call {where} "
                + ("AND " if where else "WHERE ")
                + "COALESCE(TRIM(phase), '') <> '' "
                + "AND COALESCE(TRIM(query_id), '') <> '' AND exit IS NOT NULL")
            jc_row = conn.execute(jc_sql, params).fetchone()
            calls_with_ab = int(jc_row["c"] or 0) if jc_row else 0
        except Exception:
            calls_with_ab = 0
        # Доля попаданий считается ПО ВЫЗОВАМ, а не по операциям: «операция
        # приносила факты хоть раз» и «вызов принёс факт» — разные утверждения,
        # и подмена дала бы hit_rate 0,0135 вместо настоящей доли (измерено).
        diag_literal = ", ".join("'" + op + "'" for op in sorted(DIAGNOSTIC_OPS))
        try:
            agg = conn.execute(
                f"""SELECT
                      SUM(CASE WHEN op NOT IN ({diag_literal}) THEN 1 ELSE 0 END) AS retrieval_calls,
                      SUM(CASE WHEN op NOT IN ({diag_literal})
                                AND COALESCE(facts_with_span, 0) > 0 THEN 1 ELSE 0 END) AS calls_with_facts,
                      SUM(CASE WHEN op NOT IN ({diag_literal})
                                AND COALESCE(fact_count, 0) > 0 THEN 1 ELSE 0 END) AS calls_with_any_fact,
                      SUM(CASE WHEN op NOT IN ({diag_literal})
                                THEN COALESCE(fact_count, 0) ELSE 0 END) AS retrieval_facts,
                      SUM(CASE WHEN op NOT IN ({diag_literal})
                                THEN COALESCE(facts_with_span, 0) ELSE 0 END) AS retrieval_facts_with_span,
                      SUM(CASE WHEN op IN ({diag_literal})
                                THEN COALESCE(fact_count, 0) ELSE 0 END) AS diagnostic_items,
                      SUM(CASE WHEN op IN ({diag_literal}) THEN 1 ELSE 0 END) AS diagnostic_calls,
                      ROUND(AVG(duration_ms), 2) AS avg_ms
                      FROM usage_call {where}""",
                params,
            ).fetchone()
            calls_with_facts = int(agg["calls_with_facts"] or 0) if agg else 0
            calls_with_any_fact = int(agg["calls_with_any_fact"] or 0) if agg else 0
            retrieval_calls = int(agg["retrieval_calls"] or 0) if agg else 0
            retrieval_facts = int(agg["retrieval_facts"] or 0) if agg else 0
            retrieval_facts_with_span = int(agg["retrieval_facts_with_span"] or 0) if agg else 0
            diagnostic_items = int(agg["diagnostic_items"] or 0) if agg else 0
            diagnostic_calls = int(agg["diagnostic_calls"] or 0) if agg else 0
            avg_ms = float(agg["avg_ms"] or 0.0) if agg else 0.0
        except Exception:
            calls_with_facts = calls_with_any_fact = 0
            retrieval_calls = retrieval_facts = retrieval_facts_with_span = 0
            diagnostic_items = diagnostic_calls = 0
            avg_ms = 0.0
        # p95 — nearest-rank (реальное наблюдение), а не интерполяция:
        # отчёт A/B получил 1180.777 там, где nearest-rank даёт 7033.479.
        p95_ms = median_ms = max_ms = None
        try:
            _dur = [float(r[0] or 0.0) for r in conn.execute(
                f"SELECT duration_ms FROM usage_call {where}", params).fetchall()]
            if _dur:
                p95_ms = round(percentile_nearest_rank(_dur, 0.95), 3)
                median_ms = round(percentile_nearest_rank(_dur, 0.50), 3)
                max_ms = round(max(_dur), 3)
        except Exception:  # noqa: BLE001 — p95 вспомогателен
            p95_ms = median_ms = max_ms = None

        # --- разбивка по агентам ---
        # Это ответ на запрос владельца: видеть, КАКОЙ агент использовал
        # RAGRAF, и при этом иметь общую картину по всем.
        #
        # by_agent — сколько каждый агент сделал вызовов и сколько фактов
        # получил; by_kind — то же по семействам (autoclaw / external).
        # Раньше это было невозможно: поле tool различало только каналы
        # (mcp/cli/admin), и 113 вызовов из 138 числились как unknown.
        by_agent = [
            dict(r)
            for r in conn.execute(
                f"""SELECT COALESCE(NULLIF(agent, ''), 'unknown') AS agent,
                           COALESCE(NULLIF(agent_kind, ''), 'unknown') AS agent_kind,
                           COUNT(*)                    AS calls,
                           SUM(found)                  AS found_calls,
                           SUM(fact_count)             AS facts,
                           SUM(facts_with_span)        AS with_span,
                           SUM(result_chars)           AS chars,
                           SUM(CASE WHEN COALESCE(replaces, 0) = 1 AND COALESCE(facts_with_span, 0) > 0 THEN result_chars ELSE 0 END)
                                                       AS replacing_chars,
                           ROUND(AVG(duration_ms), 2)  AS avg_ms,
                           SUM(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END)
                                                       AS errors,
                           MAX(ts)                     AS last_ts
                      FROM usage_call {where}
                     GROUP BY agent, agent_kind
                     ORDER BY calls DESC""",
                params,
            ).fetchall()
        ]
        # Число сессий по агенту берётся из usage_session: вызовы и сессии —
        # разные величины, и они могут расходиться (один процесс MCP может
        # обслужить несколько задач).
        sessions_by_agent: dict[str, int] = {}
        try:
            sess_where = ""
            sess_params = ()
            if agent:
                sess_where = "WHERE agent = ?"
                sess_params = (agent,)
            if agent_kind:
                sess_where = (sess_where + " AND " if sess_where else "WHERE ") \
                    + "agent_kind = ?"
                sess_params = sess_params + (agent_kind,)
            for r in conn.execute(
                f"""SELECT COALESCE(NULLIF(agent, ''), 'unknown') AS agent,
                           COUNT(*) AS n
                      FROM usage_session {sess_where}
                     GROUP BY agent""",
                sess_params,
            ).fetchall():
                sessions_by_agent[str(r["agent"])] = int(r["n"])
        except Exception:
            sessions_by_agent = {}
        for row in by_agent:
            row["sessions"] = sessions_by_agent.get(str(row["agent"]), 0)

        # Сводка по семействам: нужна для вопроса «все агенты AutoClaw вместе».
        by_kind: dict[str, dict] = {}
        for row in by_agent:
            kind = str(row["agent_kind"])
            bucket = by_kind.setdefault(
                kind, {"agent_kind": kind, "agents": 0, "sessions": 0,
                       "calls": 0, "facts": 0, "with_span": 0,
                       "chars": 0, "replacing_chars": 0, "errors": 0}
            )
            bucket["agents"] += 1
            bucket["sessions"] += int(row["sessions"] or 0)
            bucket["calls"] += int(row["calls"] or 0)
            bucket["facts"] += int(row["facts"] or 0)
            bucket["with_span"] += int(row["with_span"] or 0)
            bucket["chars"] += int(row["chars"] or 0)
            bucket["replacing_chars"] += int(row["replacing_chars"] or 0)
            bucket["errors"] += int(row["errors"] or 0)
        # Оценка экономии считается для каждого семейства: без неё сводка
        # по семейству не отвечает на главный вопрос «какая от них польза».
        for bucket in by_kind.values():
            bucket["est_tokens_total"] = int(bucket["chars"] / CHARS_PER_UNIT)
            bucket["est_tokens_replacing_reading"] = int(
                bucket["replacing_chars"] / CHARS_PER_UNIT
            )
            bucket["est_lines_not_read"] = int(
                bucket["replacing_chars"] / CHARS_PER_LINE
            )
        by_kind_list = sorted(by_kind.values(), key=lambda b: -b["calls"])

        # --- разбивка по задачам ---
        # Нужна команде /RAGRAF: показать вклад RAGRAF в ОДНУ задачу,
        # хотя каждый вызов инструмента запускает отдельный процесс.
        by_task = [
            dict(r)
            for r in conn.execute(
                f"""SELECT COALESCE(NULLIF(task, ''), '(без задачи)') AS task,
                           COUNT(*)                    AS calls,
                           COUNT(DISTINCT session_id)  AS processes,
                           SUM(found)                  AS found_calls,
                           SUM(fact_count)             AS facts,
                           SUM(facts_with_span)        AS with_span,
                           SUM(result_chars)           AS chars,
                           SUM(CASE WHEN COALESCE(replaces, 0) = 1 AND COALESCE(facts_with_span, 0) > 0 THEN result_chars ELSE 0 END)
                                                       AS replacing_chars,
                           ROUND(AVG(duration_ms), 2)  AS avg_ms,
                           SUM(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END)
                                                       AS errors,
                           MIN(ts)                     AS first_ts,
                           MAX(ts)                     AS last_ts
                      FROM usage_call {where}
                     GROUP BY task
                     ORDER BY calls DESC LIMIT 20""",
                params,
            ).fetchall()
        ]
        for row in by_task:
            row["est_tokens"] = int((row["chars"] or 0) / CHARS_PER_UNIT)
            row["est_lines_not_read"] = int(
                (row["replacing_chars"] or 0) / CHARS_PER_LINE
            )

        # TOKEN-ATTRIBUTION-PATCH
        # Разрез по выданному доступу: сколько обращений сделал каждый,
        # сколько успешных, сколько с ошибками, сколько фактов принёс.
        # Записи без него (CLI, прежние журналы) собраны строкой
        # «(без доступа)»: иначе «не пользовались» и «поле пустое» были бы
        # неотличимы. Условие фильтра берётся то же, что у сводки, иначе
        # разрез разошёлся бы с итогами.
        try:
            access_rows = self.control.conn.execute(
                "SELECT COALESCE(NULLIF(token_label, ''), '(без доступа)') AS label,"
                "       COUNT(*) AS calls,"
                "       SUM(CASE WHEN error IS NULL OR error = '' THEN 1 ELSE 0 END) AS ok_calls,"
                "       SUM(CASE WHEN error IS NOT NULL AND error <> '' THEN 1 ELSE 0 END) AS failed_calls,"
                "       SUM(fact_count) AS facts,"
                "       MAX(ts) AS last_ts"
                "  FROM usage_call " + where +
                " GROUP BY label ORDER BY calls DESC",
                params,
            ).fetchall()
        except Exception:
            access_rows = []
        by_access = [
            {"label": row["label"], "calls": row["calls"],
             "ok": row["ok_calls"], "failed": row["failed_calls"],
             "facts": row["facts"], "last_ts": row["last_ts"]}
            for row in access_rows
        ]

        # --- польза за 30 дней ---
        # Отдельный срез по времени: общая сводка считает весь журнал, а
        # решение «работает ли индекс сейчас» принимают по свежему периоду.
        try:
            since30 = time.time() - 30 * 86400.0
            cond30 = (where + " AND ts >= ?") if where else "WHERE ts >= ?"
            row30 = conn.execute(
                f"""SELECT COUNT(*) AS calls,
                              SUM(COALESCE(fact_count, 0)) AS facts,
                              SUM(COALESCE(result_chars, 0)) AS chars,
                              SUM(CASE WHEN COALESCE(replaces, 0) = 1 AND COALESCE(facts_with_span, 0) > 0 THEN COALESCE(result_chars, 0) ELSE 0 END) AS replacing,
                              SUM(CASE WHEN error IS NOT NULL AND error <> '' THEN 1 ELSE 0 END) AS errors
                         FROM usage_call {cond30}""",
                params + (since30,),
            ).fetchone()
            chars30 = int(row30["chars"] or 0)
            replacing30 = int(row30["replacing"] or 0)
            last30 = {
                "days": 30,
                "calls": int(row30["calls"] or 0),
                "facts": int(row30["facts"] or 0),
                "chars": chars30,
                "tokens": int(chars30 / CHARS_PER_UNIT),
                "lines": int(replacing30 / CHARS_PER_LINE),
                "errors": int(row30["errors"] or 0),
                "estimate": "токены и строки — оценка, не измерение",
            }
        except Exception as exc:  # noqa: BLE001 — срез не должен прятать общую сводку
            last30 = {"error": f"{type(exc).__name__}: {exc}"}

        return {
            "by_access": by_access,
            # sessions_total — сессии, попавшие под фильтр; sessions_total_all
            # — все сессии журнала. Разделение нужно потому, что при фильтре
            # по агенту числа различаются, и путать их нельзя.
            "sessions_total": sessions_filtered,
            "sessions_total_all": sessions,
            "calls_total": total,
            # `calls_in_session` — число вызовов выбранного контекста. Раньше
            # поле было `null` во всех режимах, кроме `since_session`, и вопрос
            # «видит ли сводка мои вызовы» оставался без ответа (B7).
            "calls_in_session": total if (since_session or scope == "session") else None,
            "session_id": sid or (
                self.session_id if (since_session or scope == "session") else ""
            ),
            # Потери журнала: ошибка записи не прерывает операцию, но и не
            # скрывается. Ненулевое значение означает, что настоящих обращений
            # было больше, чем показано ниже.
            "write_failures": getattr(self, "write_failures", 0),
            "write_error": getattr(self, "write_error", ""),
            "warning": (
                f"журнал не записал {getattr(self, 'write_failures', 0)} вызовов "
                f"({getattr(self, 'write_error', '')}): фактических обращений больше, "
                "чем в этой сводке"
            ) if getattr(self, "write_failures", 0) else None,
            # Фильтр отдаётся наружу: потребитель сводки должен видеть,
            # по какому агенту она построена, а не догадываться.
            "filter": {
                "agent": agent,
                "agent_kind": agent_kind,
                "task": task,
                "since_session": since_session,
                "scope": scope or ("session" if since_session else "all"),
                "session_id": sid or (
                    self.session_id if (since_session or scope == "session") else ""
                ),
                # ab-v2-journal-complete: граница снимка по ts (None — всё).
                "since_ts": since_ts,
                "until_ts": until_ts,
            },
            "agents_total": len(by_agent),
            "by_agent": by_agent,
            "by_agent_kind": by_kind_list,
            "tasks_total": len(by_task),
            "by_task": by_task,
            "errors": errors,
            "facts_total": facts,
            "facts_with_span": with_span,
            "verifiable_ratio": round(with_span / facts, 4) if facts else 0.0,
            # --- fact-count-vs-span-ratio (24.12.2026): раздельные поля ---
            # retrieval_facts — факты retrieval-операций (то, что нашёл и
            # вернул код); diagnostic_items — пункты ОТЧЁТОВ о самом RAGRAF
            # (index_status/task_stats/usage/…): 29 пунктов index_status не
            # «найденные факты» и не должны надувать hit_rate (замер A/B:
            # 183 «факта»/43 span, hit_rate 74,2 % по fact_count>0).
            "retrieval_calls": retrieval_calls,
            "diagnostic_calls": diagnostic_calls,
            "retrieval_facts": retrieval_facts,
            "retrieval_facts_with_span": retrieval_facts_with_span,
            "diagnostic_items": diagnostic_items,
            "span_ratio": (round(retrieval_facts_with_span / retrieval_facts, 4)
                           if retrieval_facts else 0.0),
            "span_ratio_means": (
                "retrieval_facts_with_span / retrieval_facts — доля найденных "
                "фактов со ссылкой path:line; diagnostic_items не входят"),
            # --- метрики эффекта (P2-4 ТЗ) ---
            # Без них нельзя доказать, что индекс окупается: «вызовов много» и
            # «вызовы приносили факты» — разные утверждения.
            # hit_rate — по RETRIEVAL-вызовам и только по фактам СО ССЫЛКОЙ:
            # диагностика (index_status, task_stats, usage, freshness…) в
            # знаменатель и числитель не входит.
            "hit_rate": (round(calls_with_facts / retrieval_calls, 4)
                         if retrieval_calls else 0.0),
            "calls_with_facts": calls_with_facts,
            "calls_with_any_fact": calls_with_any_fact,
            # W8: название и смысл расходились. Замер 30.11.2026: сводка
            # показывала 0,83 там, где из пяти содержательных вопросов принят
            # ОДИН факт (20 %). Причина не в арифметике, а в предмете: доли
            # считаются по «ответ не пуст», а не по «факт принят». Два разных
            # числа теперь названы каждое своим именем и со своим источником.
            "hit_rate_means": (
                "доля retrieval-вызовов (диагностика — index_status, task_stats, "
                "usage, freshness и т.п. — НЕ входит), вернувших хотя бы один "
                "факт со ссылкой path:line (usage_call.facts_with_span > 0); "
                "это не доля принятых фактов"),
            "facts_per_call": round(facts / total, 3) if total else 0.0,
            "journal_preexisting": getattr(self, "journal_preexisting", None),
            "journal_note": (
                "журнал вызовов не создан: ни один вызов не записывался, "
                "и нули в этой сводке не значат «индексом не пользовались»"
                if getattr(self, "journal_preexisting", True) is False
                else "числа взяты из журнала вызовов (usage_call)"),
            "avg_ms": avg_ms,
            # Перцентили длительности: nearest-rank (реальное наблюдение),
            # а не интерполяция: отчёт A/B показывал p95=1180.777 против
            # nearest-rank 7033.479 (среднее соседних значений).
            "p95_ms": p95_ms,
            "median_ms": median_ms,
            "max_ms": max_ms,
            "p95_ms_method": (
                "nearest-rank: sorted_duration_ms[ceil(0.95*n)-1] — реальное "
                "наблюдение; интерполяция не применяется"),
            "misses": misses,
            "stale_served": stale_served,
            "saved_calls": saved_calls,
            # served-context-journal: число вызовов с записанным составом
            # контекста, дошедшего до промпта (usage_call.served_context).
            "served_context_calls": served_context_calls,
            # input-source-in-intent-record: число вызовов с записанным
            # прочитанным источником (usage_call.input_source).
            "input_source_calls": input_source_calls,
            # ab-v2-journal-complete: полнота журнала A/B v2. None на пустой
            # выборке — «измерить нечем», а не 1.0.
            "journal_completeness": (
                round(calls_with_ab / total, 4) if total else None),
            "calls_with_ab_fields": calls_with_ab,
            # query-id-conformance-gate: соответствие метки вопроса формату —
            # отдельная доля от полноты (любой непустой query_id). «-» — не
            # назван; свободный текст — предупреждение с перечнем меток.
            "query_id_conformance": query_id_conformance,
            "query_id_conforming": query_id_conforming,
            "query_id_missing": query_id_missing,
            "query_id_labels": query_id_labels,
            "query_id_warnings": query_id_warnings,
            "query_id_conformance_means": (
                "доля строк выборки с query_id формата Qnn (Q01…Q999) или "
                "явно помеченных `named:`; «-» и пусто — не назван, "
                "свободный текст — предупреждение (см. query_id_warnings); "
                "journal_completeness считает любой непустой query_id"),
            "saves_reading": bool(READ_REPLACING_OPS),
            "saved_calls_note": (
                "saved_calls — вызовы, заменившие чтение файлов или поиск по ним: "
                "операция из списка READ_REPLACING_OPS, вернувшая хотя бы один факт. "
                "Это измерение по журналу; оценка экономии в строках — "
                "est_lines_not_read"
            ),
            "stale_note": (
                "stale_served обязан быть нулём: ответ с пометкой устаревания "
                "означает, что факт мог относиться к прошлому состоянию кода"
            ),
            "result_chars_total": chars,
            # replaces-chars-vs-replacing (24.12.2026): два РАЗНЫХ числа с
            # разными именами и формулами. Раньше `replaces_chars` (сумма
            # кандидатов) рядом с replacing-оценкой читалась как измеренная
            # экономия: 1 324 497 против 23 271 (различие в 57 раз).
            "replacing_output_chars": replacing,
            "replacing_output_chars_formula": (
                "SUM(result_chars) WHERE replaces = 1 AND facts_with_span > 0 — "
                "вызовы, заменившие чтение файлов и вернувшие проверяемый факт "
                "(проверенная замена); это объём вывода, а не измеренные байты "
                "прочитанных файлов"),
            # replaces-flag-requires-span: заявленная и подтверждённая замена —
            # два счётчика и два объёма. Замер круга 2: заявлено 29 (73 959
            # символов), подтверждено 26 (73 953); три пустых references/symbol
            # (found=false, span=0) в проверенный счётчик не входят.
            "replaces_claimed": replaces_claimed,
            "replaces_verified": replaces_verified,
            "replacing_output_chars_claimed": replaces_claimed_chars,
            "replaces_verified_formula": (
                "replaces_verified — COUNT(*) WHERE replaces = 1 AND "
                "facts_with_span > 0; replaces_claimed — COUNT(*) WHERE "
                "COALESCE(replaces_claimed, replaces) = 1 (заявленная операцией "
                "замена чтения, включая пустой ответ)"),
            "replaces_candidates_chars": replaces_candidates,
            "replaces_candidates_chars_formula": (
                "SUM(replaces_chars) — суммарный объём КАНДИДАТОВ, которые "
                "могли бы заменить чтение (поле вызова); НЕ факт экономии"),
            # Устаревшее имя — тот же replacing_output_chars (совместимость).
            "result_chars_replacing_reading": replacing,
            "field_aliases": {
                "result_chars_replacing_reading": "replacing_output_chars",
                "replacing_chars": "replacing_output_chars",
            },
            "est_tokens_total": int(chars / CHARS_PER_UNIT),
            "est_tokens_replacing_reading": int(replacing / CHARS_PER_UNIT),
            "est_lines_not_read": int(replacing / CHARS_PER_LINE),
            "est_lines_not_read_means": (
                "ОЦЕНКА (не измерение): replacing_output_chars / 45 — средняя "
                "строка кода 45 символов; фактическое чтение файлов журнал не "
                "считает, поэтому «строк не прочитано» — производная, а не факт"),
            "est_lines_not_read_label": "оценка",
            "baselines": {
                "chars_per_token": CHARS_PER_UNIT,
                "chars_per_line": CHARS_PER_LINE,
                "source": "tools/bench_corpus.py: средняя строка кода 45 символов, средний файл 14 000 символов",
            },
            "assumptions": [
                "est_tokens_total = result_chars_total / 4 (CHARS_PER_UNIT)",
                "est_lines_not_read = replacing_output_chars / 45 (CHARS_PER_LINE) — ОЦЕНКА",
                "replacing_output_chars = SUM(result_chars) WHERE replaces = 1 AND facts_with_span > 0 (проверенная замена, измерение по журналу)",
                "replaces_claimed / replacing_output_chars_claimed — заявленная замена (включая пустой ответ), НЕ факт экономии",
                "replaces_candidates_chars = SUM(replaces_chars) (кандидаты, не экономия)",
            ],
            "by_op": by_op,
            "memory": memory_summary(conn, where, params),
            "last30": last30,
            "by_arg": by_arg,
            "estimate_note": (
                "Токены и строки — ОЦЕНКА: символы делятся на 4 (токен) и на 45 "
                "(строка). Замерено: средняя строка кода 45 символов, средний файл "
                "14 000 символов (tools/bench_corpus.py). replacing_output_chars "
                "и replaces_candidates_chars — разные числа, см. формулы в полях."
            ),
        }

    def reset(self) -> int:
        """Очистить журнал (для чистого замера «до/после»). Возвращает число записей."""
        conn = self.control.conn
        n = conn.execute("SELECT COUNT(*) AS c FROM usage_call").fetchone()["c"]
        conn.execute("DELETE FROM usage_call")
        conn.execute("DELETE FROM usage_session")
        conn.commit()
        return int(n)
