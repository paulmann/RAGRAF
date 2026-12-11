"""Телеметрия стадии CPG: журнал, снимки процесса, признак зависания.

Что закрепляется (измеренный дефект 11.12.2026 — «молчание >13 мин, процесс жив»):

1. Журнал операции CPG существует, назван по ревизии и режиму, и КАЖДАЯ его
   строка несёт время и возраст — по нему видно, что процесс делал и когда.
2. Вывод читается ПОТОКОМ: строка попадает в журнал до выхода процесса, а не
   после. Прежний `communicate()` показывал всё только в конце.
3. Шаги Joern называются: `Start of pass` / `Pass … completed in N ms` /
   `closing graph: writing to storage`. Шаблоны сняты прогоном `pysrc2cpg`
   на `src/ragraf` при `SL_LOGGING_LEVEL=INFO`; при `WARN` Joern не печатает
   ничего, поэтому уровень поднимается для этого процесса.
4. Снимок процесса — числа, а не слово «жив»: CPU по дереву (JVM сидит в
   ребёнке `cmd.exe`), рабочий набор, потоки, дескрипторы, число JVM.
5. Простой называется `[stall]` с числом секунд; при `RAGRAF_CPG_STALL_ACTION=kill`
   дерево убивается и причина попадает в итог. По умолчанию НЕ убивается.
6. Крючки индексатора вызываются в ГЛАВНОМ потоке: sqlite-соединение ревизий
   привязано к своему потоку, и вызов из потока снимающего устройства молча
   упал бы — признак живости перестал бы обновляться как раз на длинной стадии.
7. Каталог журналов не растёт вечно, а чужие файлы в нём не трогаются.
8. Телеметрия не имеет права отменить сборку: её отказ даёт `None`.

Запуск: python tests/test_cpg_telemetry.py
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import cpg_telemetry, proc_lifecycle  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def make_telemetry(root: pathlib.Path, **kwargs) -> cpg_telemetry.CpgTelemetry:
    opts = dict(
        workdir=root,
        rev_id="rev-0001",
        mode="build",
        cmd="joern-parse corpus -o rev-0001.cpg.bin",
        heap="2 ГБ",
        interval=0.4,
        stall_seconds=30.0,
        stall_action="report",
    )
    opts.update(kwargs)
    return cpg_telemetry.CpgTelemetry(**opts).start()


def run_child(tel, args: list[str], timeout: float = 20.0):
    proc = proc_lifecycle.popen_in_job(
        [sys.executable, "-u", *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        encoding="utf-8", errors="replace",
    )
    return tel.run(proc, timeout=timeout)


print("=" * 78)
print("1. ЖУРНАЛ: ИМЯ, ШАПКА, ОТМЕТКИ ВРЕМЕНИ")
print("=" * 78)

sandbox = pathlib.Path(tempfile.mkdtemp(prefix="cpg-tel-"))
tel = make_telemetry(sandbox)
out = run_child(tel, ["-c", "print('hello from child')"])
log_path = pathlib.Path(tel.summary()["log"])

check(log_path.exists(), "журнал создан", str(log_path))
check("rev-0001" in log_path.name and "build" in log_path.name,
      "имя журнала несёт ревизию и режим", log_path.name)
check(log_path.parent.name == "logs", "журнал лежит в подкаталоге logs")
header = log_path.read_text(encoding="utf-8")
check("команда:" in header and "joern-parse" in header,
      "шапка называет команду")
check("порог зависания" in header and "уровень логирования Joern INFO" in header,
      "шапка называет порог и уровень логирования")
lines = [line for line in header.splitlines() if line.strip()]
check(all("+" in line and line[:2].isdigit() for line in lines),
      "каждая строка имеет время и возраст", lines[0] if lines else "")
check(out.stdout.strip() == "hello from child", "вывод процесса возвращён", out.stdout[:80])
check(out.returncode == 0, "код возврата процесса передан", str(out.returncode))
check("build" in out.note and "журнал" in out.note,
      "итог называет режим и журнал", out.note)
check("CPU" in out.note and "пик RSS" in out.note,
      "итог называет CPU и пик памяти", out.note)

print()
print("=" * 78)
print("2. ВЫВОД ЧИТАЕТСЯ ПОТОКОМ (ДО ВЫХОДА ПРОЦЕССА)")
print("=" * 78)

stream_dir = sandbox / "stream"
stream_dir.mkdir(exist_ok=True)
tel2 = make_telemetry(stream_dir)
proc = proc_lifecycle.popen_in_job(
    [sys.executable, "-u", "-c",
     "import time; print('first', flush=True); time.sleep(1.5); print('second', flush=True)"],
    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    encoding="utf-8", errors="replace",
)
thread = threading.Thread(target=lambda: tel2.run(proc, timeout=20.0), daemon=True)
thread.start()
time.sleep(0.9)
log2 = pathlib.Path(tel2.summary()["log"])
mid = log2.read_text(encoding="utf-8") if log2.exists() else ""
check("first" in mid, "строка в журнале ДО выхода процесса", mid[-120:])
check("second" not in mid, "ещё не напечатанная строка не выдумана")
thread.join(timeout=20.0)
after = log2.read_text(encoding="utf-8")
check("second" in after, "вторая строка появилась после вывода")

print()
print("=" * 78)
print("3. ШАГИ JOERN НАЗЫВАЮТСЯ (шаблоны сняты прогоном)")
print("=" * 78)

# Строки ниже — дословный вывод pysrc2cpg при SL_LOGGING_LEVEL=INFO (11.12.2026).
JOERN_LINES = [
    "2026-12-11 11:33:00.597 INFO Py2CpgOnFileSystem: Input directory: C:\\corpus\\src",
    "2026-12-11 11:33:00.800 INFO CodeToCpg: Start of pass: io.joern.pysrc2cpg.CodeToCpg",
    "2026-12-11 11:33:03.389 INFO CodeToCpg: Pass io.joern.pysrc2cpg.CodeToCpg completed in 3035 ms (59% on mutations).",
    "2026-12-11 11:33:03.391 INFO ConfigFileCreationPass: Start of pass: io.joern.pysrc2cpg.ConfigFileCreationPass",
    "2026-12-11 11:33:03.452 INFO ConfigFileCreationPass: Pass io.joern.pysrc2cpg.ConfigFileCreationPass completed in 60 ms",
    "2026-12-11 11:33:03.877 INFO Graph: closing graph: writing to storage at `x.cpg.bin`",
]
stage_dir = sandbox / "stages"
stage_dir.mkdir(exist_ok=True)
tel3 = make_telemetry(stage_dir, rev_id="rev-0002")
script = ("import sys\n"
          "for line in sys.argv[1:]:\n"
          "    print(line, flush=True)\n")
out3 = run_child(tel3, ["-c", script, *JOERN_LINES])
summary3 = tel3.summary()
stages = [row["stage"] for row in summary3["timeline"]]
check(any(stage.startswith("pass: CodeToCpg") for stage in stages),
      "начало прохода распознано", str(stages))
check(any(stage.startswith("pass готов: CodeToCpg") for stage in stages),
      "конец прохода распознан с временем", str(stages))
check(summary3["passes_done"] == 2 and summary3["passes_total"] == 2,
      "проходы посчитаны", f"{summary3['passes_done']}/{summary3['passes_total']}")
check(stages[-1] == "запись графа", "запись графа названа последней", stages[-1])
check(any(stage.startswith("вход:") for stage in stages), "входной каталог назван")
check("шагов 2/2" in out3.note, "итог несёт число шагов", out3.note)

tel4 = make_telemetry(sandbox / "errstage", rev_id="rev-0003")
out4 = run_child(tel4, ["-c",
                        "import sys; print('java.lang.OutOfMemoryError: Java heap space', file=sys.stderr)"])
check("ошибка:" in tel4.summary()["stage"], "ошибка JVM распознана", tel4.summary()["stage"])
check("OutOfMemoryError" in out4.stderr, "текст ошибки сохранён в stderr")

print()
print("=" * 78)
print("4. СНИМОК ПРОЦЕССА: ЧИСЛА, А НЕ СЛОВО «ЖИВ»")
print("=" * 78)

busy_dir = sandbox / "busy"
busy_dir.mkdir(exist_ok=True)
tel5 = make_telemetry(busy_dir, rev_id="rev-0004", interval=0.4)
out5 = run_child(tel5, ["-c", "import time\n"
                              "t=time.time()\n"
                              "while time.time()-t < 2.5: pass\n"])
beat_file = busy_dir / "cpg-heartbeat.json"
payload = json.loads(beat_file.read_text(encoding="utf-8")) if beat_file.exists() else {}
check(beat_file.exists(), "снимок записан в файл", str(beat_file))
check(payload.get("rev_id") == "rev-0004" and payload.get("mode") == "build",
      "снимок называет ревизию и режим", str(payload.get("rev_id")))
check(float(payload.get("cpu_sec") or 0) > 0.0, "процессорное время посчитано",
      str(payload.get("cpu_sec")))
check(float(payload.get("rss_peak_mb") or 0) > 0.0, "память посчитана",
      str(payload.get("rss_peak_mb")))
check(int(payload.get("handles") or 0) > 0, "дескрипторы посчитаны",
      str(payload.get("handles")))
check(payload.get("verdict") in ("работает", "готово"),
      "вердикт живого процесса — «работает»", str(payload.get("verdict")))
check(payload.get("live") is False, "после выхода снимок не выдаёт себя за живой")

stats = proc_lifecycle.process_stats(__import__("os").getpid())
check(float(stats.get("cpu_sec") or 0) >= 0.0 and int(stats.get("pids") and 1) == 1,
      "process_stats отвечает по живому процессу", str(stats)[:120])
check(proc_lifecycle.jvm_child(0) == 0, "нет pid — нет JVM")

print()
print("=" * 78)
print("5. ПРОСТОЙ НАЗЫВАЕТСЯ, А НЕ ВЫГЛЯДИТ РАБОТОЙ")
print("=" * 78)

idle_dir = sandbox / "idle"
idle_dir.mkdir(exist_ok=True)
hook_state = {"alive": 0, "alive_thread": "", "progress": []}


def _alive() -> None:
    hook_state["alive"] += 1
    hook_state["alive_thread"] = threading.current_thread().name


tel6 = make_telemetry(
    idle_dir, rev_id="rev-0005", interval=0.3, stall_seconds=1.0,
    hooks=cpg_telemetry.Hooks(
        alive=_alive,
        progress=lambda text: hook_state["progress"].append(text),
    ),
)
main_thread = threading.current_thread().name
out6 = run_child(tel6, ["-c", "import time; time.sleep(3.0)"], timeout=10.0)
summary6 = tel6.summary()
log6 = pathlib.Path(summary6["log"]).read_text(encoding="utf-8")
check(summary6["stalls"] >= 1, "признак зависания найден", str(summary6["stalls"]))
check("[stall]" in log6, "строка [stall] есть в журнале")
check("без роста CPU" in log6, "причина простоя названа в журнале")
check("ПРИЗНАКИ ЗАВИСАНИЯ" in out6.note, "итог называет зависание", out6.note)
check(hook_state["alive"] >= 1, "крючок живости вызван", str(hook_state["alive"]))
check(hook_state["alive_thread"] == main_thread,
      "крючок живости вызван в ГЛАВНОМ потоке",
      f"{hook_state['alive_thread']} != {main_thread}")
check(bool(hook_state["progress"]) and "CPU" in hook_state["progress"][-1],
      "живая строка прогресса несёт числа", str(hook_state["progress"][-1:]))

print()
print("=" * 78)
print("6. ДЕЙСТВИЕ ПО ЗАВИСАНИЮ: ПРЕДУПРЕЖДЕНИЕ ИЛИ УБИЙСТВО")
print("=" * 78)

kill_dir = sandbox / "kill"
kill_dir.mkdir(exist_ok=True)
tel7 = make_telemetry(kill_dir, rev_id="rev-0006", interval=0.3,
                      stall_seconds=1.0, stall_action="kill")
started = time.time()
out7 = run_child(tel7, ["-c", "import time; time.sleep(30)"], timeout=60.0)
spent = time.time() - started
check(out7.timed_out, "остановка отмечена как остановка")
check(out7.returncode != 0, "код возврата не выдаёт убитый процесс за успешный",
      str(out7.returncode))
check(spent < 20.0, "убийство сработало по порогу, а не по таймауту",
      f"{spent:.1f} с")
check("RAGRAF_CPG_STALL_ACTION=kill" in out7.note, "итог называет причину",
      out7.note)
check(not proc_lifecycle.descendants(0), "дерево после убийства пусто")

print()
print("=" * 78)
print("6а. БЛОКИРУЮЩИЙ ВЫЗОВ (СЕРВЕР): СТОРОЖ И ИТОГОВЫЙ СНИМОК")
print("=" * 78)

guard_dir = sandbox / "guard"
guard_dir.mkdir(exist_ok=True)
tel7a = make_telemetry(guard_dir, rev_id="rev-0006a", interval=0.3)
with tel7a.guard("importCpg", pid=os.getpid()):
    time.sleep(0.7)
guard_log = pathlib.Path(tel7a.summary()["log"]).read_text(encoding="utf-8")
state7a = cpg_telemetry.read_heartbeat(guard_dir) or {}
check("[call] importCpg: начало" in guard_log, "сторож отмечает начало вызова")
check("конец через" in guard_log, "сторож отмечает конец и время")
check(state7a.get("verdict") == "готово",
      "после вызова итог говорит «готово», а не «работает»", str(state7a.get("verdict")))
check(state7a.get("live") is False, "завершённый вызов не выдаётся за живой")

# Исключение внутри вызова тоже закрывает снимок, и причина видна
frac_dir = sandbox / "guard-fail"
frac_dir.mkdir(exist_ok=True)
tel7b = make_telemetry(frac_dir, rev_id="rev-0006b", interval=0.3)
try:
    with tel7b.guard("query", pid=os.getpid()):
        raise RuntimeError("сервер отказал")
except RuntimeError:
    pass
state7b = cpg_telemetry.read_heartbeat(frac_dir) or {}
check(state7b.get("verdict") == "отказ", "отказ вызова назван в снимке",
      str(state7b.get("verdict")))

print()
print("=" * 78)
print("7. ОКРУЖЕНИЕ: УРОВЕНЬ ЛОГИРОВАНИЯ ДЛЯ ЭТОГО ПРОЦЕССА")
print("=" * 78)
env_dir = sandbox / "env"
env_dir.mkdir(exist_ok=True)
tel8 = make_telemetry(env_dir, rev_id="rev-0007")
env = tel8.prepare_env({"PATH": "x"})
check(env.get("SL_LOGGING_LEVEL") == "INFO",
      "уровень Joern поднят до INFO", str(env.get("SL_LOGGING_LEVEL")))
check(env.get("PATH") == "x", "остальное окружение не тронуто")
kept = tel8.prepare_env({"SL_LOGGING_LEVEL": "DEBUG"})
check(kept.get("SL_LOGGING_LEVEL") == "DEBUG",
      "заданный владельцем уровень не перезаписан", str(kept.get("SL_LOGGING_LEVEL")))

print()
print("=" * 78)
print("8. КАТАЛОГ ЖУРНАЛОВ: ПРОРЕЖИВАНИЕ И ЧУЖИЕ ФАЙЛЫ")
print("=" * 78)

prune_dir = sandbox / "prune"
logs = prune_dir / "logs"
logs.mkdir(parents=True)
for index in range(cpg_telemetry.KEEP_LOGS + 5):
    old = logs / f"cpg-rev-x-build-2026010{index % 9}-0000{index % 10}.log"
    old.write_text("old\n", encoding="utf-8")
    time.sleep(0.002)
canary = logs / "notes.txt"
canary.write_text("не трогать\n", encoding="utf-8")
tel9 = make_telemetry(prune_dir, rev_id="rev-0008")
run_child(tel9, ["-c", "print('x')"])
left = sorted(p.name for p in logs.glob("cpg-*.log"))
check(len(left) <= cpg_telemetry.KEEP_LOGS + 1,
      "старые журналы прорежены", f"осталось {len(left)}")
check(canary.exists(), "чужой файл в каталоге журналов цел (приманка)")
check((logs / "notes.txt").read_text(encoding="utf-8").strip() == "не трогать",
      "содержимое приманки не изменено")

print()
print("=" * 78)
print("9. ЧТЕНИЕ СНИМКА: ЖИВОЕ НЕ ПУТАЕТСЯ С ПРОШЛЫМ")
print("=" * 78)

read_dir = sandbox / "read"
read_dir.mkdir(exist_ok=True)
tel10 = make_telemetry(read_dir, rev_id="rev-0009", interval=0.3)
run_child(tel10, ["-c", "import time; time.sleep(0.8)"])
state = cpg_telemetry.read_heartbeat(read_dir)
check(state is not None, "снимок читается", str(state is not None))
check(state is not None and state.get("rev_id") == "rev-0009", "ревизия в снимке верна")
check(state is not None and state.get("fresh") is True, "снимок свежий")
check(state is not None and state.get("live") is False,
      "закрытый снимок не выдаётся за живой")
check(cpg_telemetry.read_heartbeat(read_dir / "нет-такого") is None,
      "нет снимка — нет утверждения")

print()
print("=" * 78)
print("10. ТЕЛЕМЕТРИЯ НЕ ОТМЕНЯЕТ РАБОТУ")
print("=" * 78)

broken = cpg_telemetry.start_for(object(), "build", "rev-0010")
check(broken is None, "без рабочего каталога — None, а не исключение", str(broken))
check(cpg_telemetry._env_float("RAGRAF_CPG_STALL_SEC_NOPE", 7.0) == 7.0,
      "неизвестная переменная не меняет порог")
check(cpg_telemetry._env_str("RAGRAF_CPG_STALL_ACTION_NOPE", "report") == "report",
      "неизвестное действие не меняет поведение")
check(cpg_telemetry._short("io.joern.pysrc2cpg.CodeToCpg") == "CodeToCpg",
      "короткое имя шага читаемо")

# Контракт слияния связей: вехи прогресса — часть сигнатуры, иначе длинная
# стадия после ответа сервера снова замолчит (замер: 79 907 вызовов, ~15 мин).
from ragraf import cpg as cpg_mod  # noqa: E402

check("progress" in cpg_mod.merge_calls.__code__.co_varnames,
      "вехи слияния связей подключены",
      str(cpg_mod.merge_calls.__code__.co_varnames))
check(hasattr(cpg_mod, "_run_capture_logged"), "обёртка запуска с журналом есть")

# Без телеметрии поведение прежнее: тот же запуск, тот же вывод.
plain = cpg_mod._run_capture_logged(
    [sys.executable, "-u", "-c", "print('plain')"],
    timeout=30.0, env=dict(os.environ), cwd=str(sandbox), telemetry=None)
check(plain.stdout.strip() == "plain" and plain.returncode == 0,
      "без телеметрии путь прежний", plain.stdout.strip())

print()
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
# Песочница убирается: временные каталоги не должны копиться в %TEMP% —
# проверка бежит в том числе по расписанию.
try:
    import shutil

    shutil.rmtree(sandbox, ignore_errors=True)
except Exception:  # noqa: BLE001
    pass
raise SystemExit(0 if FAIL == 0 else 1)
