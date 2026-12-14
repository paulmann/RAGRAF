"""Сторож расписания: прогоны идут, а не висят — и это видно через 4 часа, а не через сутки.

Зачем отдельный инструмент. Замер 13.12.2026: два дня подряд ни одна карточка
не закрылась, хотя расписание срабатывало. Разбор показал не отказ планировщика,
а ВИСЯЩИЙ ПРОГОН: файловая запись вне рабочей папки ушла в запрос подтверждения,
которого ночью никто не снимает; прогон простоял в `waiting_approval` до
таймаута, а следующие оккурренсы той же задачи подключились к ТОМУ ЖЕ запуску и
умерли вместе с ним. Увидеть это было нечем: журнал есть, но его никто не читает.

Что считается находкой (и почему именно это):

  * run в состоянии `waiting_approval` дольше `--approval-minutes` (15) —
    подтверждение, которого не будет; следующий шаг съест бюджет зря;
  * оккурренс, которому по времени уже пора иметь итог, но попытки нет —
    задача поставлена и потерялась;
  * серия `scheduled_run_timeout` за последние сутки (порог 2) — прогоны
    регулярно не успевают, значит бюджет или состав шага неверны;
  * (с `--ideas`) последняя закрытая карточка в очереди 14j старше `--ideas-hours`
    (36 ч) — работа идёт, а до закрытия не доходит.

Инструмент только читает: runtime.sqlite открывается `mode=ro`, очередь — GET.
Код возврата: 0 — находок нет, 1 — есть, 2 — проверить не удалось (нет журнала).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sqlite3
import sys
import urllib.request
from pathlib import Path

DEFAULT_APPDATA = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")


def find_runtime_db(explicit: str | None) -> Path | None:
    """Журнал рантайма: явный путь, иначе самый свежий из профилейAutoClaw."""
    if explicit:
        path = Path(explicit)
        return path if path.is_file() else None
    roots = sorted(DEFAULT_APPDATA.glob("AutoClaw*/accounts/*/runtime/runtime.sqlite"),
                   key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    return roots[0] if roots else None


def load_tasks(con: sqlite3.Connection) -> dict[str, dict]:
    rows = con.execute(
        "select task_id, label, schedule_json, action_json, status from scheduled_tasks "
        "where deleted_at_ms is null and status = 'enabled'")
    out: dict[str, dict] = {}
    for task_id, label, schedule, action, status in rows:
        try:
            timeout = json.loads(action).get("timeoutSeconds")
        except Exception:  # noqa: BLE001 — кривой action_json не повод падать
            timeout = None
        out[task_id] = {"label": label, "schedule": schedule, "timeout": timeout}
    return out


def last_occurrences(con: sqlite3.Connection, task_id: str, limit: int = 4) -> list[dict]:
    rows = con.execute(
        "select o.planned_at_ms, o.occurrence_id, o.execution_session_id, "
        "a.state, a.error_code, a.started_at_ms, a.finished_at_ms "
        "from scheduled_occurrences o left join scheduled_occurrence_attempts a "
        "on a.occurrence_id = o.occurrence_id "
        "where o.task_id = ? order by o.planned_at_ms desc limit ?", (task_id, limit))
    out = []
    for planned, occ, sess, state, err, started, finished in rows:
        out.append({"planned": planned, "occurrence": occ, "session": sess,
                    "state": state, "error": err, "started": started, "finished": finished})
    return out


def hung_runs(con: sqlite3.Connection, since_ms: int) -> list[dict]:
    """Прогоны, ждущие подтверждения, и время, сколько они так стоят."""
    rows = con.execute(
        "select run_id, session_id, status, updated_at, workspace_root "
        "from work_runs where status = 'waiting_approval' and created_at >= ? "
        "order by updated_at", (dt.datetime.fromtimestamp(since_ms / 1000).isoformat(),))
    out = []
    for run_id, session, status, updated, root in rows:
        try:
            moment = dt.datetime.fromisoformat(str(updated).replace("Z", "+00:00"))
            age = (dt.datetime.now(dt.timezone.utc) - moment).total_seconds() / 60.0
        except Exception:  # noqa: BLE001
            age = None
        out.append({"run": run_id, "session": session, "status": status,
                    "age_minutes": round(age, 1) if age is not None else None,
                    "workspace": root})
    return out


def ideas_stale(hours: float, token_file: str | None = None) -> dict | None:
    """Последняя закрытая карточка очереди: старше порога — находка.

    Путь к токену НЕ зашит: в поставке не должно быть путей внутрь приватного
    дерева. Берётся `--token-file` или переменная окружения; не задано —
    очередь просто не проверяется, с причиной в отчёте.
    """
    raw = token_file or os.environ.get("RAGRAF_MEDIA_TOKEN_FILE") or os.environ.get("MEDIA_API_TOKEN_FILE")
    if not raw:
        return {"ok": False, "reason": "не задан файл токена: --token-file или RAGRAF_MEDIA_TOKEN_FILE"}
    token = Path(raw)
    if not token.is_file():
        return {"ok": False, "reason": f"файл токена не найден: {token}"}
    try:
        request = urllib.request.Request(
            "https://14j.ru/media-api/v1/ideas?status=done",
            headers={"Authorization": "Bearer " + token.read_text(encoding="utf-8").strip()})
        with urllib.request.urlopen(request, timeout=15) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 — сеть не должна валить сторожа
        return {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}
    rows = (data.get("data") or {}).get("items") or (data.get("data") or {}).get("blocks") or []
    stamps = [str(r.get("closed_at") or "") for r in rows if isinstance(r, dict)]
    stamps = [s for s in stamps if s and s != "None"]
    if not stamps:
        return {"ok": False, "reason": "ни одной закрытой карточки не видно"}
    last = max(stamps)
    try:
        moment = dt.datetime.fromisoformat(last.replace("Z", "+00:00"))
        age_h = (dt.datetime.now(dt.timezone.utc) - moment).total_seconds() / 3600.0
    except Exception:  # noqa: BLE001
        return {"ok": False, "reason": f"не разобран closed_at={last!r}"}
    return {"ok": True, "last_closed_at": last, "age_hours": round(age_h, 1),
            "stale": age_h > hours, "cards": len(stamps)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Прогоны идут, а не висят")
    parser.add_argument("--db", default=None, help="путь к runtime.sqlite")
    parser.add_argument("--approval-minutes", type=float, default=15.0,
                        help="сколько ждать подтверждения, прежде чем это находка")
    parser.add_argument("--timeouts", type=int, default=2,
                        help="сколько таймаутов за сутки считать серией")
    parser.add_argument("--ideas", action="store_true", help="проверить и очередь 14j")
    parser.add_argument("--ideas-hours", type=float, default=36.0)
    parser.add_argument("--token-file", default=None,
                        help="токен очереди 14j (или RAGRAF_MEDIA_TOKEN_FILE)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    db = find_runtime_db(args.db)
    if db is None:
        print("проверить не удалось: журнал рантайма не найден (--db <путь>)", file=sys.stderr)
        return 2
    con = sqlite3.connect("file:" + str(db).replace("\\", "/") + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row

    now_ms = int(dt.datetime.now().timestamp() * 1000)
    day_ago = now_ms - 24 * 3600 * 1000
    problems: list[str] = []
    report: dict = {"db": str(db), "tasks": [], "problems": problems}

    try:
        tasks = load_tasks(con)
        statuses = {r["run_id"]: dict(r) for r in con.execute(
            "select run_id, session_id, status, updated_at from work_runs")}
        for task_id, info in tasks.items():
            label = str(info["label"])
            if not label.startswith("RAGRAF"):
                continue
            occurrences = last_occurrences(con, task_id)
            entry = {"task": label, "timeout_min": (info["timeout"] or 0) // 60,
                     "occurrences": []}
            timeouts = 0
            for occ in occurrences:
                moment = dt.datetime.fromtimestamp(occ["planned"] / 1000)
                state = occ["state"] or "—"
                age_min = (now_ms - occ["planned"]) / 60000.0
                run = statuses.get(None) if False else None
                line = {"planned": moment.strftime("%d.%m %H:%M"), "state": state,
                        "error": occ["error"]}
                entry["occurrences"].append(line)
                if occ["error"] == "scheduled_run_timeout" and occ["planned"] >= day_ago:
                    timeouts += 1
                if not occ["state"] and age_min > (entry["timeout_min"] or 240) + 10:
                    problems.append(
                        f"{label}: оккурренс {line['planned']} без итога {age_min:.0f} мин "
                        f"(порог {entry['timeout_min']} мин) — прогон потерялся")
            if timeouts >= args.timeouts:
                problems.append(
                    f"{label}: {timeouts} прогона за сутки кончились таймаутом — "
                    "бюджет или состав шага неверны")
            report["tasks"].append(entry)

        hangs = hung_runs(con, day_ago)
        report["hung"] = hangs
        for run in hangs:
            age = run["age_minutes"]
            if age is not None and age >= args.approval_minutes:
                problems.append(
                    f"run {run['run'][:8]} стоит в waiting_approval {age:.0f} мин "
                    f"(рабочий каталог {run['workspace']}) — подтверждение никто не снимет; "
                    "следующие оккурренсы этой сессии подключатся к нему")
    finally:
        con.close()

    if args.ideas:
        report["ideas"] = ideas_stale(args.ideas_hours, args.token_file)
        if report["ideas"].get("ok") and report["ideas"].get("stale"):
            problems.append(
                f"очередь 14j: последняя закрытая карточка {report['ideas']['age_hours']} ч "
                f"назад (порог {args.ideas_hours} ч) — прогоны не доходят до закрытия")
        elif not report["ideas"].get("ok"):
            problems.append(f"очередь 14j не проверена: {report['ideas'].get('reason')}")

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[schedule] журнал: {db}")
        for entry in report["tasks"]:
            last = entry["occurrences"][0] if entry["occurrences"] else {}
            print(f"  {entry['task'][:52]:54} бюджет {entry['timeout_min']:>3} мин | "
                  f"последний: {last.get('planned', '—')} {last.get('state', '—')}")
        for problem in problems:
            print("  НАХОДКА:", problem)
        print("ИТОГ:", "чисто" if not problems else f"находок {len(problems)}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
