"""Отчёт о пользе и локальный «field report» — без сети и без путей.

Зачем отдельный модуль
    Телеметрия уже считает вызовы, факты, символы и оценку токенов
    (`src/ragraf/telemetry.py`). Но отчёт, который можно показать человеку или
    приложить к обратной связи, должен собираться отдельно: у него другой
    период, другой формат и жёсткий фильтр приватности.

Что попадает в отчёт
    Только агрегаты: число вызовов и ошибок, факты, доля фактов со ссылкой
    `path:line`, объём ответов, оценка токенов и строк. Ни путей, ни имён
    проектов, ни запросов, ни фрагментов кода — их в журнале и нет
    (телеметрия хранит только хеш аргумента), но фильтр всё равно проверяется
    тестом: отчёт не должен стать каналом утечки.

Чего модуль НЕ делает
    * не отправляет ничего по сети;
    * не создаёт fork, ветку или PR: это действие владельца;
    * не включает в отчёт содержимое файлов.
"""

from __future__ import annotations

import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import util

REPORT_DIR_NAME = "field_reports"
SCHEMA = "ragraf.field_report.v1"


def collect(cfg, *, days: int = 30) -> dict[str, Any]:
    """Собрать агрегаты за период. Только числа, без путей и запросов."""
    days = max(1, min(int(days), 3650))
    since = time.time() - days * 86400.0
    from .revisions import ControlStore
    from .telemetry import CHARS_PER_LINE, CHARS_PER_UNIT, Telemetry

    control = ControlStore(cfg)
    try:
        reader = Telemetry.for_reading(control)
        conn = control.conn
        from .telemetry import DIAGNOSTIC_OPS

        diag_literal = ", ".join("'" + op + "'" for op in sorted(DIAGNOSTIC_OPS))
        # Старая база только для чтения может не иметь replaces_claimed:
        # тогда заявленная замена — прежний replaces (как в telemetry.summary).
        _cols = {r[1] for r in conn.execute("PRAGMA table_info(usage_call)")}
        claimed_expr = ("COALESCE(replaces_claimed, replaces, 0)"
                        if "replaces_claimed" in _cols else "COALESCE(replaces, 0)")
        row = conn.execute(
            f"""SELECT COUNT(*) AS calls,
                      SUM(CASE WHEN error IS NOT NULL AND error <> '' THEN 1 ELSE 0 END) AS errors,
                      SUM(COALESCE(fact_count, 0)) AS facts,
                      SUM(COALESCE(facts_with_span, 0)) AS with_span,
                      SUM(CASE WHEN op NOT IN ({diag_literal}) THEN COALESCE(fact_count, 0) ELSE 0 END) AS retrieval_facts,
                      SUM(CASE WHEN op NOT IN ({diag_literal}) THEN COALESCE(facts_with_span, 0) ELSE 0 END) AS retrieval_facts_with_span,
                      SUM(CASE WHEN op IN ({diag_literal}) THEN COALESCE(fact_count, 0) ELSE 0 END) AS diagnostic_items,
                      SUM(CASE WHEN op NOT IN ({diag_literal}) THEN 1 ELSE 0 END) AS retrieval_calls,
                      SUM(COALESCE(result_chars, 0)) AS chars,
                      SUM(CASE WHEN COALESCE(replaces, 0) = 1 AND COALESCE(facts_with_span, 0) > 0
                               THEN COALESCE(result_chars, 0) ELSE 0 END) AS replacing,
                      SUM(CASE WHEN {claimed_expr} = 1
                               THEN 1 ELSE 0 END) AS replaces_claimed,
                      SUM(CASE WHEN COALESCE(replaces, 0) = 1 AND COALESCE(facts_with_span, 0) > 0
                               THEN 1 ELSE 0 END) AS replaces_verified,
                      SUM(CASE WHEN {claimed_expr} = 1
                               THEN COALESCE(result_chars, 0) ELSE 0 END) AS replacing_claimed,
                      SUM(COALESCE(replaces_chars, 0)) AS replaces_candidates,
                      SUM(CASE WHEN op NOT IN ({diag_literal})
                                AND COALESCE(facts_with_span, 0) > 0 THEN 1 ELSE 0 END) AS calls_with_facts,
                      SUM(CASE WHEN COALESCE(replaces, 0) = 1 AND COALESCE(facts_with_span, 0) > 0 THEN 1 ELSE 0 END) AS saved_calls,
                      ROUND(AVG(duration_ms), 2) AS avg_ms
                 FROM usage_call WHERE ts >= ?""",
            (since,),
        ).fetchone()
        by_op = [
            dict(r)
            for r in conn.execute(
                """SELECT op, COUNT(*) AS calls,
                          SUM(COALESCE(fact_count, 0)) AS facts,
                          ROUND(AVG(duration_ms), 2) AS avg_ms
                     FROM usage_call WHERE ts >= ?
                    GROUP BY op ORDER BY calls DESC LIMIT 15""",
                (since,),
            ).fetchall()
        ]
        sessions = conn.execute(
            "SELECT COUNT(*) AS c FROM usage_session WHERE started_at >= ?", (since,)
        ).fetchone()["c"]
    finally:
        try:
            control.conn.close()
        except Exception:  # noqa: BLE001
            pass

    calls = int(row["calls"] or 0)
    errors = int(row["errors"] or 0)
    facts = int(row["facts"] or 0)
    with_span = int(row["with_span"] or 0)
    chars = int(row["chars"] or 0)
    replacing = int(row["replacing"] or 0)
    replaces_candidates = int(row["replaces_candidates"] or 0)
    return {
        "schema": SCHEMA,
        "generated_at": util.now_iso(),
        "period_days": days,
        "app_version": _version(),
        "os": f"{platform.system()} {platform.release()}",
        "arch": platform.machine(),
        "sessions": int(sessions or 0),
        "calls": calls,
        "errors": errors,
        "facts": facts,
        "facts_with_span": with_span,
        "verifiable_ratio": round(with_span / facts, 4) if facts else 0.0,
        # fact-count-vs-span-ratio: раздельные retrieval-факты и диагностика.
        "retrieval_calls": int(row["retrieval_calls"] or 0),
        "retrieval_facts": int(row["retrieval_facts"] or 0),
        "retrieval_facts_with_span": int(row["retrieval_facts_with_span"] or 0),
        "diagnostic_items": int(row["diagnostic_items"] or 0),
        "span_ratio": (
            round(int(row["retrieval_facts_with_span"] or 0)
                  / int(row["retrieval_facts"] or 0), 4)
            if int(row["retrieval_facts"] or 0) else 0.0),
        "span_ratio_means": (
            "retrieval_facts_with_span / retrieval_facts — доля найденных "
            "фактов со ссылкой path:line; diagnostic_items не входят"),
        "chars": chars,
        "est_tokens": int(chars / CHARS_PER_UNIT),
        # Два РАЗНЫХ числа: факт вывода заменяющих вызовов и кандидаты.
        # Раньше одно поле `replacing_chars` читалось как измеренная экономия
        # (1 324 497 кандидатов против 23 271 вывода — различие в 57 раз).
        "replacing_output_chars": replacing,
        "replacing_output_chars_formula": (
            "SUM(result_chars) WHERE replaces = 1 AND facts_with_span > 0 — "
            "проверенная замена (факт найден и есть ссылка)"),
        "replaces_claimed": int(row["replaces_claimed"] or 0),
        "replaces_verified": int(row["replaces_verified"] or 0),
        "replacing_output_chars_claimed": int(row["replacing_claimed"] or 0),
        "replaces_candidates_chars": replaces_candidates,
        "replaces_candidates_chars_formula": (
            "SUM(replaces_chars) — кандидаты; НЕ факт экономии"),
        "replacing_chars": replacing,  # устаревшее имя = replacing_output_chars
        "est_lines_not_read": int(replacing / CHARS_PER_LINE),
        "est_lines_not_read_means": (
            "ОЦЕНКА (не измерение): replacing_output_chars / 45 — средняя "
            "строка кода 45 символов"),
        "est_lines_not_read_label": "оценка",
        "baselines": {"chars_per_token": CHARS_PER_UNIT,
                      "chars_per_line": CHARS_PER_LINE},
        "assumptions": [
            "est_lines_not_read = replacing_output_chars / 45 — ОЦЕНКА",
            "replacing_output_chars = SUM(result_chars) WHERE replaces = 1 AND facts_with_span > 0 (проверенная замена)",
            "replaces_candidates_chars = SUM(replaces_chars) — кандидаты",
        ],
        "hit_rate": (
            round(int(row["calls_with_facts"] or 0) / int(row["retrieval_calls"] or 0), 4)
            if int(row["retrieval_calls"] or 0) else 0.0),
        "hit_rate_means": (
            "доля retrieval-вызовов (без index_status/task_stats/usage и других "
            "диагностических), вернувших факт со ссылкой path:line"),
        "saved_calls": int(row["saved_calls"] or 0),
        "avg_ms": float(row["avg_ms"] or 0.0),
        "by_op": by_op,
        # Явно перечислено, чего в отчёте нет: читатель должен видеть границу,
        # а не догадываться, что «наверное, путей нет».
        "excluded": ["пути", "имена проектов", "запросы", "фрагменты кода",
                     "значения секретов", "содержимое документов"],
    }


def render(payload: dict[str, Any]) -> str:
    """Markdown-черновик отчёта. Редактируется человеком перед отправкой."""
    lines = [
        "# RAGRAF Field Report",
        "",
        f"- версия RAGRAF: {payload.get('app_version') or '—'}",
        f"- ОС: {payload.get('os') or '—'} ({payload.get('arch') or '—'})",
        f"- период: последние {payload.get('period_days')} дн.",
        f"- сессий: {payload.get('sessions')}",
        f"- обращений к индексу: {payload.get('calls')}",
        f"- ошибок: {payload.get('errors')}",
        f"- фактов: {payload.get('facts')}, со ссылкой path:line — "
        f"{payload.get('facts_with_span')} ({float(payload.get('verifiable_ratio') or 0) * 100:.0f}%)",
        f"- retrieval_facts: {payload.get('retrieval_facts', payload.get('facts'))}, "
        f"со ссылкой {payload.get('retrieval_facts_with_span', payload.get('facts_with_span'))} "
        f"(span_ratio {float(payload.get('span_ratio') or 0) * 100:.0f}%)",
        f"- diagnostic_items (отчёты о самом RAGRAF, НЕ найденные факты): "
        f"{payload.get('diagnostic_items', 0)}",
        f"- объём ответов: {payload.get('chars')} символов "
        f"(~{payload.get('est_tokens')} токенов, оценка)",
        f"- replacing_output_chars (факт вывода заменяющих вызовов, "
        f"SUM(result_chars) WHERE replaces=1): "
        f"{int(payload.get('replacing_output_chars') or payload.get('replacing_chars') or 0)} символов",
        f"- оценка строк не прочитано: ~{int(payload.get('est_lines_not_read') or 0)} строк "
        "(ОЦЕНКА: replacing_output_chars / 45; это не измерение)",
        f"- replaces_candidates_chars (кандидаты, SUM(replaces_chars)): "
        f"{int(payload.get('replaces_candidates_chars') or 0)} символов — НЕ факт экономии",
        f"- вызовов, заменивших чтение: {payload.get('saved_calls')}",
        f"- доля вызовов с фактами: {float(payload.get('hit_rate') or 0) * 100:.0f}%",
        "",
        "## Что работало",
        "",
        "<!-- заполните вручную: что нашли, что сэкономили -->",
        "",
        "## Что не работало",
        "",
        "<!-- заполните вручную: где индекс ошибся или не нашёл -->",
        "",
        "## Таблица операций",
        "",
        "| операция | вызовов | фактов | среднее, мс |",
        "|---|---:|---:|---:|",
    ]
    for row in payload.get("by_op") or []:
        lines.append(
            f"| {row.get('op')} | {row.get('calls')} | {row.get('facts') or 0} | "
            f"{row.get('avg_ms') or 0} |"
        )
    lines += [
        "",
        "## Границы отчёта",
        "",
        "В отчёт не входят: " + ", ".join(payload.get("excluded") or []) + ".",
        "",
        "Отчёт подготовлен локально. Ничего не отправлено: fork, ветку и PR",
        "создаёт владелец, если решит поделиться.",
        "",
    ]
    return "\n".join(lines)


def write(payload: dict[str, Any], *, directory: Path | None = None) -> Path:
    """Записать отчёт в `catalog/field_reports/` и вернуть путь."""
    from .sources import CATALOG_DIR

    target_dir = Path(directory) if directory else (CATALOG_DIR / REPORT_DIR_NAME)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = target_dir / f"feedback-{stamp}.md"
    util.write_text(path, render(payload))
    return path


def build(cfg, *, days: int = 30, directory: Path | None = None) -> dict[str, Any]:
    """Собрать, отрисовать и записать отчёт. Возвращает путь и содержимое."""
    payload = collect(cfg, days=days)
    path = write(payload, directory=directory)
    return {"path": util.to_posix(path), "payload": payload, "report": render(payload)}


def _version() -> str:
    try:
        from . import __version__

        return str(__version__)
    except Exception:  # noqa: BLE001
        return ""
