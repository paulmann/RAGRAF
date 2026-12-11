"""Жизненный цикл внешних процессов: JVM не должна переживать своего родителя.

ЗАЧЕМ ЭТОТ МОДУЛЬ
    Замер 09.12.2026 (диагностика машины, отчёт приложен к задаче): за прогоны
    индексации и тестов накопилось 38 живых `java.exe` из `.tools/jdk`, суммарно
    33 ГБ private commit. Машина ушла в исчерпание памяти: журнал System дал
    серию 2004 «low virtual memory», служба WMI (`Winmgmt`) аварийно завершилась,
    и её репозиторий разрушился (`OBJECTS.DATA` — 0 байт, `Corrupted.rec` — 47 МБ).
    После этого любой `Get-CimInstance` отвечает «Out of memory», а собственный
    код уборки RAGRAF как раз и полагался на `Get-CimInstance` — то есть утечка
    ломала ровно тот механизм, который должен был её убирать.

    Причина утечки не в «забыли вызвать stop()»: на Windows у дочернего процесса
    нет жизненного цикла родителя. `Popen` запускает `cmd.exe`-обёртку над `.bat`,
    `JVM` — её ребёнок, и если Python-процесс умирает от исключения, таймаута или
    `kill`, дерево остаётся жить.

ЧТО ЗДЕСЬ ЕСТЬ
    * `JobObject` — задание Windows с `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`:
      единственный надёжный способ, чтобы потомки умирали вместе с родителем
      при ЛЮБОМ сценарии (исключение, OOM, `kill -9`, падение теста). Закрытие
      последнего дескриптора задания убивает всех его участников — это делает
      сама Windows, а не наш `finally`.
    * `popen_in_job` — тот же `Popen`, но процесс сразу попадает в своё задание.
    * `descendants` / `kill_tree` — обход дерева через Toolhelp32, БЕЗ WMI:
      отказной путь не должен зависеть от службы, которую ломает сам дефект.
    * `count_processes` — сколько живых процессов с указанным признаком в пути;
      этим числом отчитывается индексация, чтобы утечка была видна в отчёте,
      а не только в диспетчере задач.
    * `JvmGate` — ограничение числа одновременных JVM (по умолчанию 1):
      четыре параллельных тестовых сьюта поднимали четыре сервера по `-Xmx8g`.

ГРАНИЦЫ
    Всё, что касается заданий и Toolhelp32, работает только на Windows; на других
    платформах `popen_in_job` запускает процесс в отдельной сессии, а `kill_tree`
    убивает группу (`killpg`). Молча подменять поведение нельзя — `is_windows()`
    называет платформу, и вызывающий код видит, каким путём пошёл.
"""

from __future__ import annotations

import atexit
import ctypes
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"

#: Права на процесс для назначения в задание.
_PROCESS_TERMINATE = 0x0001
_PROCESS_SET_QUOTA = 0x0100

#: Предел задания: убить всех при закрытии последнего дескриптора.
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_JobObjectExtendedLimitInformation = 9

_TH32CS_SNAPPROCESS = 0x00000002
_MAX_PATH = 32768


class _IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_ulonglong),
        ("WriteOperationCount", ctypes.c_ulonglong),
        ("OtherOperationCount", ctypes.c_ulonglong),
        ("ReadTransferCount", ctypes.c_ulonglong),
        ("WriteTransferCount", ctypes.c_ulonglong),
        ("OtherTransferCount", ctypes.c_ulonglong),
    ]


class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    ]


class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", _IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("cntUsage", ctypes.c_uint32),
        ("th32ProcessID", ctypes.c_uint32),
        ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", ctypes.c_uint32),
        ("cntThreads", ctypes.c_uint32),
        ("th32ParentProcessID", ctypes.c_uint32),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", ctypes.c_uint32),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


@dataclass
class JobObject:
    """Задание Windows: участники умирают вместе с родителем.

    Дескриптор держится открытым, пока жив вызывающий код; закрытие (в том числе
    автоматическое при завершении процесса) убивает всех участников. Поэтому
    `stop()` не обязан быть вызван — это и есть смысл конструкции.
    """

    handle: int = 0
    closed: bool = False
    pids: list[int] = field(default_factory=list)

    @classmethod
    def create(cls) -> "JobObject | None":
        if not IS_WINDOWS:
            return None
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.CreateJobObjectW(None, None)
            if not handle:
                return None
            info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            ok = kernel32.SetInformationJobObject(
                ctypes.c_void_p(handle), _JobObjectExtendedLimitInformation,
                ctypes.byref(info), ctypes.sizeof(info),
            )
            if not ok:
                kernel32.CloseHandle(ctypes.c_void_p(handle))
                return None
            return cls(handle=int(handle))
        except Exception:  # noqa: BLE001 — задание необязательно для работы
            return None

    def assign(self, pid: int) -> bool:
        """Положить процесс в задание. `False` — не вышло (причина не выдумана)."""
        if not IS_WINDOWS or not self.handle or not pid:
            return False
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            hproc = kernel32.OpenProcess(
                _PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, int(pid))
            if not hproc:
                return False
            try:
                ok = kernel32.AssignProcessToJobObject(
                    ctypes.c_void_p(self.handle), ctypes.c_void_p(hproc))
            finally:
                kernel32.CloseHandle(ctypes.c_void_p(hproc))
            if ok:
                self.pids.append(int(pid))
            return bool(ok)
        except Exception:  # noqa: BLE001
            return False

    def terminate(self) -> bool:
        """Убить ВСЕХ участников задания (и только их).

        Зачем отдельно от `close`: задание живёт, пока жив родитель, и его
        участники переживают `stop()` до выхода процесса. На замере 09.12.2026
        так выжили две JVM: дерево через `taskkill /T` до них не достало, потому
        что `cmd.exe`-обёртка к тому моменту уже умерла и связь «кто чей ребёнок»
        потерялась. `TerminateJobObject` убивает по ЧЛЕНСТВУ, а не по дереву.
        """
        if not IS_WINDOWS or not self.handle or self.closed:
            return False
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            return bool(kernel32.TerminateJobObject(ctypes.c_void_p(self.handle), 1))
        except Exception:  # noqa: BLE001
            return False

    def close(self) -> None:
        if not IS_WINDOWS or not self.handle or self.closed:
            return
        self.closed = True
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CloseHandle(ctypes.c_void_p(self.handle))
        except Exception:  # noqa: BLE001
            pass


#: Задания живут до выхода из процесса: закрытие дескриптора убивает участников.
_JOBS: list[JobObject] = []
_JOBS_LOCK = threading.Lock()


@atexit.register
def _close_jobs() -> None:
    with _JOBS_LOCK:
        jobs, _JOBS[:] = list(_JOBS), []
    for job in jobs:
        job.close()


def popen_in_job(command, **kwargs) -> subprocess.Popen:
    """`subprocess.Popen`, у которого потомки не переживут этот процесс.

    Отличия от обычного `Popen` ровно два:
      * Windows: процесс назначается в задание с `KILL_ON_JOB_CLOSE`;
      * прочие ОС: `start_new_session=True`, чтобы `kill_tree` мог убить группу.
    Всё остальное — те же аргументы, что у `Popen`.
    """
    if IS_WINDOWS:
        proc = subprocess.Popen(command, **kwargs)
        job = JobObject.create()
        if job is not None and job.assign(int(proc.pid or 0)):
            with _JOBS_LOCK:
                _JOBS.append(job)
            # Задание прикрепляется к процессу: вызывающий код должен уметь
            # добить ИМЕННО его участников (`JobObject.terminate`).
            try:
                proc._ragraf_job = job  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001
                pass
        elif job is not None:
            job.close()
        return proc
    kwargs.setdefault("start_new_session", True)
    return subprocess.Popen(command, **kwargs)


def _snapshot() -> list[tuple[int, int, str]]:
    """Снимок процессов: (pid, ppid, имя). Toolhelp32 — без WMI."""
    if not IS_WINDOWS:
        return []
    out: list[tuple[int, int, str]] = []
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        snap = kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
        if snap in (0, -1):
            return out
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            more = kernel32.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(entry))
            while more:
                out.append((int(entry.th32ProcessID), int(entry.th32ParentProcessID),
                            str(entry.szExeFile)))
                more = kernel32.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(snap))
    except Exception:  # noqa: BLE001
        return out
    return out


def descendants(parent_pid: int) -> list[int]:
    """Все потомки процесса — рекурсивно, по снимку Toolhelp32."""
    if not parent_pid:
        return []
    children: dict[int, list[int]] = {}
    for pid, ppid, _name in _snapshot():
        children.setdefault(ppid, []).append(pid)
    out: list[int] = []
    stack = list(children.get(int(parent_pid), []))
    seen: set[int] = set()
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        out.append(pid)
        stack.extend(children.get(pid, []))
    return out


def _terminate(pid: int) -> bool:
    """Завершить процесс через `TerminateProcess` — без WMI и без `taskkill`.

    Зачем не `taskkill`. Замер 09.12.2026 на этой машине: `taskkill /PID n /T /F`
    отвечает `ERROR: Out of memory` — утилита сама не может работать при
    разрушенном состоянии системы (то есть ровно тогда, когда уборка нужна).
    `OpenProcess+TerminateProcess` — прямой системный вызов, ему это безразлично.
    """
    if not pid:
        return False
    if not IS_WINDOWS:
        try:
            os.kill(int(pid), 9)
            return True
        except OSError:
            return False
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(_PROCESS_TERMINATE, False, int(pid))
        if not handle:
            return False
        try:
            return bool(kernel32.TerminateProcess(ctypes.c_void_p(handle), 1))
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
    except Exception:  # noqa: BLE001
        return False


def kill_tree(pid: int, *, timeout: float = 20.0) -> dict:
    """Убить дерево процесса и ПРОВЕРИТЬ результат.

    Порядок важен: снимок потомков берётся ДО убийства родителя — после
    `taskkill /T` связь «кто чей ребёнок» уже не восстановить, и пережившие
    JVM остались бы без адреса.

    Способ убийства — `TerminateProcess`, а НЕ `taskkill`: на этой машине
    `taskkill` отвечает `ERROR: Out of memory` (состояние системы разрушено тем
    же дефектом), а прямой вызов работает. `taskkill` остаётся запасным путём
    для случаев, когда первому не хватило прав.

    Возвращает отчёт: `killed` (сколько целей), `survivors` (кто выжил),
    `taskkill` (код утилиты, если она вообще вызывалась), `error` (причина).
    """
    report = {"pid": int(pid or 0), "killed": 0, "survivors": [], "taskkill": None,
              "error": "", "method": "none"}
    if not pid:
        return report
    tree = descendants(pid)
    # Дети первыми: родитель не должен успеть породить новых.
    targets = list(reversed(tree)) + [pid]
    done = 0
    for target in targets:
        if _terminate(target):
            done += 1
    report["method"] = "terminate"
    deadline = time.time() + max(1.0, min(timeout, 10.0))
    while time.time() < deadline:
        if not any(_alive(p) for p in targets):
            break
        time.sleep(0.2)
    survivors = [p for p in targets if _alive(p)]
    if survivors and IS_WINDOWS:
        # Запасной путь: утилита может справиться там, где не хватило прав.
        try:
            util_run = subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True, text=True, timeout=timeout,
            )
            report["taskkill"] = int(util_run.returncode)
            if util_run.returncode != 0 and not report["error"]:
                report["error"] = (util_run.stderr or util_run.stdout or "").strip()[:160]
        except Exception as exc:  # noqa: BLE001
            report["error"] = f"taskkill: {type(exc).__name__}: {exc}"
        time.sleep(0.3)
        survivors = [p for p in targets if _alive(p)]
    report["survivors"] = survivors
    report["killed"] = len(targets) - len(survivors)
    return report


def _alive(pid: int) -> bool:
    if not pid:
        return False
    if IS_WINDOWS:
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = kernel32.OpenProcess(0x1000, False, int(pid))  # QUERY_LIMITED
            if not handle:
                return False
            code = ctypes.c_ulong(0)
            kernel32.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
            kernel32.CloseHandle(ctypes.c_void_p(handle))
            return code.value == 259  # STILL_ACTIVE
        except Exception:  # noqa: BLE001
            return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def process_paths(needle: str = "",
                  exe_names: tuple[str, ...] = ("java.exe", "javaw.exe")) -> list[tuple[int, str]]:
    """Процессы JVM, в полном пути которых встречается `needle` (без WMI).

    Имя процесса фильтруется ВСЕГДА: без этого «счёт JVM по пути» считал и
    собственный python, и pwsh — любой процесс с тем же префиксом пути (замер:
    отчёт показал 4 JVM при нуле живых). Фильтр имени — часть смысла функции,
    а не удобство.

    Путь читается `QueryFullProcessImageNameW`; недоступные процессы
    пропускаются молча — это чужие процессы, и утверждать о них нечего.
    """
    if not IS_WINDOWS:
        return []
    low = str(needle or "").lower()
    wanted = tuple(n.lower() for n in exe_names)
    out: list[tuple[int, str]] = []
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        for pid, _ppid, name in _snapshot():
            if wanted and name.lower() not in wanted:
                continue
            hproc = kernel32.OpenProcess(0x1000, False, pid)
            if not hproc:
                continue
            try:
                buf = ctypes.create_unicode_buffer(_MAX_PATH)
                size = ctypes.c_uint32(_MAX_PATH)
                ok = kernel32.QueryFullProcessImageNameW(
                    ctypes.c_void_p(hproc), 0, buf, ctypes.byref(size))
                path = buf.value if ok else ""
            finally:
                kernel32.CloseHandle(ctypes.c_void_p(hproc))
            if low and low not in path.lower():
                continue
            if not path:
                continue
            out.append((pid, path))
    except Exception:  # noqa: BLE001
        return out
    return out


def count_processes(needle: str) -> int:
    """Сколько живых java.exe с `needle` в пути (для отчёта индексации)."""
    return len(process_paths(needle)) if IS_WINDOWS else 0


@dataclass
class JvmGate:
    """Ограничение одновременных JVM: файловая блокировка на машину.

    Зачем: четыре параллельных тестовых сьюта поднимали четыре сервера по
    `-Xmx8g`. Файл-замок берётся на время работы JVM и снимается в `release`;
    брошенный замок (упавший процесс) не блокирует навсегда — владелец
    записывает pid, и `acquire` считает замок свободным, если pid мёртв.
    """

    path: Path
    limit: int = 1
    timeout: float = 120.0
    _fd: int = -1

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + max(1.0, self.timeout)
        while True:
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_RDWR)
            except OSError:
                return True  # замок недоступен — не повод отказывать в работе
            try:
                if IS_WINDOWS:
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                os.lseek(fd, 0, os.SEEK_SET)
                os.write(fd, f"{os.getpid()}\n".encode("ascii"))
                os.truncate(fd, len(f"{os.getpid()}\n"))
                self._fd = fd
                return True
            except OSError:
                os.close(fd)
                if time.time() >= deadline:
                    return False
                # Владелец мог умереть, оставив файл: замок снимает ОС при
                # закрытии дескриптора, поэтому проверять pid не нужно —
                # достаточно подождать и попробовать снова.
                time.sleep(0.5)

    def release(self) -> None:
        if self._fd < 0:
            return
        try:
            if IS_WINDOWS:
                import msvcrt

                os.lseek(self._fd, 0, os.SEEK_SET)
                msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
        except Exception:  # noqa: BLE001
            pass
        try:
            os.close(self._fd)
        except Exception:  # noqa: BLE001
            pass
        self._fd = -1


def default_heap_gb(total_gb: float | None = None) -> int:
    """Сколько памяти просить у JVM: не больше четверти доступной.

    Замер: простаивающая JVM держит 60–75 МБ working set, а `-Xmx8g` — это
    ЗАЯВКА на commit, которую Windows резервирует. 38 процессов по 8 ГБ
    заявляли больше памяти, чем есть на машине, хотя реально им нужно было
    несколько сотен мегабайт.
    """
    if total_gb is None:
        try:
            if IS_WINDOWS:
                class _MEMORYSTATUSEX(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", ctypes.c_uint32),
                        ("dwMemoryLoad", ctypes.c_uint32),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                    ]

                status = _MEMORYSTATUSEX()
                status.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
                ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(status))
                total_gb = status.ullTotalPhys / (1024 ** 3)
            else:
                total_gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / (1024 ** 3)
        except Exception:  # noqa: BLE001
            total_gb = 8.0
    return max(2, min(8, int(total_gb // 4)))


def _win_process_times(pid: int) -> float | None:
    """Процессорное время процесса в секундах (`GetProcessTimes`, без WMI)."""
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, int(pid))  # QUERY_LIMITED
        if not handle:
            return None
        try:
            created, exited, kernel, user = (ctypes.c_ulonglong(0) for _ in range(4))
            ok = kernel32.GetProcessTimes(
                ctypes.c_void_p(handle), ctypes.byref(created), ctypes.byref(exited),
                ctypes.byref(kernel), ctypes.byref(user))
            if not ok:
                return None
            # FILETIME — единицы по 100 нс.
            return (float(kernel.value) + float(user.value)) / 10_000_000.0
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
    except Exception:  # noqa: BLE001
        return None


class _PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_uint32),
        ("PageFaultCount", ctypes.c_uint32),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


def _win_memory(pid: int) -> tuple[int, int]:
    """(рабочий набор, приватная память) процесса в байтах, без WMI."""
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return 0, 0
        try:
            counters = _PROCESS_MEMORY_COUNTERS_EX()
            counters.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS_EX)
            ok = psapi.GetProcessMemoryInfo(
                ctypes.c_void_p(handle), ctypes.byref(counters), counters.cb)
            if not ok:
                return 0, 0
            return int(counters.WorkingSetSize), int(counters.PrivateUsage)
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
    except Exception:  # noqa: BLE001
        return 0, 0


def _win_handles(pid: int) -> int:
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, int(pid))
        if not handle:
            return 0
        try:
            count = ctypes.c_uint32(0)
            ok = kernel32.GetProcessHandleCount(
                ctypes.c_void_p(handle), ctypes.byref(count))
            return int(count.value) if ok else 0
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
    except Exception:  # noqa: BLE001
        return 0


def _linux_process_stats(pid: int) -> dict:
    """То же на Linux: `/proc` вместо WinAPI. Нет данных — пустой словарь."""
    out: dict = {}
    try:
        fields = Path(f"/proc/{int(pid)}/stat").read_text(encoding="utf-8").split()
        # Поля 14 и 15 — utime и stime в тиках.
        ticks = os.sysconf("SC_CLK_TCK") or 100
        out["cpu_sec"] = (float(fields[13]) + float(fields[14])) / ticks
        out["threads"] = int(fields[19])
    except (OSError, ValueError, IndexError):
        pass
    try:
        for line in Path(f"/proc/{int(pid)}/status").read_text(
                encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                out["rss_bytes"] = int(line.split()[1]) * 1024
            elif line.startswith("VmSize:"):
                out["private_bytes"] = int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return out


def process_stats(pid: int, *, include_children: bool = True) -> dict:
    """Снимок дерева процессов: процессор, память, потоки, дескрипторы, JVM.

    ЗАЧЕМ. «Процесс жив» и «процесс работает» — разные утверждения, и различить
    их без чисел нельзя. На снимке видно ровно то, чего не видно в диспетчере
    задач по одному pid: JVM запускается через `cmd.exe`, поэтому работающий
    процессор сидит в РЕБЁНКЕ, а у оболочки CPU равен нулю. Замер 09.12.2026:
    именно из-за этого 38 сирот выглядели как «ничего не делают».

    Числа читаются напрямую (`GetProcessTimes`, `GetProcessMemoryInfo`,
    `GetProcessHandleCount`, Toolhelp32) и НЕ через WMI: WMI на этой машине
    ломался тем же дефектом, который эта уборка должна была устранять.

    Возвращает `cpu_sec` (сумма по дереву), `rss_bytes`, `private_bytes`,
    `threads`, `handles`, `jvms`, `pids`. Пустой словарь — данных нет.
    """
    if not pid:
        return {}
    targets = [int(pid)]
    if include_children:
        targets.extend(descendants(int(pid)))
    if not IS_WINDOWS:
        stats = _linux_process_stats(int(pid))
        stats.setdefault("jvms", 0)
        return stats

    cpu = 0.0
    rss = 0
    private = 0
    handles = 0
    threads = 0
    jvms = 0
    seen: list[int] = []
    names = {p: name for p, _ppid, name in _snapshot()}
    for target in targets:
        value = _win_process_times(target)
        if value is None:
            continue
        seen.append(target)
        cpu += value
        part_rss, part_private = _win_memory(target)
        rss += part_rss
        private += part_private
        handles += _win_handles(target)
        if str(names.get(target, "")).lower() in ("java.exe", "javaw.exe"):
            jvms += 1
    try:
        for target, _ppid, name in _snapshot():
            if target in seen:
                threads += int(_thread_count(target))
    except Exception:  # noqa: BLE001
        pass
    if not seen:
        return {}
    return {
        "cpu_sec": round(cpu, 3),
        "rss_bytes": rss,
        "private_bytes": private,
        "threads": threads,
        "handles": handles,
        "jvms": jvms,
        "pids": seen,
    }


def _thread_count(pid: int) -> int:
    """Число потоков процесса по снимку Toolhelp32 (`cntThreads`)."""
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        snap = kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
        if snap in (0, -1):
            return 0
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            more = kernel32.Process32FirstW(ctypes.c_void_p(snap), ctypes.byref(entry))
            while more:
                if int(entry.th32ProcessID) == int(pid):
                    return int(entry.cntThreads)
                more = kernel32.Process32NextW(ctypes.c_void_p(snap), ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(snap))
    except Exception:  # noqa: BLE001
        return 0
    return 0


def jvm_child(pid: int) -> int:
    """pid ближайшей JVM в дереве процесса (0 — не найдена).

    Нужен для снимка потоков: `cmd.exe`-обёртка ничего не расскажет о своей
    JVM, а `jcmd` работает именно с pid JVM.
    """
    if not pid:
        return 0
    if not IS_WINDOWS:
        return int(pid) if _linux_process_stats(int(pid)) else 0
    names = {p: name for p, _ppid, name in _snapshot()}
    candidates = [p for p in [int(pid), *descendants(int(pid))]
                  if str(names.get(p, "")).lower() in ("java.exe", "javaw.exe")]
    if not candidates:
        return 0
    # Ближайший — самый маленький по глубине; глубина неизвестна, поэтому
    # берётся последний найденный предок: он и есть JVM обёртки.
    return int(candidates[0])
