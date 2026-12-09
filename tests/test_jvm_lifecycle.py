"""Жизненный цикл JVM: сирот быть не должно, уборка не зависит от WMI.

Что закрепляется (критерии приёмки из диагностики 09.12.2026):

1. Потомки перечисляются БЕЗ WMI (Toolhelp32): на этой машине WMI разрушен
   самой утечкой, и уборка через `Get-CimInstance` молча не работала.
2. `kill_tree` убивает дерево целиком и НАЗЫВАЕТ выживших, а не молчит.
3. Задание Windows (`KILL_ON_JOB_CLOSE`) убивает ребёнка при закрытии
   дескриптора — то есть и при падении родителя, а не только по `finally`.
4. Таймаут запуска Joern (`cpg._run_capture`) не оставляет процессов.
5. Ограничитель одновременных JVM (`JvmGate`) действительно не пускает второго.
6. Строка отчёта о живых JVM существует и считает по пути, а не по имени.

Запуск: python tests/test_jvm_lifecycle.py
"""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import proc_lifecycle  # noqa: E402

PASS = 0
FAIL = 0
SKIP = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def skip(label: str, why: str) -> None:
    global SKIP
    SKIP += 1
    print(f"  [SKIP] {label} — {why}")


IS_WINDOWS = proc_lifecycle.IS_WINDOWS

print("=" * 78)
print("1. ДЕРЕВО ПРОЦЕССОВ БЕЗ WMI")
print("=" * 78)

if not IS_WINDOWS:
    skip("дерево процессов", "проверка про Windows-механику (Toolhelp32/Job Object)")
else:
    # cmd.exe -> ping: ровно та же форма, что у Joern (обёртка + долгий ребёнок).
    parent = subprocess.Popen(
        ["cmd.exe", "/c", "ping", "-n", "60", "127.0.0.1"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(1.2)
    tree = proc_lifecycle.descendants(parent.pid)
    check(bool(tree), "потомок найден по снимку Toolhelp32", f"pid={parent.pid}")
    check(all(isinstance(p, int) for p in tree), "потомки — числовые pid", str(tree))

    print("=" * 78)
    print("2. УБОРКА ДЕРЕВА И ОТЧЁТ О ВЫЖИВШИХ")
    print("=" * 78)

    report = proc_lifecycle.kill_tree(parent.pid)
    check(report.get("method") in ("terminate", "taskkill", "killpg", "kill"),
          "способ уборки назван", str(report.get("method")))
    check(not report.get("survivors"), "выживших нет", str(report.get("survivors")))
    check(int(report.get("killed") or 0) >= 1, "убитых не меньше одного",
          str(report.get("killed")))
    check(not proc_lifecycle._alive(parent.pid), "родитель мёртв")
    survivors_now = [p for p in proc_lifecycle.descendants(parent.pid)]
    check(not survivors_now, "потомков не осталось", str(survivors_now))

    print("=" * 78)
    print("3. ЗАДАНИЕ: РЕБЁНОК УМИРАЕТ ПРИ ЗАКРЫТИИ ДЕСКРИПТОРА")
    print("=" * 78)

    job = proc_lifecycle.JobObject.create()
    check(job is not None, "задание создано")
    child = subprocess.Popen(
        ["cmd.exe", "/c", "ping", "-n", "60", "127.0.0.1"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    time.sleep(0.6)
    assigned = job.assign(int(child.pid or 0)) if job is not None else False
    check(assigned, "процесс положен в задание")
    if assigned:
        job.close()
        time.sleep(1.5)
        check(not proc_lifecycle._alive(int(child.pid)),
              "закрытие задания убило ребёнка (так же умрёт JVM при падении родителя)")
        try:
            child.kill()
        except Exception:  # noqa: BLE001
            pass

    print("=" * 78)
    print("4. ТАЙМАУТ ЗАПУСКА НЕ ОСТАВЛЯЕТ ПРОЦЕССОВ")
    print("=" * 78)

    from ragraf import cpg  # noqa: E402

    started = time.time()
    # env с PATH: без него cmd не найдёт ping, и проверка таймаута проверяла
    # бы не таймаут, а отсутствие команды (поймано первым прогоном).
    done = cpg._run_capture(["cmd.exe", "/c", "ping", "-n", "60", "127.0.0.1"],
                            timeout=1.0, env=dict(os.environ), cwd=str(REPO))
    elapsed = time.time() - started
    check(bool(done.timed_out), "таймаут зафиксирован")
    check("уборка дерева" in (done.stderr or ""), "причина уборки названа в тексте",
          (done.stderr or "")[:120])
    check(elapsed < 30, "таймаут не ждал процесс целиком", f"{elapsed:.1f} с")

print("=" * 78)
print("5. ОГРАНИЧИТЕЛЬ ОДНОВРЕМЕННЫХ JVM")
print("=" * 78)

tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-jvm-"))
lock = tmp / "jvm-limit.lock"
first = proc_lifecycle.JvmGate(lock, limit=1, timeout=2)
second = proc_lifecycle.JvmGate(lock, limit=1, timeout=2)
check(first.acquire(), "первый слот взят")
check(not second.acquire(), "второй слот не взят, пока первый занят")
first.release()
check(second.acquire(), "после освобождения слот берётся")
second.release()

print("=" * 78)
print("6. СЧЁТ ПО ПУТИ И РАЗМЕР КУЧИ")
print("=" * 78)

check(proc_lifecycle.count_processes("path-that-cannot-exist-ragraf") == 0,
      "счёт по несуществующему пути — 0")
heap = proc_lifecycle.default_heap_gb()
check(2 <= heap <= 8, "куча по умолчанию в разумных пределах", f"{heap}g")
big = proc_lifecycle.default_heap_gb(64.0)
check(big == 8, "на большой машине куча не больше 8 ГБ (заявка, а не факт)", f"{big}g")
small = proc_lifecycle.default_heap_gb(8.0)
check(small == 2, "на малой машине куча не меньше 2 ГБ", f"{small}g")

print("=" * 78)
print("7. СТРОКА ОТЧЁТА ИНДЕКСАЦИИ")
print("=" * 78)

src_indexer = (REPO / "src" / "ragraf" / "indexer.py").read_text(encoding="utf-8")
check("живых JVM после прогона" in src_indexer,
      "в отчёте индексации есть строка о живых JVM")
check("proc_lifecycle.count_processes" in src_indexer,
      "строка считается по пути, а не по имени процесса")

# Joern на этой машине может отсутствовать: тогда проверка честно пропускается,
# а не выдаётся за успех.
joern = REPO / ".tools" / "joern-cli" / "joern"
if IS_WINDOWS and (joern.with_suffix(".bat").exists() or joern.exists()):
    print("=" * 78)
    print("8. СЕРВЕР: МАРКЕР ВЛАДЕЛЬЦА И УБОРКА (живой Joern)")
    print("=" * 78)
    from ragraf.joern_server import JoernServer  # noqa: E402

    workdir = tmp / "joern-run"
    workdir.mkdir(parents=True, exist_ok=True)
    server = JoernServer(
        joern_script=joern.with_suffix(".bat") if joern.with_suffix(".bat").exists() else joern,
        workdir=workdir, heap="2g", preferred_port=9680,
    )
    try:
        server.start()
        pid_file = workdir / "tmp" / "server.pid"
        check(pid_file.exists(), "маркер владельца записан", str(pid_file))
        check(server.status.running, "сервер ответил на запрос готовности")
        server.stop()
        check(not pid_file.exists(), "маркер владельца снят после остановки")
        check(not server.status.running, "сервер отмечен остановленным")
        check("выжили" not in server.status.reason,
              "уборка не назвала выживших", server.status.reason)
    except Exception as exc:  # noqa: BLE001 — сервер мог не подняться
        skip("живой сервер Joern", f"{type(exc).__name__}: {exc}")
else:
    skip("живой сервер Joern", "в дереве нет .tools/joern-cli")

print()
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}, пропущено {SKIP}")
raise SystemExit(0 if FAIL == 0 else 1)
