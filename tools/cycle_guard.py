"""Страж цикла: запускаться ли сейчас и что делать с предыдущим прогоном.

Зачем. Замер 12–13.12.2026: оккурренсы создавались по расписанию, но каждый
новый прогон подключался к ТОМУ ЖЕ запуску, который висел в `waiting_approval`
(файловая запись вне рабочей папки ждала подтверждения, которого ночью не
снимают). Один висящий прогон съел двое суток: карточки не закрывались, а
планировщик исправно ставил новые оккурренсы.

Что делает страж. Один вопрос — «можно ли начинать сейчас» — и один ответ,
который не надо толковать. Состояния различаются по журналу рантайма:

  0   свободно: активного прогона нет, начинать можно;
  10  идёт и ДВИЖЕТСЯ: есть свежая активность сессии — не дублировать работу,
      пропустить этот оккурренс (следующее окно проверит снова);
  11  висит на ПОДТВЕРЖДЕНИИ: run в `waiting_approval` дольше порога —
      подтверждения не будет, задачу надо приостановить, а прогон снять;
  12  висит БЕЗ АКТИВНОСТИ: статус не `waiting_approval`, но записей сессии нет
      дольше порога — тот же вывод, причина другая;
  2   проверить нельзя: журнала нет.

Дополнительно печатается совет по бюджету (медиана и p90 успешных прогонов
против текущего окна) и готовая строка комментария для карточки 14j: «почему
идёт так долго» — чтобы статус задания объяснял длительность, а не молчал.

Только чтение: runtime.sqlite открывается `mode=ro`, очередь не трогается.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import statistics
import sys
from pathlib import Path

DEFAULT_APPDATA = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")

CLEAR, BUSY, APPROVAL, STALE, UNKNOWN = 0, 10, 11, 12, 2


def find_db(explicit: str | None) -> Path | None:
    if explicit:
        path = Path(explicit)
        return path if path.is_file() else None
    roots = sorted(DEFAULT_APPDATA.glob("AutoClaw*/accounts/*/runtime/runtime.sqlite"),
                   key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    return roots[0] if roots else None


def pick_task(con: sqlite3.Connection, wanted: str) -> tuple[str, str, int | None]:
    """Задача по подстроке метки: id, метка, бюджет в минутах."""
    rows = list(con.execute(
        "select task_id, label, action_json from scheduled_tasks "
        "where deleted_at_ms is null and status = 'enabled' order by label"))
    hits = [r for r in rows if wanted.lower() in str(r[1]).lower()]
    if not hits:
        raise SystemExit(f"задача не найдена по метке {wanted!r}; есть: "
                         + ", ".join(sorted({str(r[1]) for r in rows})[:6]))
    task_id, label, action = hits[0]
    try:
        timeout = json.loads(action).get("timeoutSeconds")
    except Exception:  # noqa: BLE001
        timeout = None
    return str(task_id), str(label), (timeout // 60 if isinstance(timeout, int) else None)


def last_attempt(con: sqlite3.Connection, task_id: str,
                 skip_session: str | None = None) -> dict | None:
    """Последняя попытка задачи, кроме СВОЕГО оккурренса (иначе страж видит себя)."""
    row = con.execute(
        "select o.planned_at_ms, o.execution_session_id, a.state, a.error_code, "
        "a.started_at_ms, a.finished_at_ms "
        "from scheduled_occurrences o left join scheduled_occurrence_attempts a "
        "on a.occurrence_id = o.occurrence_id "
        "where o.task_id = ? and (? is null or o.execution_session_id is not ?) "
        "order by o.planned_at_ms desc limit 1", (task_id, skip_session, skip_session)).fetchone()
    if not row:
        return None
    planned, session, state, err, started, finished = row
    return {"planned": planned, "session": session, "state": state, "error": err,
            "started": started, "finished": finished}


def last_run(con: sqlite3.Connection, session: str | None,
             exclude_run: str | None = None) -> dict | None:
    if not session:
        return None
    row = con.execute(
        "select run_id, status, created_at, updated_at, workspace_root "
        "from work_runs where session_id = ? and (? is null or run_id is not ?) "
        "order by rowid desc limit 1", (session, exclude_run, exclude_run)).fetchone()
    if not row:
        return None
    return {"run": row[0], "status": row[1], "created": row[2], "updated": row[3],
            "workspace": row[4]}


def last_activity_minutes(con: sqlite3.Connection, session: str | None) -> float | None:
    if not session:
        return None
    row = con.execute(
        "select max(committed_at) from neutral_session_entries where session_id = ?",
        (session,)).fetchone()
    if not row or not row[0]:
        return None
    try:
        moment = dt.datetime.fromisoformat(str(row[0]).replace("Z", "+00:00"))
    except Exception:  # noqa: BLE001
        return None
    return (dt.datetime.now(dt.timezone.utc) - moment).total_seconds() / 60.0


def durations(con: sqlite3.Connection, task_id: str, limit: int = 12) -> list[float]:
    """Минуты успешных прогонов задачи: по ним видно, влезает ли окно."""
    rows = list(con.execute(
        "select a.started_at_ms, a.finished_at_ms, a.state "
        "from scheduled_occurrences o join scheduled_occurrence_attempts a "
        "on a.occurrence_id = o.occurrence_id "
        "where o.task_id = ? order by o.planned_at_ms desc limit ?", (task_id, limit)))
    out = []
    for started, finished, state in rows:
        if state == "succeeded" and started and finished:
            out.append((finished - started) / 60000.0)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Можно ли начинать прогон сейчас")
    parser.add_argument("--task", default="RAGRAF Ideas", help="подстрока метки задачи")
    parser.add_argument("--db", default=None)
    parser.add_argument("--approval-minutes", type=float, default=15.0)
    parser.add_argument("--idle-minutes", type=float, default=20.0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    db = find_db(args.db)
    if db is None:
        print("проверить нельзя: журнал рантайма не найден", file=sys.stderr)
        return UNKNOWN
    con = sqlite3.connect("file:" + str(db).replace("\\", "/") + "?mode=ro", uri=True)

    try:
        task_id, label, budget = pick_task(con, args.task)
        # Страж вызывается ИЗ прогона, который сам выглядит «идёт»: без этого
        # исключения он всегда отвечает 10 на собственном запуске (замер 13.12).
        my_session = os.environ.get("ZWORK_SKILL_SESSION_ID") or None
        my_run = os.environ.get("ZWORK_SKILL_RUN_ID") or None
        attempt = last_attempt(con, task_id, skip_session=my_session)
        run = last_run(con, attempt["session"] if attempt else None, exclude_run=my_run)
        idle = last_activity_minutes(con, attempt["session"] if attempt else None)
        done = durations(con, task_id)
    finally:
        con.close()

    verdict, reason = CLEAR, "активного прогона нет"
    run_age = None
    if run and run.get("status") in ("running", "waiting_approval", "queued"):
        if run["status"] == "waiting_approval":
            # Возраст ожидания — от ПОСЛЕДНЕЙ активности, а не от создания run:
            # прогон мог час работать и только потом встать на подтверждении.
            wait_minutes = idle
            if wait_minutes is None:
                try:
                    moment = dt.datetime.fromisoformat(str(run["updated"]).replace("Z", "+00:00"))
                    wait_minutes = (dt.datetime.now(dt.timezone.utc) - moment).total_seconds() / 60.0
                except Exception:  # noqa: BLE001
                    wait_minutes = None
            run_age = wait_minutes
            if wait_minutes is not None and wait_minutes >= args.approval_minutes:
                verdict = APPROVAL
                reason = (f"run {str(run['run'])[:8]} ждёт подтверждения {wait_minutes:.0f} мин: "
                          "подтверждение никто не снимет")
            else:
                verdict = BUSY
                reason = (f"run {str(run['run'])[:8]} ждёт подтверждения "
                          f"{wait_minutes or 0:.0f} мин — ещё свежий")
        elif idle is not None and idle > args.idle_minutes:
            verdict = STALE
            reason = (f"run {str(run['run'])[:8]} в статусе {run['status']}, но записей сессии нет "
                      f"{idle:.0f} мин (порог {args.idle_minutes:.0f})")
        else:
            verdict = BUSY
            reason = (f"run {str(run['run'])[:8]} идёт, активность {('%.0f мин назад' % idle) if idle is not None else 'не измерена'}")

    advice = ""
    if done and budget:
        ordered = sorted(done)
        median = statistics.median(ordered)
        p90 = ordered[max(0, int(round(0.9 * (len(ordered) - 1))))]
        advice = (f"успешных прогонов {len(done)}: медиана {median:.0f} мин, p90 {p90:.0f} мин, "
                  f"окно {budget} мин")
        if p90 > budget:
            advice += " — окно меньше реального цикла: выпуск сюда не ставить, закрывать карточку раньше"
    elif budget:
        advice = f"успешных прогонов ещё нет, окно {budget} мин"

    comment = ""
    if verdict in (APPROVAL, STALE):
        comment = (f"Прогон идёт долго: {reason}. Дальше запускать нельзя — "
                   "нужно снять подтверждение (или остановить прогон) в интерфейсе, "
                   "затем возобновить задачу.")
    elif verdict == BUSY:
        comment = f"Прогон ещё идёт: {reason}; этот заход пропущен, чтобы не дублировать работу."

    report = {"task": label, "task_id": task_id, "budget_minutes": budget,
              "verdict": verdict, "reason": reason, "advice": advice,
              "run": run, "idle_minutes": None if idle is None else round(idle, 1),
              "durations": [round(d, 1) for d in done], "comment": comment}

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        names = {CLEAR: "свободно", BUSY: "идёт и движется", APPROVAL: "висит на подтверждении",
                 STALE: "висит без активности", UNKNOWN: "неизвестно"}
        print(f"[cycle_guard] {label} | бюджет {budget} мин | вердикт: {names[verdict]} ({verdict})")
        print(f"  причина: {reason}")
        if advice:
            print(f"  окно: {advice}")
        if comment:
            print(f"  комментарий для карточки 14j: {comment}")
    return verdict


if __name__ == "__main__":
    raise SystemExit(main())
