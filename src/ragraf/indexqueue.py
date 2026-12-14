"""Очередь индексации: не больше N одновременных прогонов НА МАШИНЕ.

Зачем
    Этап 4 задания 11.12.2026 (§4). Три пути (ensure, сторож, панель) и CLI
    запускают `Indexer.run` независимо, и до этой правки ничто не мешало
    запустить их одновременно: замок корпуса разводит прогоны ОДНОГО корпуса, а
    разные корпуса шли параллельно, деля диск, память и (через CPG) одну JVM.
    Замер задания: три одновременных `ensure` брали ревизии независимо, а сто
    корпусов подняли бы сто JVM.

Как
    Слоты — файловые замки в `catalog/locks/index-slot-<i>.lock`. Замок
    эксклюзивный и снимается ОС при закрытии дескриптора, поэтому упавший
    прогон не блокирует очередь навсегда (как в `JvmGate`). Занятость видна
    снаружи: `status()` читает pid из файлов слотов, не беря их.

Границы
    Очередь НЕ отменяет прогон и не вытесняет чужой: она ждёт свободный слот до
    `timeout` и затем отказывает С ПРИЧИНОЙ (кто держит слоты). Чтение индекса
    очередь не трогает вовсе — читатель не ждёт писателя (инвариант задания).
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path

from .proc_lifecycle import IS_WINDOWS

#: Сколько прогонов разрешено одновременно. Настройка — потому что на слабой
#: машине и два прогона дороги, а на сильной третий не вредит; значение 2 —
#: требование задания, а не догадка.
DEFAULT_SLOTS = 2

#: Сколько ждать свободный слот по умолчанию.
DEFAULT_TIMEOUT_SEC = 300.0


def slots_limit() -> int:
    """Предел одновременных прогонов: `RAGRAF_INDEX_SLOTS`, иначе 2."""
    raw = os.environ.get("RAGRAF_INDEX_SLOTS", "").strip()
    try:
        value = int(raw) if raw else DEFAULT_SLOTS
    except ValueError:
        return DEFAULT_SLOTS
    return max(1, min(16, value))


class IndexQueueBusy(RuntimeError):
    """Свободного слота нет за отведённое время; причина называется вызывающему."""


@dataclass
class _Holder:
    slot: int
    fd: int
    path: Path


def _try_lock(path: Path) -> int | None:
    """Взять эксклюзивный замок файла без ожидания. `None` — занят.

    PID пишется в СОСЕДНИЙ файл `<slot>.pid`, а не в заблокированный байт: на
    Windows прочитать заблокированный байт нельзя (PermissionError), и тогда
    `ragraf locks`/`status` не смогли бы назвать владельца именно тогда, когда
    это нужнее всего. Замок и сведения о владельце — разные файлы.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_CREAT | os.O_RDWR)
    except OSError:
        return None
    try:
        if IS_WINDOWS:
            import msvcrt

            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            Path(str(path) + ".pid").write_text(f"{os.getpid()}\n", encoding="ascii")
        except OSError:
            pass
        return fd
    except OSError:
        try:
            os.close(fd)
        except OSError:
            pass
        return None


def _unlock(holder: _Holder) -> None:
    try:
        try:
            Path(str(holder.path) + ".pid").unlink(missing_ok=True)
        except OSError:
            pass
        if IS_WINDOWS:
            import msvcrt

            os.lseek(holder.fd, 0, os.SEEK_SET)
            msvcrt.locking(holder.fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(holder.fd, fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        os.close(holder.fd)
    except OSError:
        pass


def _holders(catalog=None) -> list[dict]:
    """Кто ДЕРЖИТ слоты сейчас: проверяется сама блокировка, а не файл.

    Файл слота остаётся после прогона (его не удаляют — так же, как `JvmGate`),
    поэтому присутствие файла ещё ничего не значит. Свободный слот проверяется
    пробным захватом с немедленной отдачей.
    """
    from .catalog import Catalog

    catalog = catalog or Catalog()
    out: list[dict] = []
    for index in range(slots_limit()):
        path = catalog.machine_lock_path(f"index-slot-{index}")
        if not path.is_file():
            continue
        probe = _try_lock(path)
        if probe is not None:
            _unlock(_Holder(slot=index, fd=probe, path=path))
            continue
        pid_file = Path(str(path) + ".pid")
        try:
            pid = pid_file.read_text(encoding="ascii", errors="ignore").strip()
        except OSError:
            pid = ""
        out.append({"slot": index, "path": str(path),
                    "pid": int(pid) if pid.isdigit() else None})
    return out


class slot:
    """Контекстный менеджер: занять один слот очереди индексации на машине.

    Пример: `with indexqueue.slot() as held: ...` — `held.index` номер слота,
    `held.waited_ms` ожидание. При исчерпании времени — `IndexQueueBusy` с
    перечнем занятых слотов, а не тихий запуск третьего прогона.
    """

    def __init__(self, *, limit: int | None = None,
                 timeout: float = DEFAULT_TIMEOUT_SEC,
                 owner: str = "", catalog=None) -> None:
        self.limit = int(limit) if limit else slots_limit()
        self.timeout = max(0.0, float(timeout))
        self.owner = owner
        self.catalog = catalog
        self.index = -1
        self.waited_ms = 0.0
        self._holder: _Holder | None = None

    def __enter__(self) -> "slot":
        from .catalog import Catalog

        catalog = self.catalog or Catalog()
        started = time.perf_counter()
        deadline = started + self.timeout
        while True:
            for index in range(self.limit):
                path = catalog.machine_lock_path(f"index-slot-{index}")
                fd = _try_lock(path)
                if fd is not None:
                    self._holder = _Holder(slot=index, fd=fd, path=path)
                    self.index = index
                    self.waited_ms = round((time.perf_counter() - started) * 1000, 1)
                    return self
            if time.perf_counter() >= deadline:
                busy = _holders(catalog)
                detail = ", ".join(f"слот {item['slot']} (pid {item['pid']})" for item in busy)
                raise IndexQueueBusy(
                    f"нет свободного слота очереди индексации за {self.timeout:.0f} с: "
                    f"заняты {detail or 'неизвестно'} при пределе {self.limit}; "
                    "чтение индекса этого ожидания не требует")
            time.sleep(0.2)

    def __exit__(self, exc_type, exc, tb) -> bool:
        if self._holder is not None:
            _unlock(self._holder)
            self._holder = None
        return False


def status(catalog=None) -> dict:
    """Состояние очереди: предел и занятые слоты (без взятия замков)."""
    return {"limit": slots_limit(), "held": _holders(catalog)}
