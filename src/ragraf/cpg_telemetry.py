"""Телеметрия стадии CPG: что делает Joern, на каком шаге и жив ли он.

ЗАЧЕМ ЭТОТ МОДУЛЬ
    Стадия CPG — единственная стадия индексации, которая идёт минутами и при
    этом не имеет шага по файлам. Замер на корпусе RAGRAF (11.12.2026,
    `stage_timing` в `graph.sqlite`): полный прогон rev-1830 — 935 с, из них
    стадия CPG около 14 минут, а сумма остальных стадий — 75 с. До этого модуля
    у стадии не было ни журнала, ни признака жизни:

      * `cpg._run_capture` ждёт `communicate(timeout=…)`, то есть молчит всё
        время работы и отдаёт вывод только после выхода процесса;
      * консоль Joern печатает при уровне `WARN` (умолчание в
        `.tools/joern-cli/conf/log4j2.xml`) РОВНО НИЧЕГО — проверено прогоном
        `pysrc2cpg` на `src/ragraf`: 16 строк при `SL_LOGGING_LEVEL=INFO` и
        ноль строк без него;
      * серверный режим отправляет stdout/stderr в `DEVNULL`
        (`joern_server.start`).

    Отсюда измеренный дефект: 15-минутный ЗДОРОВЫЙ прогон неотличим от
    зависания, и его убивают. Ровно это произошло с rev-1837: ревизия создана
    09:37:22, признак живости обновлён 09:37:32, CPG записана 09:38:02, дальше
    тишина; в 11:11:50 следующая индексация закрыла её как брошенную
    (`rev_closed_stale`, idle 5658 с) — и причину восстановить нечем, следов нет.

ЧТО ДЕЛАЕТСЯ
    1. ЖУРНАЛ. stdout и stderr дочернего процесса читаются потоками построчно и
       пишутся в `<index>/.ragraf/cpg/logs/cpg-<rev>-<режим>-<метка>.log` с
       отметкой времени и возрастом строки. Уровень логирования Joern
       поднимается до `INFO` только для ЭТОГО процесса (`SL_LOGGING_LEVEL`), и
       тогда в журнал попадают настоящие шаги: `Start of pass: …`,
       `Pass … completed in N ms`, `closing graph: writing to storage`.
    2. ДЫХАНИЕ. Каждые несколько секунд снимается снимок дерева процессов:
       процессорное время (сумма по дереву), рабочий набор, приватная память,
       потоки, дескрипторы, число процессов JVM. Снимок пишется в
       `<index>/.ragraf/cpg/cpg-heartbeat.json` и короткой строкой `[hb]` в
       журнал. Признак живости ревизии и замка обновляется тем же снимком:
       стадия длиной в час больше не выглядит брошенной.
    3. ЗАВИСАНИЕ. Если процессор не растёт И нового вывода нет дольше порога,
       это называется `[stall]` с числами, а не молчанием. С JVM снимается
       снимок потоков (`jcmd Thread.print`) и кучи (`GC.heap_info`) — он и есть
       ответ на вопрос «чем занят процесс». По умолчанию прогон НЕ убивается:
       сборка мусора и запись большого графа тоже дают паузы, и убийство по
       догадке стоило бы дороже ожидания. `RAGRAF_CPG_STALL_ACTION=kill`
       превращает признак в отказ дерева — тогда прогон честно деградирует до
       разбора деревом вместо двух часов слепого ожидания.

ГРАНИЦЫ
    * Телеметрия не имеет права отменять сборку: любая её ошибка гасится, и
      вызывающий код получает `None` (работает прежний путь).
    * Снимок потоков — диагностика, а не управление: он ничего не делает с JVM.
    * Журналы лежат внутри `.ragraf`, то есть вне корпуса и вне `corpus_hash`.
    * Значения секретов сюда не попадают: в командной строке Joern их нет, а
      ключи корпуса в телеметрию не передаются.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: Сколько строк вывода держать в памяти для итогового дайджеста.
KEEP_LINES = 4000
#: Сколько журналов CPG хранить (по всем режимам). Старые удаляются.
KEEP_LOGS = 40
#: Порог «процесс не работает» по умолчанию, секунды. Перекрывается
#: `RAGRAF_CPG_STALL_SEC`.
STALL_SEC_DEFAULT = 300.0
#: Что делать при зависании: `report` (умолчание) или `kill`.
STALL_ACTION_DEFAULT = "report"

#: Разбор вывода Joern. Шаблоны проверены прогоном `pysrc2cpg` на `src/ragraf`
#: (11.12.2026): при `SL_LOGGING_LEVEL=INFO` эти строки есть, при `WARN` — нет.
_STAGE_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"Input directory:\s*(.+)$"), "input"),
    (re.compile(r"Output file:\s*(.+)$"), "output"),
    (re.compile(r"Start of pass:\s*(\S+)"), "pass-start"),
    (re.compile(r"Pass (\S+) completed in (\d+) ms"), "pass-done"),
    (re.compile(r"closing graph: writing to storage"), "write"),
    (re.compile(r"Writing .* to (?:storage|file)"), "write"),
)

#: Причины отказа JVM. Проверяются ДО требования «INFO» в строке: падение
#: приходит в stderr без уровня логирования (`java.lang.OutOfMemoryError: …`),
#: и без этого правила отказ не попадал в журнал, как бы его ни искали.
_FAILURE_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?:OutOfMemoryError|ExceptionInInitializerError|StackOverflowError)"),
     "error"),
    (re.compile(r"Exception in thread"), "error"),
)

_SHORT_PASS = re.compile(r"\.([A-Za-z0-9_]+)$")


def _short(name: str) -> str:
    """Короткое имя стадии Joern: `io.joern.pysrc2cpg.CodeToCpg` → `CodeToCpg`."""
    match = _SHORT_PASS.search(str(name or ""))
    return match.group(1) if match else str(name or "")


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return max(1.0, float(str(raw).strip()))
    except ValueError:
        return default


def _env_str(name: str, default: str) -> str:
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return default
    value = str(raw).strip().lower()
    return value if value in ("report", "kill") else default


def _mb(value: float | int | None) -> float:
    try:
        return round(float(value or 0) / 1_048_576, 1)
    except (TypeError, ValueError):
        return 0.0


@dataclass
class Hooks:
    """Крючки индексатора: признак живости и живая строка прогресса.

    Оба необязательны и оба вызываются из снимающего потока, поэтому любая их
    ошибка гасится: телеметрия не имеет права ронять прогон.
    """

    alive: Callable[[], None] | None = None
    progress: Callable[[str], None] | None = None


@dataclass
class Outcome:
    """Итог запуска процесса: тот же набор полей, что у `_run_capture`."""

    returncode: int = 0
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    note: str = ""


@dataclass
class CpgTelemetry:
    """Журнал, снимки и признак зависания одной операции CPG."""

    workdir: Path
    rev_id: str
    mode: str
    cmd: str = ""
    heap: str = ""
    jcmd: Path | None = None
    hooks: Hooks = field(default_factory=Hooks)
    interval: float = 5.0
    stall_seconds: float = STALL_SEC_DEFAULT
    stall_action: str = STALL_ACTION_DEFAULT
    level: str = "INFO"

    _log_path: Path | None = None
    _log: Any = None
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _out: list[str] = field(default_factory=list)
    _err: list[str] = field(default_factory=list)
    _readers: list[threading.Thread] = field(default_factory=list)
    _stop: threading.Event = field(default_factory=threading.Event)
    _sampler: threading.Thread | None = None
    _pid: int = 0
    _started: float = 0.0
    _stage: str = "запуск"
    _passes_done: int = 0
    _passes_total: int = 0
    _last_output: float = 0.0
    _cpu_prev: float = 0.0
    _cpu_prev_at: float = 0.0
    _cpu_total: float = 0.0
    _rss_peak: float = 0.0
    _stalls: int = 0
    _stalled_for: float = 0.0
    _dump_done: bool = False
    _kill_reason: str = ""
    _timeline: list[dict] = field(default_factory=list)
    _last_hb_note: float = 0.0
    #: Очередь снимков для крючков. Крючки индексатора трогают sqlite-соединение
    #: ревизий, а оно привязано к создавшему его потоку: в потоке снимающего
    #: устройства такой вызов молча упал бы. Поэтому снимающий поток только
    #: складывает снимок, а крючки вызывает ГЛАВНЫЙ поток (слив в `run`), пока
    #: ждёт процесса.
    _pending: list[dict] = field(default_factory=list)
    #: Последний снимок дерева процессов — для итоговой записи.
    _last_stats: dict = field(default_factory=dict)

    # --- жизненный цикл ---------------------------------------------------

    def start(self) -> CpgTelemetry:
        """Открыть журнал и записать шапку. Ошибки не выходят наружу."""
        self._started = time.monotonic()
        self._last_output = self._started
        try:
            log_dir = Path(self.workdir) / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            self._prune_logs(log_dir)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            self._log_path = log_dir / f"cpg-{self.rev_id}-{self.mode}-{stamp}.log"
            self._log = open(self._log_path, "w", encoding="utf-8", newline="\n")
        except OSError:
            self._log = None
        self._write(
            f"=== CPG {self.mode} {self.rev_id} pid={os.getpid()} "
            f"start={time.strftime('%Y-%m-%dT%H:%M:%S%z')}"
        )
        self._write(f"    команда: {self.cmd or '(не задана)'}")
        self._write(
            f"    лимит JVM: {self.heap or 'по умолчанию'}; "
            f"интервал снимков {self.interval:g} с; порог зависания "
            f"{self.stall_seconds:.0f} с; действие {self.stall_action}; "
            f"уровень логирования Joern {self.level}"
        )
        return self

    def prepare_env(self, env: dict[str, str]) -> dict[str, str]:
        """Поднять уровень логирования Joern ДЛЯ ЭТОГО процесса.

        Умолчание в `conf/log4j2.xml` — `WARN`, то есть в нормальной работе
        Joern не печатает ничего, и «молчание» нельзя отличить от зависания.
        `SL_LOGGING_LEVEL=INFO` даёт строки шагов (`Start of pass`, `Pass …
        completed in N ms`) — проверено прогоном. Чужое значение не
        перезаписывается: если владелец задал уровень сам, он и действует.
        """
        try:
            out = dict(env)
            if not str(out.get("SL_LOGGING_LEVEL") or "").strip():
                out["SL_LOGGING_LEVEL"] = self.level
            return out
        except Exception:  # noqa: BLE001
            return env

    # --- запуск процесса --------------------------------------------------

    def run(self, proc, *, timeout: float) -> Outcome:
        """Дождаться процесса, ведя журнал и снимая снимки.

        Отличие от `communicate()`: вывод читается ПОТОКАМИ, поэтому он
        попадает в журнал по мере появления, а не после выхода. Ожидание идёт
        опросом, и на нём же проверяются таймаут и признак зависания.
        """
        out = Outcome()
        try:
            self._attach(proc)
            deadline = time.monotonic() + float(timeout or 0)
            while proc.poll() is None:
                if timeout and time.monotonic() > deadline:
                    self._kill(proc, f"таймаут {timeout:.0f} с")
                    break
                if self._kill_reason:
                    self._kill(proc, self._kill_reason)
                    break
                self._flush_hooks()
                time.sleep(0.2)
            self._flush_hooks()
            # Потокам нужно время на EOF после выхода процесса.
            for thread in self._readers:
                thread.join(timeout=5.0)
            out.returncode = int(proc.returncode if proc.returncode is not None
                                 else (-1 if self._kill_reason else 0))
            out.timed_out = bool(self._kill_reason) or bool(timeout and
                                                            time.monotonic() > deadline)
        except Exception as exc:  # noqa: BLE001 — телеметрия не отменяет сборку
            self._write(f"[warn] телеметрия отказала: {type(exc).__name__}: {exc}")
        finally:
            self._stop_sampler()
            with self._lock:
                out.stdout = "".join(self._out)
                out.stderr = "".join(self._err)
            out.note = self._finish_note(out)
        return out

    @contextmanager
    def guard(self, label: str, *, pid: int | None = None):
        """Следить за БЛОКИРУЮЩИМ вызовом (серверный режим), снять стек при простое.

        Сервер отвечает одним HTTP-ответом, поэтому «идёт запрос» и «сервер
        повис» снаружи выглядят одинаково. Сторож печатает в журнал рост
        времени ожидания, а на пороге зависания снимает снимок потоков JVM.
        """
        stop = threading.Event()
        thread = threading.Thread(
            target=self._guard_watch,
            args=(label, pid, stop),
            name="ragraf-cpg-guard",
            daemon=True,
        )
        started = time.monotonic()
        # Сторож называет себя шагом: у сервера нет вывода, и бес записи
        # прогресс вечно показывал бы «запуск», даже пока идёт запрос.
        self._stage = f"вызов: {label}"
        self._timeline.append({"sec": round(started - self._started, 1),
                               "stage": self._stage})
        self._write(f"[call] {label}: начало")
        thread.start()
        failed = False
        try:
            yield self
        except BaseException:
            failed = True
            raise
        finally:
            stop.set()
            thread.join(timeout=2.0)
            self._write(f"[call] {label}: конец через {time.monotonic() - started:.1f} с")
            # У одиночного вызова нет `run()`, поэтому итоговый снимок пишет сам
            # сторож. Иначе последний снимок навсегда остаётся со вердиктом
            # «работает» и читается как текущее состояние (замер 11.12.2026).
            if self._sampler is None:
                self._write_final(Outcome(returncode=(-1 if failed else 0)))

    # --- итог -------------------------------------------------------------

    def summary(self) -> dict:
        """Сводка для отчёта индексации и `CpgResult.stages`."""
        return {
            "mode": self.mode,
            "rev_id": self.rev_id,
            "log": str(self._log_path) if self._log_path else "",
            "stage": self._stage,
            "passes_done": self._passes_done,
            "passes_total": self._passes_total,
            "elapsed_sec": round(time.monotonic() - self._started, 1),
            "cpu_sec": round(self._cpu_total, 1),
            "rss_peak_mb": round(self._rss_peak, 1),
            "stalls": self._stalls,
            "stalled_sec": round(self._stalled_for, 1),
            "timeline": list(self._timeline),
        }

    # --- внутреннее: журнал и снимки --------------------------------------

    def _write(self, text: str) -> None:
        if not self._log:
            return
        try:
            elapsed = time.monotonic() - self._started
            self._log.write(f"{time.strftime('%H:%M:%S')} +{elapsed:7.1f}s  {text}\n")
            self._log.flush()
        except Exception:  # noqa: BLE001
            pass

    def _prune_logs(self, log_dir: Path) -> None:
        """Оставить последние `KEEP_LOGS` журналов: каталог не должен расти вечно."""
        try:
            files = sorted(
                (p for p in log_dir.glob("cpg-*.log") if p.is_file()),
                key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return
        for old in files[KEEP_LOGS:]:
            try:
                old.unlink()
            except OSError:
                pass

    def _attach(self, proc) -> None:
        """Поднять читателей вывода и снимающий поток."""
        for stream, name in ((proc.stdout, "out"), (proc.stderr, "err")):
            if stream is None:
                continue
            thread = threading.Thread(
                target=self._reader, args=(stream, name),
                name=f"ragraf-cpg-{name}", daemon=True)
            thread.start()
            self._readers.append(thread)
        self._sampler = threading.Thread(
            target=self._sample_loop,
            args=(lambda: self._pid_of(proc),),
            name="ragraf-cpg-sampler", daemon=True)
        self._sampler.start()
        # Первый снимок — СРАЗУ, а не через интервал. Иначе короткая операция
        # (экспорт маленького графа — секунда) осталась бы с нулями в отчёте,
        # и вопрос «сколько стоила стадия» снова был бы без числа.
        self._pid = self._pid_of(proc)
        if self._pid:
            timer = threading.Timer(0.2, self._first_sample)
            timer.daemon = True
            timer.start()

    def _first_sample(self) -> None:
        """Первый снимок в отдельном таймере: не тормозит запуск процесса."""
        try:
            self._sample(self._pid)
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _pid_of(proc) -> int:
        try:
            return int(proc.pid or 0)
        except Exception:  # noqa: BLE001
            return 0

    def _reader(self, stream, name: str) -> None:
        try:
            for line in stream:
                self._on_line(name, line)
        except Exception:  # noqa: BLE001 — закрытый поток это не отказ
            pass

    def _on_line(self, name: str, line: str) -> None:
        text = str(line)
        with self._lock:
            bucket = self._out if name == "out" else self._err
            bucket.append(text)
            if len(bucket) > KEEP_LINES:
                del bucket[: len(bucket) - KEEP_LINES]
        stripped = text.rstrip()
        if not stripped:
            return
        self._last_output = time.monotonic()
        kind = self._classify(stripped)
        if kind:
            self._stage = kind
            self._timeline.append({
                "sec": round(time.monotonic() - self._started, 1),
                "stage": kind,
            })
        self._write(f"[{name}] {stripped[:400]}")

    def _classify(self, line: str) -> str | None:
        """Назвать шаг по строке вывода Joern (шаблоны проверены прогоном)."""
        for pattern, _kind in _FAILURE_RULES:
            if pattern.search(line):
                return f"ошибка: {line.strip()[:160]}"
        if "INFO" not in line and "WARN" not in line and "ERROR" not in line:
            return None
        for pattern, kind in _STAGE_RULES:
            match = pattern.search(line)
            if not match:
                continue
            if kind == "pass-start":
                self._passes_total += 1
                return f"pass: {_short(match.group(1))}"
            if kind == "pass-done":
                self._passes_done += 1
                return f"pass готов: {_short(match.group(1))} ({match.group(2)} мс)"
            if kind == "input":
                return f"вход: {match.group(1).strip()[:120]}"
            if kind == "output":
                return f"выход: {match.group(1).strip()[:120]}"
            if kind == "write":
                return "запись графа"
        return None

    def _sample_loop(self, pid_getter: Callable[[], int]) -> None:
        while not self._stop.wait(self.interval):
            try:
                self._sample(pid_getter())
            except Exception:  # noqa: BLE001
                pass

    def _guard_watch(self, label: str, pid: int | None, stop: threading.Event) -> None:
        """Сторож блокирующего вызова: рост ожидания, затем снимок потоков."""
        while not stop.wait(self.interval):
            try:
                self._sample(int(pid or 0), label=label, output_quiet=True)
                # Здесь главный поток занят блокирующим вызовом (HTTP), поэтому
                # слив идёт из этого потока. Крючок живости в этом режиме
                # ограничен файловой отметкой: sqlite ревизий не потокобезопасен.
                self._flush_hooks()
            except Exception:  # noqa: BLE001
                pass

    def _sample(self, pid: int, *, label: str = "", output_quiet: bool = False) -> None:
        """Один снимок: числа процесса, признак жизни, при простое — снимок JVM."""
        from . import proc_lifecycle

        stats = proc_lifecycle.process_stats(pid, include_children=True) if pid else {}
        now = time.monotonic()
        # Снимок живого процесса хранится для итоговой записи. Сэмпл, снятый
        # после выхода процесса (гонка между `proc.poll()` и остановкой
        # снимающего потока), видит «хвост»: дескрипторов нет, потоков нет.
        # Такой снимок не должен затирать последние живые числа: иначе итог
        # сообщает 0 дескрипторов и 0 потоков у процесса, который только что
        # честно работал (замер 29.12.2026: test_cpg_telemetry.py, «дескрипторы
        # посчитаны 0»). Живой процесс всегда имеет хотя бы один поток.
        if int(stats.get("threads") or 0) > 0:
            self._last_stats = dict(stats)
        cpu = float(stats.get("cpu_sec") or 0.0)
        cpu_delta = max(0.0, cpu - self._cpu_prev) if self._cpu_prev_at else 0.0
        span = (now - self._cpu_prev_at) if self._cpu_prev_at else 0.0
        self._cpu_prev, self._cpu_prev_at = cpu, now
        self._cpu_total = max(self._cpu_total, cpu)
        rss_mb = _mb(stats.get("rss_mb", stats.get("rss_bytes")))
        self._rss_peak = max(self._rss_peak, rss_mb)
        quiet = (now - self._last_output) if not output_quiet else (now - self._started)

        busy = cpu_delta >= 0.5
        if not busy and quiet >= self.stall_seconds:
            self._stalls += 1
            self._stalled_for = max(self._stalled_for, quiet)
            self._stall_report(pid, stats, quiet)
            if self.stall_action == "kill" and not self._kill_reason:
                self._kill_reason = (
                    f"нет роста CPU и вывода {quiet:.0f} с "
                    f"(порог {self.stall_seconds:.0f} с, RAGRAF_CPG_STALL_ACTION=kill)")

        self._heartbeat(pid, stats, cpu_delta, span, rss_mb, quiet, label)

    def _heartbeat(self, pid: int, stats: dict, cpu_delta: float, span: float,
                   rss_mb: float, quiet: float, label: str) -> None:
        """Снимок для человека и для `status`: файл + короткая строка в журнале."""
        verdict = "работает" if cpu_delta >= 0.5 else ("тихо" if quiet < self.stall_seconds
                                                      else "зависло")
        payload = {
            "rev_id": self.rev_id,
            "mode": self.mode,
            "label": label,
            "pid": pid,
            "elapsed_sec": round(time.monotonic() - self._started, 1),
            "stage": self._stage,
            "passes_done": self._passes_done,
            "passes_total": self._passes_total,
            "quiet_sec": round(quiet, 1),
            "cpu_sec": round(self._cpu_total, 1),
            "cpu_delta_sec": round(cpu_delta, 2),
            "cpu_span_sec": round(span, 1),
            "rss_mb": rss_mb,
            "rss_peak_mb": round(self._rss_peak, 1),
            "threads": int(stats.get("threads") or 0),
            "handles": int(stats.get("handles") or 0),
            "jvms": int(stats.get("jvms") or 0),
            "stalls": self._stalls,
            "verdict": verdict,
            "live": True,
            "log": str(self._log_path) if self._log_path else "",
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }
        self._write_heartbeat(payload)
        # Строка в журнал — раз в минуту, а не каждый снимок: иначе журнал
        # состоял бы из одного дыхания.
        if time.monotonic() - self._last_hb_note >= 60.0:
            self._last_hb_note = time.monotonic()
            self._write(
                f"[hb] {payload['elapsed_sec']:6.1f} с · {verdict} · "
                f"{self._stage} · CPU +{cpu_delta:.1f} с/{span:.0f} с · "
                f"RSS {rss_mb:.0f} МБ · потоков {payload['threads']} · "
                f"JVM {payload['jvms']} · вывод {quiet:.0f} с назад"
            )
        # Прогресс и признак живости: кладутся в очередь — вызовет главный поток.
        with self._lock:
            self._pending.append(payload)
            if len(self._pending) > 4:
                del self._pending[: len(self._pending) - 4]

    def _flush_hooks(self) -> None:
        """Вызвать крючки по последнему снимку (безопасно для sqlite)."""
        with self._lock:
            if not self._pending:
                return
            payload = self._pending[-1]
            self._pending.clear()
        self._call_hook(self.hooks.progress, self._progress_text(payload))
        self._call_hook(self.hooks.alive, None)

    def _progress_text(self, payload: dict) -> str:
        line = (
            f"{self.mode}: {self._stage}; прошло {int(payload['elapsed_sec'])} с; "
            f"CPU {payload['cpu_sec']:.0f} с; RSS {payload['rss_mb']:.0f} МБ; "
            f"вывод {payload['quiet_sec']:.0f} с назад"
        )
        if self._stalls:
            line += f"; ПРИЗНАК ЗАВИСАНИЯ {payload['quiet_sec']:.0f} с — снимок в журнале"
        return line

    @staticmethod
    def _call_hook(hook: Callable[..., None] | None, value) -> None:
        if hook is None:
            return
        try:
            hook() if value is None else hook(value)
        except Exception:  # noqa: BLE001 — крючок не имеет права ронять сборку
            pass

    def _write_heartbeat(self, payload: dict) -> None:
        try:
            path = Path(self.workdir) / "cpg-heartbeat.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8", newline="\n")
            os.replace(tmp, path)
        except OSError:
            pass

    def _write_final(self, out: Outcome) -> None:
        """Итоговый снимок: вердикт `готово` / `остановлено`, без признака живости."""
        verdict = "остановлено" if out.timed_out else (
            "готово" if out.returncode == 0 else "отказ")
        payload = {
            "rev_id": self.rev_id,
            "mode": self.mode,
            "pid": os.getpid(),
            "elapsed_sec": round(time.monotonic() - self._started, 1),
            "stage": self._stage,
            "passes_done": self._passes_done,
            "passes_total": self._passes_total,
            "cpu_sec": round(self._cpu_total, 1),
            "rss_peak_mb": round(self._rss_peak, 1),
            "rss_mb": _mb(self._last_stats.get("rss_bytes")),
            "threads": int(self._last_stats.get("threads") or 0),
            "handles": int(self._last_stats.get("handles") or 0),
            "jvms": int(self._last_stats.get("jvms") or 0),
            "stalls": self._stalls,
            "verdict": verdict,
            "returncode": out.returncode,
            "live": False,
            "log": str(self._log_path) if self._log_path else "",
            "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }
        self._write_heartbeat(payload)

    def _stall_report(self, pid: int, stats: dict, quiet: float) -> None:
        """Назвать зависание числами и снять снимок JVM (один раз за операцию)."""
        self._write(
            f"[stall] {quiet:.0f} с без роста CPU и нового вывода; "
            f"CPU {self._cpu_total:.1f} с, RSS {_mb(stats.get('rss_bytes')):.0f} МБ, "
            f"потоков {stats.get('threads') or 0}, JVM {stats.get('jvms') or 0}"
        )
        if self._dump_done:
            return
        self._dump_done = True
        dump = self._thread_dump(pid)
        if dump:
            self._write(f"[stall] снимок потоков JVM: {dump}")

    def _thread_dump(self, pid: int) -> str | None:
        """`jcmd Thread.print` + `GC.heap_info` с ближайшей JVM дерева.

        Зачем: «процесс жив, но ничего не делает» отвечает только стек потоков —
        по нему видно, ждёт ли JVM ответа по HTTP, держит ли блокировку базы или
        стоит в сборке мусора. Без снимка причина остаётся догадкой.
        """
        from . import proc_lifecycle

        java_pid = proc_lifecycle.jvm_child(pid)
        if not java_pid or self.jcmd is None or not Path(self.jcmd).exists():
            self._write("[stall] снимок потоков недоступен: JVM или jcmd не найдены")
            return None
        out_path = None
        if self._log_path is not None:
            out_path = self._log_path.with_suffix(".threads.txt")
        chunks: list[str] = []
        for args in (["Thread.print", "-l"], ["GC.heap_info"]):
            try:
                import subprocess

                done = subprocess.run(
                    [str(self.jcmd), str(java_pid), *args],
                    capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=60,
                )
                chunks.append(f"$ jcmd {java_pid} {' '.join(args)}\n"
                              f"{done.stdout or ''}{done.stderr or ''}")
            except Exception as exc:  # noqa: BLE001
                chunks.append(f"$ jcmd {java_pid} {' '.join(args)} — "
                              f"{type(exc).__name__}: {exc}")
        text = "\n".join(chunks)
        if out_path is not None:
            try:
                out_path.write_text(text, encoding="utf-8", newline="\n")
                return str(out_path)
            except OSError:
                pass
        return None

    def _kill(self, proc, reason: str) -> None:
        """Убить дерево процесса и записать, что и почему убито."""
        from . import proc_lifecycle

        self._write(f"[kill] {reason}")
        try:
            report = proc_lifecycle.kill_tree(int(proc.pid or 0))
            self._write(
                f"[kill] дерево убито: целей {report.get('killed')}, "
                f"выжили {report.get('survivors')}"
            )
        except Exception as exc:  # noqa: BLE001
            self._write(f"[kill] уборка не удалась: {type(exc).__name__}: {exc}")

    def _stop_sampler(self) -> None:
        self._stop.set()
        if self._sampler is not None:
            self._sampler.join(timeout=2.0)

    def _finish_note(self, out: Outcome) -> str:
        """Короткий итог операции — он идёт в отчёт индексации."""
        elapsed = time.monotonic() - self._started
        parts = [f"{self.mode} {elapsed:.0f} с"]
        if self._passes_total:
            parts.append(f"шагов {self._passes_done}/{self._passes_total}")
        parts.append(f"CPU {self._cpu_total:.0f} с")
        parts.append(f"пик RSS {self._rss_peak:.0f} МБ")
        if self._stalls:
            parts.append(f"ПРИЗНАКИ ЗАВИСАНИЯ: {self._stalls} (до {self._stalled_for:.0f} с простоя)")
        if self._kill_reason:
            parts.append(f"ПРИЧИНА ОСТАНОВКИ: {self._kill_reason}")
        elif out.timed_out:
            parts.append("ОСТАНОВЛЕНО по пределу времени")
        if self._log_path:
            parts.append(f"журнал {self._log_path.name}")
        text = "; ".join(parts)
        self._write(
            f"=== итог: код {out.returncode}; {text}; стадия {self._stage}"
        )
        # Финальный снимок остаётся на месте и говорит «готово» / «остановлено».
        # Переименовывать его нельзя: читатель (`read_heartbeat`) должен видеть
        # итог последней операции, а не пустоту.
        self._write_final(out)
        if self._log is not None:
            try:
                self._log.close()
            except Exception:  # noqa: BLE001
                pass
            self._log = None
        return text


def start_for(runner, mode: str, rev_id: str, **kwargs) -> CpgTelemetry | None:
    """Собрать телеметрию для конкретного запуска Joern.

    Возвращает `None`, если телеметрию собрать не удалось: работа без журнала
    лучше, чем отказ сборки из-за журнала.
    """
    try:
        root = getattr(runner, "workdir", None)
        if not root:
            # Без каталога журнал писать некуда, а создавать `logs/` в текущем
            # каталоге нельзя: это чужое место и грязь в корне проекта.
            return None
        workdir = Path(root)
        hooks = getattr(runner, "hooks", None) or Hooks()
        java = getattr(runner, "java", None)
        jcmd = (Path(java).parent / "jcmd.exe") if java else None
        heap = getattr(runner, "heap", 0)
        cfg = getattr(runner, "cfg", None)
        root = getattr(cfg, "root", "") if cfg is not None else ""
        cmd = kwargs.pop("cmd", "")
        if isinstance(cmd, (list, tuple)):
            cmd = " ".join(str(part) for part in cmd)
        if not cmd:
            cmd = f"режим {mode}; корень {root}"
        return CpgTelemetry(
            workdir=workdir,
            rev_id=rev_id,
            mode=mode,
            cmd=str(cmd),
            heap=f"{heap} ГБ" if heap else "",
            jcmd=jcmd,
            hooks=hooks,
            interval=float(kwargs.pop("interval", 5.0)),
            stall_seconds=_env_float("RAGRAF_CPG_STALL_SEC", STALL_SEC_DEFAULT),
            stall_action=_env_str("RAGRAF_CPG_STALL_ACTION", STALL_ACTION_DEFAULT),
            level=str(kwargs.pop("level", "INFO")),
        ).start()
    except Exception:  # noqa: BLE001
        return None


def read_heartbeat(index_dir: Path) -> dict | None:
    """Прочитать последний снимок CPG (для `status` и панели).

    Возвращает `None`, если снимка нет или он старше суток: цифры вчерашнего
    прогона, выданные за текущие, — тот же дефект, что и молчание.
    """
    for name in ("cpg-heartbeat.json", "cpg-heartbeat.last.json"):
        path = Path(index_dir) / name
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        try:
            age = time.time() - path.stat().st_mtime
        except OSError:
            age = 0.0
        data["age_sec"] = round(age, 1)
        data["fresh"] = age < 86_400
        # «Живой» снимок — только тот, что обновлялся недавно, не закрыт итогом
        # и чей процесс ещё существует. Иначе числа убитого прогона выдавались
        # бы за текущие ещё две минуты.
        live = bool(data.get("live", name == "cpg-heartbeat.json")) and age < 120
        if live:
            from . import proc_lifecycle

            live = proc_lifecycle._alive(int(data.get("pid") or 0))
        data["live"] = bool(live)
        data["source"] = name
        return data
    return None
