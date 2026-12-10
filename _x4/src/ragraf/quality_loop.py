"""Контур качества индекса: набор проверок, запись прогона, разбор расхождений.

Зачем отдельный модуль, а не ещё одна операция в фасаде. Возможность
`quality-loop` объявлена в данных слоя изданий (`src/ragraf/edition_baseline.json`)
двумя операциями: `quality_suite` и `quality_diff`. Пока кода не было, она честно
попадала в раздел `missing`. Если бы логика легла в фасад, проверять её можно было
бы только через фасад, то есть с лицензией, с открытым корпусом и с журналом
доступа — а сравнивать два прогона надо уметь и на копии журнала в песочнице.
Поэтому здесь только данные и вычисления, а обёртки — в `facade.py`.

Что проверяется и чего НЕ проверяется. Набор смотрит ПОКАЗАТЕЛИ ИНДЕКСА:
размер чанков, обрезанные сигнатуры, доступность вектора, честность режима
`capability`, долю неполного разбора. Конвенции проекта (BOM, доктрина, числа в
документах) — дело чекера `tools/Invoke-ProjectDoctrine.ps1`; дублировать его
здесь значило бы получить вторую копию, которая расходится с первой.

Детерминизм — обязательное свойство, а не удобство. Два прогона на неизменённом
индексе обязаны дать ОДИН И ТОТ ЖЕ ответ, иначе сравнивать прогоны бессмысленно:
любое «расхождение» можно будет списать на шум. Отсюда три правила:

  * в измерении нет времени, длительности и случайных значений;
  * доли считаются ЦЕЛЫМИ промилле, а не числами с плавающей точкой;
  * порядок проверок задан закрытым списком `CHECK_IDS`, а не порядком словаря.

Что попадает в журнал. Только числа и имена проверок: ни строк кода, ни путей
файлов, ни содержимого чанков. Прогон качества не имеет права становиться вторым
индексом и не должен хранить то, что хранит индекс.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from dataclasses import dataclass
from typing import Any

# Предел размера чанка в токенах. Одно значение на весь продукт: прежде оно
# стояло числом внутри запроса `facade._quality` и внутри ответа того же метода,
# то есть в двух местах, которые могли разойтись молча.
CHUNK_BUDGET_TOKENS = 8000

# Доля неполного разбора, выше которой набор говорит о размытом индексе.
# Промилле, а не проценты: целое число не зависит от порядка сложения.
PARSE_PARTIAL_WARN_PROMILLE = 200

# Закрытый список проверок. Порядок — часть ответа: он же порядок в `checks`.
CHECKS: tuple[tuple[str, str], ...] = (
    ("chunks_over_budget", "чанки сверх предела размера"),
    ("signature_truncated", "обрезанные сигнатуры функций"),
    ("vector_available", "доступность векторного поиска"),
    ("capability_honest", "честность режима capability"),
    ("parse_partial", "доля неполного разбора файлов"),
)
CHECK_IDS: tuple[str, ...] = tuple(item[0] for item in CHECKS)

# Закрытый список состояний проверки. `unknown` — не «всё хорошо», а «измерить
# нечем»: причина называется, и это отличает честную деградацию от зелени.
STATUSES: tuple[str, ...] = ("ok", "warn", "problem", "unknown")

# Предел, после которого ответ напоминает: автоматической ротации нет.
QUALITY_RUN_SOFT_LIMIT = 500

# Ключи записи прогона: по ним проверяется, что в журнал не попали строки кода.
RUN_FIELDS: tuple[str, ...] = (
    "id", "ts", "rev", "capability", "digest", "label", "findings", "problems",
)

QA_DDL = f"""
CREATE TABLE IF NOT EXISTS quality_run (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  rev_id TEXT NOT NULL,
  capability TEXT NOT NULL,
  project TEXT NOT NULL,
  checks INTEGER NOT NULL,
  findings INTEGER NOT NULL,
  problems INTEGER NOT NULL,
  label TEXT,
  payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_quality_rev ON quality_run(rev_id, id);
"""

# Перенесено из quality.py при разделении 25.10.2026.
# Измерение индекса осталось в quality.py: его читает базовая операция
# index_status (facade.py:2175-2198), поэтому оно не может быть платным.
from .quality import (  # noqa: F401 — общие помощники измерения
    QualityRefusal,
    Sources,
    _capability,
    _chunks,
    _count,
    _parse,
    _pick,
    _scalar,
    _signatures,
    _vectors,
    canonical,
    digest,
    journal_path,
    journal_stats,
    measures,
    prune_keep_default,
)
from . import quality as _quality  # константы читаются через модуль


def suite(sources: Sources, *, rev: str | None, capability: str | None = None,
          session: str = "") -> dict[str, Any]:
    """Измерение по действующей ревизии. Ничего не пишет.

    Отсутствие индекса — не исключение, а состояние: ответ с `ok=false` и
    названной причиной. Падение здесь означало бы, что клиент вместо «индекс не
    собран» получает трассировку и не может отличить дефект контура от пустого
    корпуса.

    С этапа X4 в измерение входит блок `cases` — проверка ФИКСИРОВАННЫХ кейсов
    (файл `quality-cases.yaml` и задачи `bench/tasks.yaml`). В отпечаток он НЕ
    входит (C7): отпечаток описывает индекс, а кейс — вопрос и способ ответа.
    """
    rev_id = str(rev or "").strip()
    if not rev_id:
        return {
            "ok": False,
            "reason": "индекс не создан: у корпуса нет действующей ревизии, измерять нечего",
            "rev": None,
            "capability": None,
            "checks": [],
            "totals": {"checks": 0, "ok": 0, "warn": 0, "problem": 0, "unknown": 0},
            "findings": [],
            "corpus": {"files": 0, "nodes": 0, "edges": 0},
            # `measures` есть и здесь: форма ответа одна, а не «есть/нет» в
            # зависимости от состояния корпуса. Пустой блок честнее отсутствия.
            "measures": {},
            # Журнал читается и без индекса: это состояние журнала, а не индекса.
            "journal": journal_stats(sources),
            "cases": {"declared": 0, "totals": {}, "cases": [],
                       "reason": "индекса нет: кейсы проверить нечем"},
            "limits": ["прогон без индекса: ни одна проверка не выполнена"],
        }

    claimed = str(capability or "").strip() or str(
        _scalar(sources.graph, "SELECT capability FROM rev WHERE rev_id = ?", (rev_id,), "") or "")

    # Показатели считаются ОДИН раз и здесь же: проверки берут числа из этого
    # расчёта, а `index_status.quality` перекладывает его в свою форму. Второго
    # запроса к chunk_map и node быть не должно — иначе правка предела размера
    # чанка в одном месте оставит второе врать молча.
    measured = measures(sources, rev=rev_id)
    checks = [
        _chunks(measured["chunks"]),
        _signatures(measured["signatures"]),
        _vectors(measured["vectors"]),
        _capability(sources, rev_id, claimed),
        _parse(sources, rev_id),
    ]
    totals = {"checks": len(checks), "ok": 0, "warn": 0, "problem": 0, "unknown": 0}
    for item in checks:
        totals[str(item["status"])] += 1
    findings = [str(item["id"]) for item in checks if item["status"] in ("warn", "problem")]

    corpus = {
        "files": int(_scalar(sources.graph,
                             "SELECT COALESCE(SUM(file_count), 0) FROM rev WHERE rev_id = ?",
                             (rev_id,))),
        "nodes": int(_scalar(sources.graph,
                             "SELECT COALESCE(SUM(node_count), 0) FROM rev WHERE rev_id = ?",
                             (rev_id,))),
        "edges": int(_scalar(sources.graph,
                             "SELECT COALESCE(SUM(edge_count), 0) FROM rev WHERE rev_id = ?",
                             (rev_id,))),
    }

    limits = [
        "набор проверяет ПОКАЗАТЕЛИ ИНДЕКСА, а не конвенции проекта: "
        "BOM, доктрину и числа в документах проверяет чекер",
        "каскад оформления, качество ранжирования и полнота ответов не измеряются: "
        "для этого нужны запросы пользователя, а не индекс",
    ]
    unknown = [str(item["id"]) for item in checks if item["status"] == "unknown"]
    if unknown:
        limits.append("измерить не удалось: " + ", ".join(unknown))

    payload: dict[str, Any] = {
        "ok": True,
        "reason": "",
        "rev": rev_id,
        "capability": claimed or None,
        "checks": checks,
        "totals": totals,
        "findings": findings,
        "corpus": corpus,
        "limits": limits,
        # `measures` входит в отпечаток: два РАЗНЫХ измерения не должны давать
        # один digest. Записи прежнего формата (без блока) сравнимы с новыми
        # только через ревизию — в отчёте это названо.
        "measures": measured,
        "cases": _cases_block(sources, rev_id, session),
    }
    # `journal` НЕ входит в отпечаток, и это не упущение: число прогонов меняется
    # от каждой записи, поэтому с ним два измерения одного и того же индекса
    # давали бы разные digest — свойство «два прогона на неизменённом индексе
    # совпадают» ломалось бы самой записью в журнал. Отпечаток описывает ИНДЕКС.
    # По той же причине исключён `cases` (C7 плана): кейс — это вопрос и способ
    # ответа, а не состояние индекса; иначе правка файла кейсов меняла бы
    # отпечаток индекса и ломала бы сравнение прогонов.
    payload["digest"] = digest({key: value for key, value in payload.items()
                                if key not in ("digest", "journal", "cases")})
    payload["journal"] = journal_stats(sources)
    return payload


def _cases_block(sources: Sources, rev_id: str, session: str = "") -> dict[str, Any]:
    """Проверка кейсов при прогоне. Ошибка кейсов НЕ отменяет измерение индекса.

    Почему так: сломанный файл кейсов — дефект объявления, а не индекса; отвечать
    «прогон не выполнен» значило бы прятать числа индекса из-за опечатки в YAML.
    Поэтому причина называется в блоке `cases`, а прогон остаётся.
    """
    root = str(getattr(getattr(sources.control, "cfg", None), "root", "") or "")
    out: dict[str, Any] = {"declared": 0, "totals": {}, "cases": [], "reason": ""}
    if not root:
        out["reason"] = "корень корпуса неизвестен: файл кейсов не найти"
        return out
    try:
        from . import quality_cases as cases_mod

        declared = cases_mod.load_cases(root)
        bench = cases_mod.load_bench(root)
        cases = list(declared.get("cases") or []) + list(bench.get("cases") or [])
        out["files"] = {
            "cases": str(declared.get("path") or ""),
            "bench": str(bench.get("path") or ""),
            "cases_ok": bool(declared.get("ok")),
            "bench_ok": bool(bench.get("ok")),
        }
        problems = [str(item.get("reason") or "")
                    for item in (declared, bench) if not item.get("ok")]
        if problems:
            out["reason"] = "; ".join(problems)
        if not cases:
            out["reason"] = out["reason"] or "кейсов не объявлено: проверять нечего"
            return out
        evaluated = cases_mod.evaluate(cases, graph=sources.graph,
                                       control=sources.control.conn, rev=rev_id,
                                       session=session)
        out.update({
            "declared": int(evaluated.get("declared") or 0),
            "totals": dict(evaluated.get("totals") or {}),
            "cases": list(evaluated.get("cases") or []),
            "session": str(evaluated.get("session") or ""),
            "bench_not_machine_checkable": int(bench.get("not_machine_checkable") or 0),
        })
    except Exception as exc:  # noqa: BLE001 — причина называется, а не глотается
        out["reason"] = f"кейсы не проверены: {type(exc).__name__}: {exc}"
    return out


def ensure_table(conn: sqlite3.Connection) -> None:
    """Добавить таблицу прогонов в существующий журнал (схему не меняя)."""
    conn.executescript(_quality.QA_DDL)
    conn.commit()


def record(sources: Sources, measurement: dict[str, Any], *, label: str = "") -> dict[str, Any]:
    """Записать прогон в журнал. Пустое измерение не записывается.

    Зачем запись вообще нужна: `quality_diff` сравнивает ПРОГОНЫ, а не запросы.
    Без журнала сравнивать было бы нечего, и «что изменилось с прошлого раза»
    отвечалось бы пересчётом, то есть сравнением индекса с самим собой.
    """
    if not measurement.get("ok"):
        raise QualityRefusal(str(measurement.get("reason") or "измерение не выполнено"))
    conn = sources.control.conn
    if getattr(sources.control, "readonly", False):
        raise QualityRefusal("журнал открыт только на чтение: прогон не записан, "
                             "измерение выполнено")
    ensure_table(conn)
    totals = measurement.get("totals") or {}
    conn.execute(
        """INSERT INTO quality_run
             (ts, rev_id, capability, project, checks, findings, problems, label, payload)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            _now(),
            str(measurement.get("rev") or ""),
            str(measurement.get("capability") or ""),
            str(getattr(getattr(sources.control, "cfg", None), "project", "") or ""),
            int(totals.get("checks") or 0),
            int(len(measurement.get("findings") or [])),
            int(totals.get("problem") or 0),
            str(label or ""),
            canonical(measurement),
        ),
    )
    conn.commit()
    row = conn.execute("SELECT last_insert_rowid() AS id").fetchone()
    run_id = int(row[0] if not isinstance(row, sqlite3.Row) else row["id"])
    return {
        "id": run_id,
        "rev": str(measurement.get("rev") or ""),
        "digest": str(measurement.get("digest") or ""),
        "label": str(label or ""),
        "findings": list(measurement.get("findings") or []),
        "problems": int(totals.get("problem") or 0),
    }


def run(sources: Sources, *, rev: str | None, capability: str | None = None,
        label: str = "", do_record: bool = True, session: str = "") -> dict[str, Any]:
    """Измерить и, если просят, записать. Ответ — измерение плюс запись.

    Ключ `run` содержит номер записи, который нов у каждого прогона, поэтому
    сравнивать два прогона надо по `digest` и `suite`, а не по всему ответу.
    Это названо здесь, чтобы вызывающий не сравнивал ответ целиком и не считал
    нормальное различие номеров расхождением.

    `session` называет сеанс, чьи кейсы поведения проверяются (X4). Без него
    кейсы вида `trace` честно остаются `unknown`: шагов взять неоткуда.
    """
    measurement = suite(sources, rev=rev, capability=capability, session=session)
    if not measurement.get("ok"):
        return {"ok": False, "reason": measurement.get("reason"), "suite": measurement,
                "run": None}
    entry: dict[str, Any] | None = None
    if do_record:
        try:
            entry = record(sources, measurement, label=label)
        except QualityRefusal as exc:
            measurement = dict(measurement)
            measurement["limits"] = list(measurement.get("limits") or []) + [str(exc)]
    return {"ok": True, "reason": "", "digest": measurement.get("digest"),
            "suite": measurement, "run": entry}


def _now() -> str:
    from . import util

    return util.now_iso()


# ---------------------------------------------------------------------------
# Прореживание журнала
# ---------------------------------------------------------------------------

# Сколько последних прогонов не трогается при прореживании. Значение ВЫВОДИТСЯ
# из предела журнала, а не задаётся вторым числом. Прежде рядом жили два
# независимых числа: `_quality.QUALITY_RUN_SOFT_LIMIT = 500` и `PRUNE_KEEP_DEFAULT = 20`,
# и связь держалась комментарием, а не кодом. Измеренный дефект класса: предел
# сменили бы — умолчание прореживания осталось бы прежним, и «привести журнал
# под предел» этого бы не сделало.
#
# Доля 1/25 названа, а не выбрана «покрепче»: при пределе 500 остаётся 20
# прогонов — столько нужно, чтобы сравнение «до/после» и разбор расхождений
# оставались возможны без восстановления копии; при этом умолчание держится на
# порядок ниже предела, то есть прореживание остаётся редким событием.
_quality.PRUNE_KEEP_SHARE = 25


def _backup_journal(sources: Sources, *, expect_rows: int) -> dict[str, Any]:
    """Копия журнала рядом с ним, с проверкой полноты.

    Копия делается средствами SQLite (`Connection.backup`), а не копированием
    файла: журнал живёт в режиме WAL, и часть свежих страниц лежит в `-wal`.
    Побайтовая копия основного файла в этом режиме может не содержать последних
    записей — то есть «бэкап есть» было бы ложью ровно в том случае, когда он
    нужен.
    """
    path = journal_path(sources)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = f"{path}.bak-{stamp}-quality"
    dest = sqlite3.connect(target)
    try:
        sources.control.conn.backup(dest)
    except sqlite3.Error as exc:
        dest.close()
        raise QualityRefusal(
            f"копия журнала не сделана ({type(exc).__name__}): удаление отменено") from exc
    dest.close()
    size = 0
    try:
        size = int(os.path.getsize(target))
    except OSError as exc:
        raise QualityRefusal(
            f"копия журнала не создана: {type(exc).__name__} — удаление отменено") from exc
    if size <= 0:
        raise QualityRefusal("копия журнала пуста: удаление отменено")
    probe = sqlite3.connect(target)
    try:
        copied = int(probe.execute("SELECT COUNT(*) FROM quality_run").fetchone()[0])
    except sqlite3.Error as exc:
        raise QualityRefusal(
            f"копия журнала не открывается ({type(exc).__name__}): удаление отменено") from exc
    finally:
        probe.close()
    if copied != expect_rows:
        raise QualityRefusal(
            f"копия журнала неполна: строк {copied} против {expect_rows} — "
            "удаление отменено")
    return {"path": target, "bytes": size, "rows": copied}


def prune(sources: Sources, *, keep: int | None = None, dry_run: bool = True,
          confirm: bool = False) -> dict[str, Any]:
    """Прореживание журнала прогонов: копия, подтверждение, удаление по номерам.

    Почему не автоматически. Предел `_quality.QUALITY_RUN_SOFT_LIMIT` объявлен давно, но
    удаление старых прогонов — необратимая операция, и решать её должен человек:
    автоматическая ротация стирала бы ровно то доказательство, которым
    обосновывают «стало хуже». Поэтому команда явная, по умолчанию — сухой
    прогон, а без `confirm` удаления не происходит вовсе.

    Что именно удаляется. Только строки `quality_run` по ЯВНЫМ номерам. Соседние
    таблицы журнала (`drift_entry`, `rev_history`, `event_log`, `ack`,
    `stale_edge`) не трогаются ни при каких значениях: прореживание прогонов
    качества не имеет права уносить историю расхождений и ревизий.
    """
    # `keep=None` — «по умолчанию», и умолчание выводится из предела журнала.
    # Явный `keep=0` остаётся отказом: «удалить всё» не прореживание.
    keep_n = prune_keep_default() if keep is None else int(keep)
    if keep_n < 1:
        raise QualityRefusal(
            f"предел прореживания должен быть не меньше 1, получено {keep_n}: "
            "«удалить всё» — не прореживание")
    control = sources.control
    if getattr(control, "readonly", False):
        raise QualityRefusal("журнал открыт только на чтение: прореживание невозможно, "
                             "смотреть нечего не изменено")
    conn = control.conn
    ensure_table(conn)
    total = int(_count(conn, "SELECT COUNT(*) AS c FROM quality_run"))
    if total == 0:
        raise QualityRefusal("журнал прогонов пуст: прореживать нечего")

    kept = [int(_pick(row, ("id",), 0)) for row in conn.execute(
        "SELECT id FROM quality_run ORDER BY id DESC LIMIT ?", (keep_n,)).fetchall()]
    keep_set = set(kept)
    victims = [int(_pick(row, ("id",), 0)) for row in conn.execute(
        "SELECT id FROM quality_run ORDER BY id").fetchall()]
    victims = [run_id for run_id in victims if run_id not in keep_set]

    limit = int(_quality.QUALITY_RUN_SOFT_LIMIT)
    excess = max(0, total - limit)
    limits = [
        "удаляются только строки quality_run по явным номерам: соседние таблицы "
        "журнала (drift_entry, rev_history, event_log, ack, stale_edge) не трогаются",
        "размер файла после удаления может не уменьшиться: SQLite переиспользует "
        "освободившиеся страницы, VACUUM не выполняется",
    ]
    if excess > 0:
        limits.append(f"журнал выше предела на {excess} записей: прогонов {total} "
                      f"при пределе {limit}, умолчание оставляет "
                      f"{prune_keep_default(limit)}")
    path = journal_path(sources)
    size_before = int(os.path.getsize(path)) if os.path.exists(path) else 0
    out: dict[str, Any] = {
        "ok": True,
        "reason": "",
        "dry_run": bool(dry_run),
        "keep": keep_n,
        "keep_default": prune_keep_default(limit),
        "soft_limit": limit,
        "over_limit": excess > 0,
        "excess": excess,
        "total_before": total,
        "kept": sorted(kept),
        "ids": victims,
        "would_delete": len(victims),
        "deleted": 0,
        "backup": "",
        "journal": path,
        "size_before": size_before,
        "size_after": size_before,
        "total_after": total,
        "limits": limits,
    }
    if not victims:
        out["reason"] = (f"журнал в пределе: прогонов {total} при пределе {keep_n} — "
                         "удалять нечего")
        return out
    if dry_run:
        out["reason"] = (f"сухой прогон: было бы удалено {len(victims)} записей "
                         f"({victims[0]}…{victims[-1]}), осталось бы {len(kept)}; "
                         f"выше предела на {excess} записей (прогонов {total} "
                         f"при пределе {limit}); ничего не изменено")
        return out
    if not confirm:
        raise QualityRefusal(
            f"прореживание удаляет {len(victims)} записей журнала безвозвратно: нужен "
            "confirm (--confirm); сейчас ничего не удалено")

    backup = _backup_journal(sources, expect_rows=total)
    out["backup"] = str(backup["path"])
    out["backup_bytes"] = int(backup["bytes"])
    try:
        for run_id in victims:
            conn.execute("DELETE FROM quality_run WHERE id = ?", (int(run_id),))
        left = int(_count(conn, "SELECT COUNT(*) AS c FROM quality_run"))
        if total - left != len(victims):
            conn.rollback()
            raise QualityRefusal(
                f"удалено {total - left} записей вместо {len(victims)}: изменения "
                "отменены, журнал не тронут")
        still = conn.execute(
            "SELECT COUNT(*) AS c FROM quality_run WHERE id IN ("
            + ",".join("?" for _ in victims) + ")", tuple(victims)).fetchone()
        if int(_pick(still, ("c",), 0)) != 0:
            conn.rollback()
            raise QualityRefusal("после удаления часть названных номеров на месте: "
                                 "изменения отменены, журнал не тронут")
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise QualityRefusal(
            f"удаление не выполнено ({type(exc).__name__}): журнал не тронут") from exc

    out["deleted"] = len(victims)
    out["total_after"] = left
    out["size_after"] = int(os.path.getsize(path)) if os.path.exists(path) else 0
    out["reason"] = (f"удалено {len(victims)} записей, осталось {left}; копия журнала — "
                     f"{out['backup']}")
    limits.append("восстановление: скопировать файл копии на место журнала при "
                  "остановленном RAGRAF")
    return out


# ---------------------------------------------------------------------------
# Сравнение прогонов
# ---------------------------------------------------------------------------


def runs(conn: sqlite3.Connection, limit: int = 10) -> list[dict[str, Any]]:
    """Последние прогоны журнала: номер, ревизия, отпечаток, находки."""
    try:
        rows = conn.execute(
            """SELECT id, ts, rev_id, capability, checks, findings, problems, label, payload
                 FROM quality_run ORDER BY id DESC LIMIT ?""",
            (int(limit),),
        ).fetchall()
    except sqlite3.Error:
        return []
    out = []
    for row in rows:
        payload: dict[str, Any] = {}
        try:
            payload = json.loads(row["payload"])
        except Exception:  # noqa: BLE001 — повреждённая запись не ломает список
            payload = {}
        out.append({
            "id": int(row["id"]),
            "ts": str(row["ts"]),
            "rev": str(row["rev_id"]),
            "capability": str(row["capability"]),
            "checks": int(row["checks"] or 0),
            "problems": int(row["problems"] or 0),
            "label": str(row["label"] or ""),
            "digest": str(payload.get("digest") or ""),
            "findings": list(payload.get("findings") or []),
        })
    return out


def _load(conn: sqlite3.Connection, run_id: int) -> dict[str, Any]:
    try:
        row = conn.execute(
            "SELECT id, ts, rev_id, capability, label, payload FROM quality_run WHERE id = ?",
            (int(run_id),),
        ).fetchone()
    except sqlite3.Error as exc:
        raise QualityRefusal(f"журнал прогонов недоступен: {type(exc).__name__}") from exc
    if row is None:
        raise QualityRefusal(f"прогона с номером {run_id} в журнале нет")
    try:
        payload = json.loads(row["payload"])
    except Exception as exc:  # noqa: BLE001 — причина называется
        raise QualityRefusal(
            f"запись прогона {run_id} не разбирается: {type(exc).__name__}") from exc
    if not isinstance(payload, dict):
        raise QualityRefusal(f"запись прогона {run_id} не является измерением")
    return {
        "id": int(row["id"]),
        "ts": str(row["ts"]),
        "rev": str(row["rev_id"]),
        "capability": str(row["capability"]),
        "label": str(row["label"] or ""),
        "suite": payload,
    }


def _format_of(run: dict[str, Any]) -> str:
    """Формат записи прогона: несёт ли она блок `measures` (этап И10 и позже).

    Старые записи отпечатка по `measures` не имеют, поэтому их digest посчитан
    по другому набору полей. Назвать это состоянием, а не догадкой, — задача
    этой функции.
    """
    suite_payload = run.get("suite") or {}
    measures_block = suite_payload.get("measures")
    if isinstance(measures_block, dict) and measures_block:
        return "measures"
    return "legacy"


def diff(sources: Sources, *, from_run: int = 0, to_run: int = 0) -> dict[str, Any]:
    """Сравнить два прогона. По умолчанию — два последних.

    Три состояния, которые обязаны различаться:

      * появилось/исчезло/изменилось — расхождение в самом индексе;
      * ревизии прогонов разные — тогда различие может быть следствием правки
        кода, и вердикт не выносится; в ответе это поле `through_revision`;
      * прогонов меньше двух — честный отказ с причиной, а не сравнение с пустотой.
    """
    conn = sources.control.conn
    ensure_table(conn)
    if from_run or to_run:
        if not (from_run and to_run):
            raise QualityRefusal("нужны оба номера прогона: и «от», и «до»")
        older, newer = _load(conn, from_run), _load(conn, to_run)
        if older["id"] > newer["id"]:
            older, newer = newer, older
    else:
        known = runs(conn, limit=2)
        if len(known) < 2:
            raise QualityRefusal(
                "прогонов меньше двух: сравнивать нечего — сначала quality_suite дважды")
        older = _load(conn, known[1]["id"])
        newer = _load(conn, known[0]["id"])

    before = {str(item.get("id")): item for item in (older["suite"].get("checks") or [])}
    after = {str(item.get("id")): item for item in (newer["suite"].get("checks") or [])}
    appeared = [check_id for check_id in _quality.CHECK_IDS
                if check_id in after and check_id not in before]
    disappeared = [check_id for check_id in _quality.CHECK_IDS
                   if check_id in before and check_id not in after]
    changed = []
    for check_id in _quality.CHECK_IDS:
        if check_id not in before or check_id not in after:
            continue
        was, now = before[check_id], after[check_id]
        if str(was.get("status")) != str(now.get("status")) or \
                was.get("measured") != now.get("measured"):
            changed.append({
                "id": check_id,
                "from": {"status": was.get("status"), "measured": was.get("measured")},
                "to": {"status": now.get("status"), "measured": now.get("measured")},
            })

    # Отпечатки прогонов РАЗНЫХ форматов несравнимы: у записи до этапа И10 блока
    # `measures` нет, digest посчитан по другому набору полей. Проверки при этом
    # сравнимы, и вердикт по ним не подменяется — но молчать об этом значило бы
    # показывать два разных отпечатка при одинаковых числах и разрешать вывод
    # «изменилось» там, где изменился только формат записи.
    older_format = _format_of(older)
    newer_format = _format_of(newer)
    format_comparable = older_format == "measures" and newer_format == "measures"

    through_revision = older["rev"] != newer["rev"]
    if through_revision:
        verdict = None
        reason = (f"прогоны сделаны на разных ревизиях ({older['rev']} → {newer['rev']}): "
                  "различие может быть следствием правки кода, а не дефекта индекса")
    elif not (appeared or disappeared or changed):
        verdict = "без изменений"
        reason = "набор проверок дал тот же результат"
    else:
        verdict = "расхождения"
        reason = "результат набора проверок изменился на неизменной ревизии"

    limits = [
        "сравниваются только те проверки, которые есть в обоих прогонах",
        "две проверки с одинаковым состоянием, но разными числами считаются изменением",
    ]
    if through_revision:
        limits.append("вердикт не выносится: ревизия изменилась, причина различия не установлена")
    if not format_comparable:
        limits.append(
            f"отпечатки несравнимы: прогон {older['id']} в формате {older_format}, "
            f"прогон {newer['id']} в формате {newer_format} — сравнение идёт только "
            "по проверкам, вывод об изменении измерения по отпечатку не выносится")
    return {
        "ok": True,
        "reason": reason,
        "from": {"id": older["id"], "rev": older["rev"],
                 "digest": older["suite"].get("digest"), "format": older_format},
        "to": {"id": newer["id"], "rev": newer["rev"],
               "digest": newer["suite"].get("digest"), "format": newer_format},
        "format_comparable": format_comparable,
        "through_revision": through_revision,
        "verdict": verdict,
        "appeared": appeared,
        "disappeared": disappeared,
        "changed": changed,
        "totals": {
            "appeared": len(appeared),
            "disappeared": len(disappeared),
            "changed": len(changed),
        },
        "limits": limits,
    }


# ---------------------------------------------------------------------------
# Парный прогон по кейсам (X4)
# ---------------------------------------------------------------------------


def pair_runs(sources: Sources, *, from_run: int = 0, to_run: int = 0) -> dict[str, Any]:
    """Сравнить два прогона ПО КЕЙСАМ. По умолчанию — два последних.

    Почему отдельная функция, а не ветка `diff`. `diff` отвечает на вопрос
    «изменились ли показатели индекса» и намеренно НЕ выносит вердикт между
    ревизиями. Здесь другой вопрос: «тот же набор фиксированных кейсов стал
    отвечаться хуже?» — и ответ не усредняется: один упавший ранее проходивший
    кейс блокирует вердикт «не хуже».

    Номера прогонов называются в ответе вместе с ревизиями и отпечатками: без
    этого «стало лучше» нельзя перепроверить.
    """
    conn = sources.control.conn
    ensure_table(conn)
    if from_run or to_run:
        if not (from_run and to_run):
            raise QualityRefusal("нужны оба номера прогона: и «от», и «до»")
        older, newer = _load(conn, from_run), _load(conn, to_run)
        if older["id"] > newer["id"]:
            older, newer = newer, older
    else:
        known = runs(conn, limit=2)
        if len(known) < 2:
            raise QualityRefusal(
                "прогонов меньше двух: сравнивать нечего — сначала quality_suite дважды")
        older = _load(conn, known[1]["id"])
        newer = _load(conn, known[0]["id"])
    from . import quality_cases as cases_mod

    result = cases_mod.pair(
        dict(older["suite"].get("cases") or {}),
        dict(newer["suite"].get("cases") or {}),
        from_run=older, to_run=newer)
    result["ok"] = True
    return result
