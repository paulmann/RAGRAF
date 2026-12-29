"""Пул фасадов: фасад принадлежит ПОТОКУ, который его открыл.

Зачем модуль
    Много-корпусный режим (задание 11.12.2026, §3–§4) требует, чтобы один
    процесс обслуживал до ста корпусов. Открытие фасада дёшево (замер: 6–20 мс,
    +13 МБ), но открывать его на каждый запрос всё равно нельзя: у фасада
    набор своих соединений, кэшей и сторожа. Пул держит открытые фасады и
    закрывает те, что давно не спрашивали.

Почему пул ПО ПОТОКАМ, а не общий
    Измерено (§2 задания): передача фасада в другой поток даёт 53 ошибки из 54 —
    `sqlite3` не разрешает пользоваться соединением из чужого потока
    (`src/ragraf/store.py:52`, `check_same_thread` не отключён). Отключать его
    НЕЛЬЗЯ: это снимет защиту и превратит гонку в порчу данных. Поэтому
    «общий пул» на самом деле — словарь на поток (`threading.local`), а выдача
    идёт только тому потоку, который фасад открыл. Другой поток получает СВОЙ
    фасад на тот же корпус: это дороже на 3 МБ и не ломает данные.

Границы
    Пул не решает, какой корпус нужен запросу, и не читает аргументы вызова —
    это делает вызывающий (`mcp_server._corpus_selection`). Пул не индексирует
    и не пересобирает: открытие фасада — чтение.
"""

from __future__ import annotations

import os
import threading
import time
import weakref
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import load as load_config
from .facade import Facade

#: Оценки памяти для потолка пула. Обе — из замеров задания (§2): открытый
#: фасад стоит около 2,9–3 МБ, одна модель эмбеддингов — около 550 МБ и она
#: ОДНА на процесс (этап 0), поэтому считается один раз, а не на фасад.
FACADE_MB = 3.0
MODEL_MB = 550.0

DEFAULT_MAX_PER_THREAD = 8
DEFAULT_TTL_SEC = 300.0
DEFAULT_MAX_MB = 1536


@dataclass
class _Slot:
    """Открытый фасад и время его жизни."""

    facade: Any
    opened_at: float
    used_at: float


class _ThreadStore:
    """Хранилище фасадов одного потока.

    Отдельный класс, а не голый `dict`, потому что `dict` нельзя ослабить
    слабой ссылкой: без этого `stats()` не смог бы увидеть чужие потоки, не
    удерживая их объекты живыми.
    """

    __slots__ = ("slots", "thread_name", "__weakref__")

    def __init__(self) -> None:
        self.slots: dict[str, _Slot] = {}
        self.thread_name = threading.current_thread().name

    def __del__(self) -> None:
        """Поток завершился — его фасады закрываются, а не ждут сборщика.

        Слабая ссылка в пуле означает, что хранилище умирает вместе с потоком;
        без этого закрытия соединения sqlite освобождались бы
        недетерминированно, а на Windows файл индекса оставался бы занятым.
        """
        for slot in list(self.slots.values()):
            try:
                slot.facade.close()
            except Exception:  # noqa: BLE001 — завершение потока не место для отказа
                pass
        self.slots.clear()


class FacadePool:
    """Фасады, принадлежащие потоку-владельцу. Один экземпляр на процесс."""

    def __init__(
        self,
        *,
        max_per_thread: int = DEFAULT_MAX_PER_THREAD,
        ttl_sec: float = DEFAULT_TTL_SEC,
        max_mb: int = DEFAULT_MAX_MB,
        tool: str = "mcp",
        agent: str = "",
        agent_kind: str = "",
        task: str = "",
        token_label: str = "",
        watch: bool = False,
        telemetry: bool = True,
        factory: Callable[[str], Any] | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.max_per_thread = max(1, int(max_per_thread))
        self.ttl_sec = max(1.0, float(ttl_sec))
        self.max_mb = max(64, int(max_mb))
        self.tool = tool
        self.agent = agent
        self.agent_kind = agent_kind
        self.task = task
        self.token_label = token_label
        self.watch = watch
        # Телеметрия каждого фасада пула: для fan-out она выключена (запись в
        # журнал КАЖДОГО корпуса на каждый обход — шум в статистике, а не учёт
        # пользы; полезность обхода считается на корпусе-вызывающем).
        self.telemetry = bool(telemetry)
        # Фабрика подменяема: проверки пула не должны требовать живого корпуса,
        # а боевой путь открывает настоящий фасад.
        self._factory = factory or self._open_facade
        self._clock = clock or time.monotonic
        self._local = threading.local()
        self._lock = threading.Lock()
        # Слабые ссылки на хранилища потоков: `stats()` видит все потоки, но не
        # удерживает их объекты, когда поток завершился.
        self._stores: weakref.WeakValueDictionary[int, _ThreadStore] = (
            weakref.WeakValueDictionary()
        )
        self._opens = 0
        self._closes = 0
        self._evictions = 0
        self._hits = 0

    # ---------------- открытие ----------------

    def _open_facade(self, cfg_path: str) -> Facade:
        cfg = load_config(cfg_path)
        return Facade(
            cfg,
            tool=self.tool,
            agent=self.agent or "unknown",
            agent_kind=self.agent_kind or "unknown",
            task=self.task,
            token_label=self.token_label,
            watch=self.watch,
            telemetry=self.telemetry,
        )

    def _store(self) -> _ThreadStore:
        store = getattr(self._local, "store", None)
        if store is None:
            store = _ThreadStore()
            self._local.store = store
            with self._lock:
                self._stores[threading.get_ident()] = store
        return store

    @staticmethod
    def normalize(cfg_path: str | os.PathLike[str]) -> str:
        """Ключ корпуса: абсолютный путь в одном регистре.

        Windows не различает регистр, а `Path` сохраняет его как пришёл:
        без нормализации один корпус мог бы занять два места в пуле.
        """
        return _normalize_cached(cfg_path)

    def facade(self, cfg_path: str) -> Any:
        """Открыть или взять из пула фасад ЭТОГО потока."""
        key = self.normalize(cfg_path)
        store = self._store()
        slot = store.slots.get(key)
        if slot is not None:
            slot.used_at = self._clock()
            self._hits += 1
            return slot.facade
        # Ленивое прореживание: таймер-демон не нужен, а процесс без запросов
        # должен уметь завершиться.
        self.sweep()
        facade = self._factory(str(cfg_path))
        now = self._clock()
        store.slots[key] = _Slot(facade=facade, opened_at=now, used_at=now)
        self._opens += 1
        self._evict(store, keep=key)
        return facade

    def _estimate_mb(self, store: _ThreadStore) -> float:
        if not store.slots:
            return 0.0
        with self._lock:
            any_open = any(s.slots for s in self._stores.values())
        return len(store.slots) * FACADE_MB + (MODEL_MB if any_open else 0.0)

    def _evict(self, store: _ThreadStore, *, keep: str) -> None:
        """Вытеснить по числу и по оценке памяти; вытесняется самый давний."""
        while True:
            over_count = len(store.slots) > self.max_per_thread
            over_memory = self._estimate_mb(store) > self.max_mb
            if not (over_count or over_memory):
                return
            candidates = [k for k in store.slots if k != keep]
            if not candidates:
                return
            oldest = min(candidates, key=lambda k: store.slots[k].used_at)
            self._close_key(store, oldest, reason="evicted")
            self._evictions += 1

    def _close_key(self, store: _ThreadStore, key: str, *, reason: str) -> None:
        slot = store.slots.pop(key, None)
        if slot is None:
            return
        try:
            slot.facade.close()
        except Exception:  # noqa: BLE001 — закрытие не имеет права ломать вызов
            pass
        self._closes += 1

    def release(self, cfg_path: str) -> None:
        """Закрыть фасад этого корпуса в ТЕКУЩЕМ потоке (если он открыт)."""
        store = self._store()
        self._close_key(store, self.normalize(cfg_path), reason="released")

    # ---------------- прореживание и наблюдение ----------------

    def sweep(self) -> dict:
        """Закрыть просроченные фасады во всех потоках. Возвращает статистику."""
        now = self._clock()
        closed = 0
        checked = 0
        for ident, store in list(self._stores.items()):
            for key in list(store.slots):
                slot = store.slots.get(key)
                if slot is None:
                    continue
                checked += 1
                if now - slot.used_at > self.ttl_sec:
                    # Чужой поток: закрывать его фасад из этого потока нельзя —
                    # соединение принадлежит владельцу. Просроченный чужой фасад
                    # снимет его собственный `sweep`/`release`; здесь только
                    # считаем.
                    if ident != threading.get_ident():
                        continue
                    self._close_key(store, key, reason="ttl")
                    closed += 1
        return {"checked": checked, "closed": closed,
                "threads": len(self._stores), "ttl_sec": self.ttl_sec}

    def stats(self) -> dict:
        """Наблюдаемое состояние пула: что открыто, давно ли, сколько вытеснений."""
        now = self._clock()
        hot: list[dict] = []
        total = 0
        for ident, store in list(self._stores.items()):
            for key, slot in store.slots.items():
                total += 1
                hot.append({
                    "corpus": key,
                    "thread": store.thread_name,
                    "thread_id": ident,
                    "idle_s": round(now - slot.used_at, 1),
                    "open_s": round(now - slot.opened_at, 1),
                })
        hot.sort(key=lambda item: item["idle_s"])
        return {
            "threads": len(self._stores),
            "open": total,
            "hot": hot,
            "opens": self._opens,
            "closes": self._closes,
            "evictions": self._evictions,
            "hits": self._hits,
            "est_mb": round(total * FACADE_MB + (MODEL_MB if total else 0.0), 1),
            "limits": {
                "max_per_thread": self.max_per_thread,
                "ttl_sec": self.ttl_sec,
                "max_mb": self.max_mb,
            },
        }

    def close_all(self) -> None:
        """Закрыть всё, что открыто (остановка сервера)."""
        for store in list(self._stores.values()):
            for key in list(store.slots):
                slot = store.slots.get(key)
                if slot is None:
                    continue
                try:
                    slot.facade.close()
                except Exception:  # noqa: BLE001
                    pass
                store.slots.pop(key, None)
                self._closes += 1


#: Кэш нормализации пути конфигурации: `Path.resolve()` — это `realpath`, на
#: Windows он стоит ~0,2–0,5 мс и вызывался на каждом обращении к пулу.
_NORM_CACHE: dict[str, str] = {}


def _normalize_cached(cfg_path: str | os.PathLike[str]) -> str:
    key = str(cfg_path)
    cached = _NORM_CACHE.get(key)
    if cached is not None:
        return cached
    value = os.path.normcase(str(Path(cfg_path).expanduser().resolve()))
    if len(_NORM_CACHE) >= 1024:
        _NORM_CACHE.clear()
    _NORM_CACHE[key] = value
    return value
