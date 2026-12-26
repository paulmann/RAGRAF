"""Клиент сервера Joern: запросы без запуска JVM на каждый вызов.

Зачем этот модуль
    Замерено на этой машине: индексация запускает Joern дважды, и каждый запуск
    платит **5,53 с** за загрузку классов (чистый старт JVM — всего 64 мс).
    Итого около **11 с накладных расходов на индексацию**. Экспорт готового
    графа занимает 6,03 с, из которых 5,53 с — старт и только 0,50 с — работа.
    То есть 92% времени уходит на запуск, а не на дело.

    У Joern 4.0.99 есть серверный режим — проверено вызовом:
        joern --server --server-host 127.0.0.1 --server-port <порт>
    Сервер поднимается один раз, а запросы к нему занимают **22–38 мс**.
    Сборка графа через сервер (`importCode`) заняла **2,11 с** вместо 5,53 с
    только на старт отдельного процесса.

Как устроено
    Сервер принимает запросы CPGQL по HTTP:
      * POST /query-sync  {"query": "<код>"} → {"success": bool, "stdout": ...}
      * GET  /result/<uuid>                   → результат отложенного запроса

    Клиент поднимает сервер при первом обращении, ждёт готовности и держит
    процесс до остановки. Если сервер недоступен, клиент сообщает об этом,
    и вызывающий код работает по-старому — через отдельные процессы.

Чего этот модуль НЕ делает
    Не экспортирует граф в файлы: команды экспорта в серверном режиме нет,
    это отдельная утилита `joern-export`. Экспорт остаётся отдельным процессом,
    но его результат (перечень узлов и рёбер) можно получить и через сервер
    обычными запросами — это и делается в `cpg.py`.

Безопасность
    Сервер слушает только 127.0.0.1. Авторизация не включена: доступ к порту
    ограничен локальной машиной, а сам сервер не является границей безопасности
    (это указано в его документации). Для доступа с других машин потребуется
    --server-auth-username и --server-auth-password.
"""

from __future__ import annotations

import json
import os
import pathlib
import socket
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from . import proc_lifecycle, util

# Сколько ждать готовности сервера. Загрузка классов Joern занимает секунды,
# а на крупном CPG сервер поднимается дольше.
STARTUP_TIMEOUT_SEC = 180.0
# Таймаут запроса: построение графа на крупном корпусе — минуты.
QUERY_TIMEOUT_SEC = 3600.0


class JoernServerUnavailable(Exception):
    """Сервер Joern не поднялся: вызывающий код должен работать по-старому."""


@dataclass
class ServerStatus:
    """Состояние сервера: показывается в интерфейсе администратора."""

    enabled: bool = False
    running: bool = False
    port: int = 0
    pid: int = 0
    started_seconds: float = 0.0
    queries: int = 0
    last_query_ms: float = 0.0
    reason: str = ""
    reused_across_runs: int = 0
    requests: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "running": self.running,
            "port": self.port,
            "pid": self.pid,
            "started_seconds": round(self.started_seconds, 2),
            "queries": self.queries,
            "last_query_ms": round(self.last_query_ms, 1),
            "reason": self.reason,
            "reused_across_runs": self.reused_across_runs,
            "requests": self.requests,
        }


def _port_free(port: int) -> bool:
    """Свободен ли порт. Проверка ЗАНЯТИЕМ, а не соединением.

    Почему занятием, а не соединением. В первой версии порт проверялся попыткой
    соединиться. На замерах выяснилось, что это НЕДЕТЕРМИНИРОВАННО: при только
    что созданном слушающем сокете соединение иногда проходит, иногда нет, и
    проверка давала разные ответы на одном и том же состоянии. Из-за этого
    выбранный порт мог оказаться занятым.

    Проверка занятием (bind) точна: если сокет привязался, порт свободен.
    Но есть особенность: на Windows сокет, уже привязанный другим процессом,
    может требовать SO_REUSEADDR. Поэтому при отказе привязки порт считается
    занятым — это безопаснее, чем ошибочно свободным.

    Дополнительно проверяется соединением: если привязка удалась, но порт
    кому-то отвечает, он тоже считается занятым (такое бывает с сокетами
    в состоянии TIME_WAIT и с прокси).
    """
    # 1. Попытка занять.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", port))
    except OSError:
        return False
    # 2. Проверка соединением на случай, если порт всё же кому-то отвечает.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        if sock.connect_ex(("127.0.0.1", port)) == 0:
            return False
    return True


def _pick_port(preferred: int = 9500, span: int = 100) -> int:
    """Выбрать свободный порт в заданном диапазоне."""
    for port in range(preferred, preferred + span):
        if _port_free(port):
            return port
    raise JoernServerUnavailable(
        f"нет свободного порта в диапазоне {preferred}..{preferred + span}"
    )


def _machine_gate_path(workdir: pathlib.Path) -> pathlib.Path:
    """Замок JVM: МАШИННЫЙ `catalog/locks/jvm-limit.lock`, иначе — корпусной.

    Машинный путь — общий для всех корпусов, поэтому сто индексаций не
    поднимут сто JVM. Запасной путь остаётся для песочниц без реестра и для
    случая, когда каталог состояния недоступен на запись: отказ там значил бы
    «индексация невозможна вовсе», а это хуже узкого ограничения.
    """
    try:
        from .catalog import Catalog

        path = Catalog().machine_lock_path("jvm-limit")
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    except Exception:  # noqa: BLE001 — замок не имеет права запретить работу
        return workdir / "tmp" / "jvm-limit.lock"


@dataclass
class JoernServer:
    """Управление долгоживущим сервером Joern.

    Один объект — один сервер. Сервер поднимается лениво, при первом запросе,
    и живёт до вызова `stop()`. Это позволяет вызывающему коду не заботиться
    о времени жизни: он просто выполняет запросы.
    """

    joern_script: pathlib.Path
    workdir: pathlib.Path
    # Временный каталог JVM. Задаётся вызывающим кодом (`cpg.joern_tmp`),
    # потому что он обязан быть ASCII в ДЛИННОЙ форме: zstd-jni канонизирует
    # `java.io.tmpdir`, и кириллица в пути даёт `Can't find dependent libraries`.
    tmp_dir: pathlib.Path | None = None
    java_home: pathlib.Path | None = None
    #: `heap=""` — взять из свободной памяти (`proc_lifecycle.default_heap_gb`).
    #:
    #: Прежнее значение по умолчанию было ``8g``. На машине с 61,6 ГБ ОЗУ это
    #: заявка ПОЧТИ НА ВОСЬМУЮ ЧАСТЬ памяти на КАЖДУЮ JVM; при 38 сиротах
    #: (замер 09.12.2026) заявка в разы превысила объём машины и довела её
    #: до исчерпания commit charge, падения WMI и разрушения её репозитория.
    heap: str = ""
    preferred_port: int = 9500
    status: ServerStatus = field(default_factory=ServerStatus)
    _proc: subprocess.Popen | None = None
    _port: int = 0
    _run_tmp: pathlib.Path | None = None
    _pid_file: pathlib.Path | None = None
    _gate: proc_lifecycle.JvmGate | None = None

    def _env(self) -> dict[str, str]:
        """Окружение для запуска: JAVA_HOME обязателен для скрипта Joern."""
        env = dict(os.environ)
        if self.java_home and self.java_home.exists():
            env["JAVA_HOME"] = str(self.java_home)
            env["PATH"] = f"{self.java_home / 'bin'}{os.pathsep}" + env.get("PATH", "")
        # Тот же личный временный каталог, что у построения CPG (см.
        # `cpg.joern_tmp`): zstd-jni распаковывает нативную библиотеку при
        # старте КАЖДОЙ JVM, и общий `%TEMP%` уже отказывал в записи.
        tmpdir = self._run_tmp or self.tmp_dir or (self.workdir / "tmp")
        tmpdir.mkdir(parents=True, exist_ok=True)
        # Короткое имя 8.3: тот же временный каталог, но в форме, которую JVM
        # прочитает. Без этого кириллица в пути даёт
        # `WARNING: java.io.tmpdir directory does not exist` — JVM уходит во
        # временный каталог системы, а тот на этой машине уже отказывал в записи
        # (zstd-jni). См. `util.ascii_path`.
        ascii_tmp = util.ascii_path(tmpdir)
        # Три флага, а не один: JNA и zstd-jni распаковывают нативные
        # библиотеки в СВОИ подкаталоги с ФИКСИРОВАННЫМ именем (`jna-108507`).
        # Общий каталог на все JVM — причина `WinError 5 Access is denied`:
        # одна JVM теребит DLL, которую держит другая, и зависает.
        flag = (f"-Djava.io.tmpdir={ascii_tmp} "
                f"-Djna.tmpdir={ascii_tmp} "
                f"-Dzstd.native.tmpdir={ascii_tmp}")
        existing = env.get("JAVA_TOOL_OPTIONS", "").strip()
        env["JAVA_TOOL_OPTIONS"] = f"{existing} {flag}".strip()
        return env

    def start(self) -> None:
        """Поднять сервер и дождаться готовности."""
        if self._proc is not None and self._proc.poll() is None:
            return
        if not self.joern_script.exists():
            raise JoernServerUnavailable(f"скрипт Joern не найден: {self.joern_script}")

        port = _pick_port(self.preferred_port)
        self._port = port
        # Сторож на старте (5.3 диагностики): добить брошенные JVM этого корпуса
        # и снять брошенный pid-файл. Без этого новый прогон поднимает ЕЩЁ одну
        # JVM рядом с теми, что уже висят.
        self._reap_orphans()
        # Ограничение одновременных JVM (5.5): файловая блокировка на МАШИНУ.
        #
        # Замер и причина (этап 4 задания 11.12.2026, §4): замок лежал в каталоге
        # корпуса (`.ragraf/cpg/tmp/jvm-limit.lock`), поэтому два РАЗНЫХ корпуса
        # его не видели и поднимали две JVM рядом. На много-корпусном режиме это
        # означало «сколько корпусов — столько JVM». Машинный путь —
        # `catalog/locks/jvm-limit.lock`; корпусной остался запасным для
        # песочниц, где реестра нет.
        gate_path = _machine_gate_path(self.workdir)
        self._gate = proc_lifecycle.JvmGate(gate_path, limit=1,
                                            timeout=float(STARTUP_TIMEOUT_SEC))
        if not self._gate.acquire():
            self._gate = None
            raise JoernServerUnavailable(
                "не дождались свободного слота JVM (jvm-limit.lock): "
                "другая индексация уже держит сервер")
        # Уникальный временный каталог на КАЖДЫЙ запуск (5.4): `jna-…` разных
        # JVM больше не пересекаются, и `prune` не борется с живой JVM.
        base_tmp = self.tmp_dir or (self.workdir / "tmp")
        self._run_tmp = base_tmp / f"run-{os.getpid()}-{int(time.time())}"
        self._run_tmp.mkdir(parents=True, exist_ok=True)
        heap = self.heap or f"{proc_lifecycle.default_heap_gb()}g"
        # Форма запуска общая с `cpg.py` (`util.cmd_command`): сервер — тот же
        # `.bat`, и разбор командной строки у него тот же. Замерено 24.10.2026:
        # `&` без пробела разрывал команду, `%` раскрывался в значение
        # переменной. Здесь это отказ с причиной, а не тихая подмена.
        try:
            command = util.cmd_command([
                str(self.joern_script),
                f"-J-Xmx{heap}",
                "--server",
                "--server-host", "127.0.0.1",
                "--server-port", str(port),
            ])
        except util.CmdArgumentError as exc:
            self._release_gate()
            raise JoernServerUnavailable(str(exc)) from exc
        started = time.perf_counter()
        try:
            # `popen_in_job`, а не `Popen`: на Windows процесс попадает в задание
            # с KILL_ON_JOB_CLOSE, и JVM умирает вместе с нами при любом
            # сценарии — исключении, таймауте, `kill -9`, OOM (5.1 диагностики).
            self._proc = proc_lifecycle.popen_in_job(
                command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env=self._env(), cwd=str(self.workdir),
            )
        except Exception as exc:
            self._release_gate()
            raise JoernServerUnavailable(
                f"не удалось запустить сервер: {type(exc).__name__}: {exc}"
            ) from exc
        # Маркер владельца: следующий прогон по нему отличит «наш живой
        # сервер» от «брошенный сирота».
        try:
            self._pid_file = self.workdir / "tmp" / "server.pid"
            self._pid_file.parent.mkdir(parents=True, exist_ok=True)
            self._pid_file.write_text(f"{int(self._proc.pid or 0)}\n", encoding="ascii")
        except Exception:  # noqa: BLE001 — маркер необязателен
            self._pid_file = None

        # Ожидание готовности: сервер обязан ответить на HTTP-запрос.
        deadline = time.time() + STARTUP_TIMEOUT_SEC
        while time.time() < deadline:
            if self._proc.poll() is not None:
                raise JoernServerUnavailable(
                    f"сервер завершился с кодом {self._proc.returncode}"
                )
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/result/00000000-0000-4000-8000-000000000000",
                    method="GET",
                )
                with urllib.request.urlopen(req, timeout=5):
                    pass
                break
            except urllib.error.HTTPError:
                # Любой HTTP-ответ означает, что сервер поднялся.
                break
            except Exception:
                time.sleep(1.0)
        else:
            self.stop()
            raise JoernServerUnavailable(
                f"сервер не ответил за {STARTUP_TIMEOUT_SEC:.0f} с"
            )

        self.status.running = True
        self.status.port = port
        self.status.pid = int(self._proc.pid or 0)
        self.status.started_seconds = time.perf_counter() - started
        self.status.reason = (
            f"сервер поднят за {self.status.started_seconds:.2f} с; "
            f"запросы к нему не платят за загрузку классов"
        )

    def query(self, code: str, timeout: float = QUERY_TIMEOUT_SEC) -> str:
        """Выполнить запрос CPGQL. Возвращает вывод сервера.

        Успех определяется полем `success` в ответе: сервер отвечает кодом 200
        даже на ошибку в запросе, и без проверки этого поля ошибка пройдёт
        незамеченной.
        """
        if not self.status.running:
            self.start()
        payload = json.dumps({"query": code}).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{self._port}/query-sync",
            data=payload, method="POST",
            headers={"Content-Type": "application/json"},
        )
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
        except Exception as exc:
            raise JoernServerUnavailable(
                f"запрос не выполнен: {type(exc).__name__}: {exc}"
            ) from exc
        self.status.queries += 1
        self.status.requests += 1
        self.status.last_query_ms = (time.perf_counter() - started) * 1000

        try:
            result = json.loads(body)
        except Exception:
            return body
        if not result.get("success"):
            error = str(result.get("err") or result.get("stderr") or "")
            # Ошибка внутри запроса — это не отказ сервера, а ошибка запроса.
            return f"ОШИБКА ЗАПРОСА: {error[:500]}"
        return str(result.get("stdout") or "")

    def stop(self) -> None:
        """Остановить сервер ВМЕСТЕ с деревом процессов и ПРОВЕРИТЬ результат.

        Почему нельзя просто terminate: сервер запускается через cmd.exe,
        и завершение cmd НЕ убивает дочернюю JVM. Замерено: после остановки
        оставался java-процесс на 375 МБ, который продолжал держать порт.
        Это утечка: несколько индексаций — несколько висящих JVM.

        С 09.12.2026 уборка не полагается на WMI (`Get-CimInstance`): на этой
        машине он сломан самой утечкой, и именно из-за этого сироты копились.
        Дерево берётся из Toolhelp32 (`proc_lifecycle.kill_tree`), а результат
        ПРОВЕРЯЕТСЯ: пережившие процессы попадают в `status.reason`, а не теряются.
        """
        proc = self._proc
        self._release_gate()
        if proc is None:
            self._clear_pid_file()
            return
        pid = int(proc.pid or 0)
        # Уборка идёт ДВУМЯ путями, потому что каждого по отдельности мало:
        #   * `kill_tree` — по дереву, пока `cmd.exe`-обёртка ещё жива;
        #   * `TerminateJobObject` — по ЧЛЕНСТВУ в задании, когда дерево уже
        #     распалось (замер 09.12.2026: две JVM пережили именно так).
        report = proc_lifecycle.kill_tree(pid)
        job = getattr(proc, "_ragraf_job", None)
        if job is not None:
            job.terminate()
            job.close()
        try:
            if proc.poll() is None:
                proc.wait(timeout=10)
        except Exception:  # noqa: BLE001 — ожидание не обязано удаться
            pass
        self._proc = None
        self.status.running = False
        if report.get("survivors"):
            self.status.reason = (
                "сервер остановлен, но выжили процессы: "
                + ", ".join(str(p) for p in report["survivors"])
                + (f" (причина: {report['error']})" if report.get("error") else ""))
        elif report.get("error"):
            self.status.reason = f"сервер остановлен; уборка дерева: {report['error']}"
        else:
            self.status.reason = (
                f"сервер остановлен ({report.get('method')}), "
                f"процессов убрано: {report.get('killed', 0)}")
        self._clear_pid_file()

    def _clear_pid_file(self) -> None:
        if self._pid_file is not None:
            try:
                self._pid_file.unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                pass
            self._pid_file = None

    def _release_gate(self) -> None:
        if self._gate is not None:
            self._gate.release()
            self._gate = None

    def _reap_orphans(self) -> None:
        """Добить брошенные JVM ЭТОГО корпуса и снять брошенный pid-файл.

        Признак «наш» — путь процесса внутри `workdir` (там же лежит `.tools/jdk`
        этого проекта) ИЛИ pid из брошенного `server.pid`, который уже мёртв.
        Чужие JVM не трогаются: правило «убивать всё, что похоже на java»
        на общей машине недопустимо.

        Отчёт попадает в `status.reused_across_runs`, чтобы число убранного было
        видно в ответе, а не только в логе.
        """
        removed = 0
        try:
            marker = str(self.workdir)
            for pid, path in proc_lifecycle.process_paths(marker):
                if not path:
                    continue
                report = proc_lifecycle.kill_tree(pid)
                removed += 1 if not report.get("survivors") else 0
        except Exception:  # noqa: BLE001 — уборка не имеет права ронять запуск
            pass
        self.status.reused_across_runs = removed

    def _kill_descendants(self, parent_pid: int) -> None:
        """Завершить дочерние процессы — через Toolhelp32, без WMI и PowerShell.

        Прежняя редакция перечисляла дерево через `powershell.exe` +
        `Get-CimInstance Win32_Process` и при пустом ответе МОЛЧА выходила.
        На этой машине WMI разрушен (`OBJECTS.DATA` — 0 байт), поэтому «пустой
        ответ» стал штатным, и уборка не работала ровно тогда, когда была нужна.
        Теперь отказ уборки попадает в `status.reason`.
        """
        if not parent_pid:
            return
        survivors: list[int] = []
        # `kill_tree`, а не `taskkill` построчно: на этой машине `taskkill`
        # отвечает `ERROR: Out of memory`, а `TerminateProcess` работает.
        report = proc_lifecycle.kill_tree(parent_pid)
        survivors = list(report.get("survivors") or [])
        if survivors:
            self.status.reason += (
                f"; не удалось убить потомков pid={parent_pid}: "
                + ", ".join(str(p) for p in survivors)
                + (f" ({report['error']})" if report.get("error") else ""))

    def __enter__(self) -> JoernServer:
        self.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.stop()
