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
против текущего окна) и готовая строка комментария для карточки идей: «почему
идёт так долго» — чтобы статус задания объяснял длительность, а не молчал.

Только чтение: runtime.sqlite открывается `mode=ro`, очередь не трогается.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import statistics
import sys
from pathlib import Path

DEFAULT_APPDATA = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")

CLEAR, BUSY, APPROVAL, STALE, UNKNOWN = 0, 10, 11, 12, 2
ROOT = Path(__file__).resolve().parents[1]


def _enabled_tasks(path: Path) -> int:
    """Сколько включённых задач в журнале; ошибка чтения — ноль, не падение."""
    try:
        con = sqlite3.connect("file:" + str(path).replace("\\", "/") + "?mode=ro", uri=True)
    except sqlite3.Error:
        return 0
    try:
        row = con.execute(
            "select count(*) from scheduled_tasks "
            "where deleted_at_ms is null and status = 'enabled'").fetchone()
        return int(row[0] or 0) if row else 0
    except sqlite3.Error:
        return 0
    finally:
        con.close()


def find_db(explicit: str | None) -> Path | None:
    """База рантайма: явный путь, иначе — та, где есть включённые задачи.

    Замер 01.01.2027 (выпуск 0.42.0): самый свежий `runtime.sqlite` по mtime
    принадлежал учётной записи с нулём задач, и страж ответил «задача не
    найдена», хотя включённая задача «RAGRAF · выпуск» лежала в базе другой
    учётной записи той же установки. Поэтому среди кандидатов выбирается база
    с непустым набором включённых `scheduled_tasks`, и только если такой нет —
    самый свежий кандидат (чтобы прежний отказ остался видимым).
    """
    if explicit:
        path = Path(explicit)
        return path if path.is_file() else None
    roots = sorted(DEFAULT_APPDATA.glob("AutoClaw*/accounts/*/runtime/runtime.sqlite"),
                   key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    for candidate in roots:
        if _enabled_tasks(candidate) > 0:
            return candidate
    return roots[0] if roots else None


def pick_task(con: sqlite3.Connection, wanted: str) -> tuple[str, str, int | None]:
    """Задача по подстроке метки: id, метка, бюджет в минутах."""
    rows = list(con.execute(
        "select task_id, label, action_json from scheduled_tasks "
        "where deleted_at_ms is null and status = 'enabled' order by label"))
    # Сначала совпадение как отдельного слова, затем подстрока: иначе запрос
    # «выпуск» цеплялся за «… (без выпуска)» раньше настоящей задачи выпуска.
    word_hits = [r for r in rows
                 if re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", str(r[1]), re.IGNORECASE)]
    hits = word_hits or [r for r in rows if wanted.lower() in str(r[1]).lower()]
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


def _same_tree(workspace: str | None) -> bool:
    """Рабочий корень прогона — это то же дерево, что у этого инструмента."""
    if not workspace:
        return False
    try:
        a = os.path.normcase(os.path.normpath(str(workspace)))
        b = os.path.normcase(os.path.normpath(str(ROOT)))
    except (TypeError, ValueError):
        return False
    return a == b


def _task_label(con: sqlite3.Connection, session: str) -> str:
    """Метка задачи, которой принадлежит сессия (пусто — ручная/без метки)."""
    try:
        row = con.execute(
            "select t.label from scheduled_occurrences o join scheduled_tasks t"
            " on t.task_id = o.task_id"
            " where o.execution_session_id = ? or o.linked_session_id = ?"
            " order by o.planned_at_ms desc limit 1", (session, session)).fetchone()
    except sqlite3.Error:
        try:
            row = con.execute(
                "select t.label from scheduled_occurrences o join scheduled_tasks t"
                " on t.task_id = o.task_id"
                " where o.execution_session_id = ?"
                " order by o.planned_at_ms desc limit 1", (session,)).fetchone()
        except sqlite3.Error:
            return ""
    return str(row[0] or "") if row else ""


def foreign_active(con: sqlite3.Connection, my_session: str | None, my_run: str | None,
                   exclude_session: str | None, idle_minutes: float = 20.0) -> dict | None:
    """Свежий активный прогон ДРУГОЙ задачи в том же рабочем дереве.

    Замер 21.12.2026: цикл 01:00 стартовал, пока шёл ручной прогон выпуска
    (его run — другая задача, другая сессия). Страж смотрел только свою
    задачу (last_attempt) и отвечал «свободно», цикл начал писать в дерево
    посреди выпуска. Здесь — строки work_runs того же workspace_root;
    молчащие дольше idle_minutes не блокируют (упавший прогон не должен
    останавливать циклы).
    """
    try:
        rows = con.execute(
            "select r.run_id, r.session_id, r.status, r.workspace_root,"
            " (select max(e.committed_at) from neutral_session_entries e"
            "   where e.session_id = r.session_id) as last_at"
            " from work_runs r where r.status in ('running','waiting_approval','queued')"
            " order by r.created_at desc limit 40").fetchall()
    except sqlite3.Error:
        return None
    now = dt.datetime.now(dt.timezone.utc)
    for run_id, session, status, workspace, last_at in rows:
        if my_run and str(run_id) == my_run:
            continue
        if my_session and str(session) == my_session:
            continue
        if exclude_session and str(session) == exclude_session:
            continue
        if not _same_tree(workspace):
            continue
        age = None
        if last_at:
            try:
                moment = dt.datetime.fromisoformat(str(last_at).replace("Z", "+00:00"))
                if moment.tzinfo is None:
                    moment = moment.replace(tzinfo=dt.timezone.utc)
                age = (now - moment).total_seconds() / 60.0
            except ValueError:
                age = None
        if age is not None and age <= idle_minutes:
            label = _task_label(con, str(session))
            low = label.lower()
            if label and "ideas" not in low and "выпуск" not in low:
                # Читающие задачи (сторож, git-бот, roadmap) дерево не пишут —
                # цикл из-за них не пропускается.
                continue
            return {"run": str(run_id), "session": str(session), "status": str(status), "age": age}
    return None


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
        other = foreign_active(con, my_session, my_run,
                               attempt["session"] if attempt else None, args.idle_minutes)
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

    if verdict == CLEAR and other:
        verdict = BUSY
        reason = (f"другой прогон RAGRAF в этом дереве: run {other['run'][:8]} "
                  f"(сессия {other['session'][:8]}) идёт, активность {other['age']:.0f} мин назад")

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
            print(f"  комментарий для карточки идей: {comment}")
    return verdict


if __name__ == "__main__":
    raise SystemExit(main())
