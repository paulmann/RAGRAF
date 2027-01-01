"""Страж цикла: не видит сам себя, но видит чужой прогон.

Зачем этот набор. 13.12.2026 страж `tools/cycle_guard.py` на своём же прогоне
ответил «идёт и движется» (код 10): он брал последний оккурренс задачи, а это и
есть вызывающий прогон, и предлагал пропустить заход из-за самого себя. Правка
(пропуск своего run и своего оккурренса) обязана быть проверяемой с двух
сторон: со своей личностью — 0, без неё тот же самый журнал — 10.

Запуск: python tests/test_cycle_guard.py
"""
from __future__ import annotations

import datetime as dt
import os
import pathlib
import sqlite3
import sys
import tempfile

TOOLS = pathlib.Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

import cycle_guard as guard  # noqa: E402

CHECKS = 0
FAILED = 0


def check(name: str, ok: bool) -> None:
    global CHECKS, FAILED
    CHECKS += 1
    if ok:
        print(f"  [OK ] {name}")
    else:
        FAILED += 1
        print(f"  [FAIL] {name}")


def iso(minutes_ago: float) -> str:
    moment = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes_ago)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


SCHEMA = """
create table scheduled_tasks (task_id text, label text, action_json text,
                              deleted_at_ms integer, status text);
create table scheduled_occurrences (occurrence_id text, task_id text,
                                    planned_at_ms integer, execution_session_id text);
create table scheduled_occurrence_attempts (occurrence_id text, state text,
                                            error_code text, started_at_ms integer,
                                            finished_at_ms integer);
create table work_runs (run_id text, session_id text, status text, created_at text,
                        updated_at text, workspace_root text);
create table neutral_session_entries (session_id text, committed_at text);
"""


def build(path: pathlib.Path, *, own: bool = True, own_run_status: str = "running",
          foreign: dict | None = None, own_activity_minutes: float = 0.0) -> None:
    """Журнал: (необязательно) свой прогон + (необязательно) чужой той же задачи.

    Порядок важен: страж смотрит ПОСЛЕДНИЙ оккурренс, поэтому «зовущий»
    вставляется последним только там, где сценарий именно про него.
    """
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.execute("insert into scheduled_tasks values (?,?,?,?,?)",
                ("task-ideas", "RAGRAF Ideas — тест", '{"timeoutSeconds": 12600}', None, "enabled"))
    if own:
        con.execute("insert into scheduled_occurrences values (?,?,?,?)",
                    ("occ-own", "task-ideas", 2, "session-own"))
        con.execute("insert into work_runs values (?,?,?,?,?,?)",
                    ("run-own", "session-own", own_run_status, iso(0), iso(0), "C:/work"))
        con.execute("insert into neutral_session_entries values (?,?)",
                    ("session-own", iso(own_activity_minutes)))
    if foreign:
        con.execute("insert into scheduled_occurrences values (?,?,?,?)",
                    ("occ-foreign", "task-ideas", 1, "session-foreign"))
        con.execute("insert into work_runs values (?,?,?,?,?,?)",
                    ("run-foreign", "session-foreign", foreign["status"], iso(10), iso(1), "C:/work"))
        con.execute("insert into neutral_session_entries values (?,?)",
                    ("session-foreign", iso(foreign["idle"])))
    con.commit()
    con.close()


def with_own_identity():
    os.environ["ZWORK_SKILL_SESSION_ID"] = "session-own"
    os.environ["ZWORK_SKILL_RUN_ID"] = "run-own"


def without_identity():
    os.environ.pop("ZWORK_SKILL_SESSION_ID", None)
    os.environ.pop("ZWORK_SKILL_RUN_ID", None)


def main() -> int:
    print("=" * 70)
    print("СТРАЖ ЦИКЛА: собственная личность и чужой прогон")
    print("=" * 70)

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = pathlib.Path(tmp)

        # 1. Явный путь, которого нет, — «журнала нет», а не падение.
        check("нет журнала: find_db(несуществующий) = None",
              guard.find_db(str(tmpdir / "nope.sqlite")) is None)

        # 2. Свой оккурренс новейший и его прогон идёт — сь своей личностью свободно.
        db_own = tmpdir / "own.sqlite"
        build(db_own, own=True)
        with_own_identity()
        check("свой работающий прогон не считается занятостью (код 0)",
              guard.main(["--task", "RAGRAF Ideas", "--db", str(db_own)]) == guard.CLEAR)

        # 3. Тот же журнал, но вызовющий не назвался — самоблокировка видна (замер 13.12).
        without_identity()
        check("тот же журнал без имени вызывающего — занято (код 10)",
              guard.main(["--task", "RAGRAF Ideas", "--db", str(db_own)]) == guard.BUSY)

        # 4. Действительно чужой идущий прогон виден и своей личностью.
        db_foreign = tmpdir / "foreign.sqlite"
        build(db_foreign, own=False, foreign={"status": "running", "idle": 1})
        with_own_identity()
        check("чужой идущий прогон — занято (код 10) и при своей личности",
              guard.main(["--task", "RAGRAF Ideas", "--db", str(db_foreign)]) == guard.BUSY)
        without_identity()

        # 5. Чужой прогон висит на подтверждении дольше порога.
        db_approval = tmpdir / "approval.sqlite"
        build(db_approval, own=False, foreign={"status": "waiting_approval", "idle": 40})
        without_identity()
        check("чужое подтверждение 40 мин — «висит» (код 11)",
              guard.main(["--task", "RAGRAF Ideas", "--db", str(db_approval),
                          "--approval-minutes", "15"]) == guard.APPROVAL)

        # 6. Чужой прогон «running», но молчит дольше порога.
        db_stale = tmpdir / "stale.sqlite"
        build(db_stale, own=False, foreign={"status": "running", "idle": 90})
        without_identity()
        check("чужой прогон молчит 90 мин — «висит без активности» (код 12)",
              guard.main(["--task", "RAGRAF Ideas", "--db", str(db_stale),
                          "--idle-minutes", "20"]) == guard.STALE)

        # 7. Функции уровня выбора: свой оккурренс пропускается, чужой берётся.
        db_both = tmpdir / "both.sqlite"
        build(db_both, own=True, foreign={"status": "running", "idle": 1})
        con = sqlite3.connect(db_both)
        attempt = guard.last_attempt(con, "task-ideas", skip_session="session-own")
        check("last_attempt пропускает свой оккурренс",
              attempt is not None and attempt["session"] == "session-foreign")
        newest = guard.last_attempt(con, "task-ideas")
        check("без пропуска last_attempt берёт новейший (свой)",
              newest is not None and newest["session"] == "session-own")
        run = guard.last_run(con, "session-own", exclude_run="run-own")
        check("last_run исключает названный прогон", run is None)
        run_all = guard.last_run(con, "session-own")
        check("без исключения last_run видит свой прогон",
              run_all is not None and run_all["run"] == "run-own")
        con.close()

        # 8. Задачи без прогонов: страж свободен, а не падает.
        db_empty = tmpdir / "empty.sqlite"
        con = sqlite3.connect(db_empty)
        con.executescript(SCHEMA)
        con.execute("insert into scheduled_tasks values (?,?,?,?,?)",
                    ("task-ideas", "RAGRAF Ideas — тест", "{}", None, "enabled"))
        con.commit()
        con.close()
        with_own_identity()
        check("журнал без оккурренсов — свободно (код 0)",
              guard.main(["--task", "RAGRAF Ideas", "--db", str(db_empty)]) == guard.CLEAR)

        # 9. Неизвестная метка задачи — отказ, а не «свободно».
        raised = False
        try:
            guard.main(["--task", "такой-задачи-нет", "--db", str(db_empty)])
        except SystemExit:
            raised = True
        check("неизвестная метка задачи — отказ (не молчаливое «свободно»)", raised)

        # 9a. Выбор базы (замер 01.01.2027, выпуск 0.42.0): самый свежий
        # runtime.sqlite был у учётной записи без задач, а задача «выпуск»
        # лежала в базе другой учётной записи. find_db обязан выбрать базу с
        # включёнными задачами, а не первую по mtime.
        appdata = tmpdir / "appdata"
        fresh_dir = appdata / "AutoClaw-oversea-official" / "accounts" / "fresh" / "runtime"
        old_dir = appdata / "AutoClaw-oversea-official" / "accounts" / "withtask" / "runtime"
        fresh_dir.mkdir(parents=True)
        old_dir.mkdir(parents=True)
        db_fresh = fresh_dir / "runtime.sqlite"
        db_with_task = old_dir / "runtime.sqlite"
        build(db_fresh, own=False)
        con = sqlite3.connect(db_fresh)
        con.execute("delete from scheduled_tasks")  # свежая база без включённых задач
        con.commit()
        con.close()
        build(db_with_task, own=False)
        os.utime(db_with_task, (1_700_000_000, 1_700_000_000))
        os.utime(db_fresh, (1_800_000_000, 1_800_000_000))
        saved_appdata = guard.DEFAULT_APPDATA
        try:
            guard.DEFAULT_APPDATA = appdata
            picked = guard.find_db(None)
            check("find_db выбирает базу с включённой задачей, а не свежую пустую",
                  picked == db_with_task)
            check("явный --db остаётся приоритетным",
                  guard.find_db(str(db_fresh)) == db_fresh)
        finally:
            guard.DEFAULT_APPDATA = saved_appdata

        # 10. Прогон ДРУГОЙ задачи в том же дереве (замер 21.12.2026: цикл 01:00
        # стартовал посреди ручного прогона выпуска).
        def build_other(path: pathlib.Path, idle: float) -> None:
            con = sqlite3.connect(path)
            con.executescript(SCHEMA)
            con.execute("insert into scheduled_tasks values (?,?,?,?,?)",
                        ("task-ideas", "RAGRAF Ideas — тест", '{"timeoutSeconds": 12600}', None, "enabled"))
            con.execute("insert into work_runs values (?,?,?,?,?,?)",
                        ("run-other", "session-other", "running", iso(0), iso(0), str(guard.ROOT)))
            con.execute("insert into neutral_session_entries values (?,?)",
                        ("session-other", iso(idle)))
            con.commit()
            con.close()

        db_other = tmpdir / "other_fresh.sqlite"
        build_other(db_other, idle=1)
        with_own_identity()
        check("активный прогон другой задачи в этом дереве — занято (код 10)",
              guard.main(["--task", "RAGRAF Ideas", "--db", str(db_other)]) == guard.BUSY)

        db_other_old = tmpdir / "other_silent.sqlite"
        build_other(db_other_old, idle=90)
        check("молчащий 90 мин прогон другой задачи — не блокирует (код 0)",
              guard.main(["--task", "RAGRAF Ideas", "--db", str(db_other_old),
                          "--idle-minutes", "20"]) == guard.CLEAR)

        db_reader = tmpdir / "other_reader.sqlite"
        build_other(db_reader, idle=1)
        con = sqlite3.connect(db_reader)
        con.execute("insert into scheduled_tasks values (?,?,?,?,?)",
                    ("task-watch", "RAGRAF · сторож расписания (тест)", "{}", None, "enabled"))
        con.execute("insert into scheduled_occurrences values (?,?,?,?)",
                    ("occ-watch", "task-watch", 1, "session-other"))
        con.commit()
        con.close()
        check("свежий прогон читающей задачи (сторож) — не блокирует (код 0)",
              guard.main(["--task", "RAGRAF Ideas", "--db", str(db_reader)]) == guard.CLEAR)

    without_identity()
    print("-" * 70)
    print(f"ИТОГ: пройдено {CHECKS - FAILED}, провалено {FAILED}")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
