"""Федеративный поиск по нескольким корпусам: потоки, RRF, бюджет.

Зачем модуль
    Этап 2 задания 11.12.2026 (§4): один запрос по любому набору корпусов, ответ
    по каждому с ЕГО ревизией. Здесь живёт то, чего не может быть в одном
    фасаде: фасад привязан к корпусу и к потоку, а fan-out обслуживает много
    корпусов сразу.

Три правила, которые нельзя нарушить молча
    1. **Ревизия не смешивается.** У каждого хита — `corpus` и `index_rev` его
       корпуса; у конверта fan-out своей ревизии нет, и это названо.
    2. **Никакого молчаливого пропуска.** Корпус, который не ответил, попадает
       в `not_consulted` с причиной (`no_index`, `budget_exhausted`,
       `unknown_corpus`, `error`), а не исчезает из ответа.
    3. **Чтение не пересобирает чужое.** Фасады открываются с `watch=False`:
       `stale` называется, переиндексация — только отдельным `ensure`.

Почему RRF, а не score
    Оценки разных корпусов несравнимы: лексический `bm25` нормирован на
    собственный корпус, векторная близость — на собственный индекс. Складывать
    их значило бы утверждать, что 0,8 в одном проекте и 0,8 в другом — одно и
    то же. Поэтому складываются РАНГИ: `1/(k + rank)`.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

#: Потолок потоков. Замер 11.12.2026 (§2 задания): 8 потоков — оптимум,
#: 12 медленнее (борьба за диск и GIL на разборе ответа).
MAX_WORKERS = 8

#: Постоянная сглаживания RRF. 60 — значение из исходной статьи, взято без
#: подгонки: при 20–30 хитах на корпус разница ниже шума замера.
RRF_K = 60

#: Сколько корпусов принимается за один вызов.
MAX_CORPORA = 100

#: Общий исполнитель fan-out. Один на процесс: потоки те же, и открытые в них
#: фасады переиспользуются — иначе каждый вызов платит открытие корпуса заново
#: (замер: первый поиск 600–1200 мс, повторный — 50–90 мс).
_EXECUTOR = None
_EXECUTOR_LOCK = __import__("threading").Lock()

#: Пул фасадов fan-out: принадлежит потоку, живёт между вызовами.
_POOL = None
_POOL_LOCK = __import__("threading").Lock()


@dataclass
class Target:
    """Корпус, к которому пойдёт запрос."""

    corpus: str
    config: str


def context_members(cfg_path: str | Path, name: str) -> list[str]:
    """Состав именованного набора `contexts` из конфигурации корпуса.

    Одна точка на MCP и fan-out: две копии разошлись бы молча — набор,
    объявленный в конфиге, перестал бы действовать в одном из каналов.
    """
    import yaml

    raw = yaml.safe_load(Path(cfg_path).read_text(encoding="utf-8")) or {}
    contexts = raw.get("contexts") or {}
    if not isinstance(contexts, dict) or name not in contexts:
        known = ", ".join(sorted(contexts)) or "—"
        raise KeyError(f"набор «{name}» не объявлен в {cfg_path}; объявлены: {known}")
    members = contexts[name]
    if isinstance(members, str):
        members = [item.strip() for item in members.split(",") if item.strip()]
    members = [str(item) for item in (members or [])]
    if not members:
        raise KeyError(f"набор «{name}» пуст")
    return members


def resolve(names: list[str]) -> tuple[list[Target], list[dict]]:
    """Имена разработок или пути к конфигам → цели и отказы с причиной."""
    from .catalog import Catalog

    catalog = Catalog()
    targets: list[Target] = []
    refused: list[dict] = []
    seen: set[str] = set()
    for raw in names:
        name = str(raw).strip()
        if not name:
            continue
        candidate = Path(name).expanduser()
        if candidate.is_file() and candidate.suffix.lower() in (".yaml", ".yml"):
            key = str(candidate.resolve())
            if key in seen:
                continue
            seen.add(key)
            targets.append(Target(corpus=candidate.stem, config=str(candidate)))
            continue
        entry = catalog.get(name)
        if entry is None:
            # Регистр в реестре значим («AMD», а не «amd»), но требовать его от
            # агента — ловушка ввода, а не точность. Однозначное совпадение без
            # учёта регистра принимается; неоднозначное — отказ со списком.
            matches = [key for key in catalog.entries()
                       if key.lower() == name.lower()]
            if len(matches) == 1:
                entry = catalog.get(matches[0])
        if entry is None:
            refused.append({"corpus": name, "reason": "unknown_corpus",
                            "detail": "нет в реестре; список даёт ragraf corpora"})
            continue
        if not entry.config:
            refused.append({"corpus": str(entry.category or name), "reason": "no_config",
                            "detail": "запись реестра без конфигурации: `ensure <каталог>`"})
            continue
        if not Path(entry.config).is_file():
            refused.append({"corpus": name, "reason": "no_config",
                            "detail": f"файла {entry.config} нет"})
            continue
        if not str(entry.rev_id or ""):
            # Запись без ревизии — корпус заведён, но индекс не строился.
            # Отказ ДО открытия фасада: открывать нечего, а исключение
            # назвало бы причину хуже (тип вместо состояния).
            refused.append({"corpus": str(entry.category or name), "reason": "no_index",
                            "detail": "корпус заведён в реестре, но индекс не построен: "
                                      "`ensure <каталог>` или `index`"})
            continue
        key = str(Path(entry.config).resolve())
        if key in seen:
            continue
        seen.add(key)
        targets.append(Target(corpus=str(entry.category or name), config=str(entry.config)))
    return targets, refused


def _hits_of(payload: dict) -> list[dict]:
    """Хиты из ответа `op_search`: у поиска `result` — список, а не словарь."""
    result = payload.get("result")
    if isinstance(result, list):
        return [item for item in result if isinstance(item, dict)]
    if isinstance(result, dict):
        return [item for item in (result.get("hits") or []) if isinstance(item, dict)]
    return []


def search(
    *,
    query: str,
    names: list[str] | None = None,
    context: str = "",
    caller_config: str | Path | None = None,
    limit_per_corpus: int = 3,
    workers: int = MAX_WORKERS,
    budget_ms: int = 4000,
    check_stale: bool = True,
    factory: Callable[[str], Any] | None = None,
) -> dict:
    """Обойти корпуса и слить ранги. Возвращает тело ответа (без конверта)."""
    limits: list[str] = [
        "score между корпусами не сравниваются: слияние идёт по рангам (RRF); "
        "порядок внутри корпуса — его собственный",
        "чтение не пересобирает чужой корпус: `stale` называется, "
        "переиндексация — только `ensure`/`index`",
    ]
    requested = [str(item) for item in (names or []) if str(item).strip()]
    if context:
        if not caller_config:
            raise ValueError(
                "набор `context` требует конфигурации корпуса-вызывающего: "
                "передайте caller_config")
        try:
            requested.extend(context_members(caller_config, context))
        except KeyError as exc:
            raise ValueError(str(exc).strip("\"'")) from exc
    if not requested:
        raise ValueError("не названо ни одного корпуса: передайте `corpora` или `context`")
    too_many = requested[MAX_CORPORA:]
    requested = requested[:MAX_CORPORA]
    targets, refused = resolve(requested)
    for item in too_many:
        refused.append({"corpus": str(item), "reason": "too_many",
                        "detail": f"за вызов принимается не больше {MAX_CORPORA} корпусов"})
    if not targets and not refused:
        raise ValueError("после разбора не осталось ни одного корпуса")

    worker_count = max(1, min(int(workers or MAX_WORKERS), MAX_WORKERS, len(targets) or 1))
    deadline = time.monotonic() + max(1, int(budget_ms)) / 1000.0
    started = time.monotonic()

    def worker(target: Target) -> dict:
        opened_at = time.monotonic()
        if opened_at >= deadline:
            return {"corpus": target.corpus, "root": "", "index_rev": "",
                    "capability": "", "stale": None, "elapsed_ms": 0, "hits": [],
                    "error": "", "skipped": "budget_exhausted"}
        facade = None
        own_facade = factory is not None
        try:
            facade = (factory or _pool().facade)(target.config)
            payload = facade.op_search(query, limit=max(1, int(limit_per_corpus)))
            hits = _hits_of(payload)
            rev = str(payload.get("index_rev") or "")
            if not rev:
                try:
                    rev = str(facade.current_rev() or "")
                except Exception:  # noqa: BLE001 — ревизия не обязана быть
                    rev = ""
            found = bool(payload.get("found"))
            error = str(payload.get("error") or "")
            note = ""
            if found is False and "не создан" in error:
                return {"corpus": target.corpus, "root": _root_of(facade), "index_rev": rev,
                        "capability": payload.get("capability") or "", "stale": None,
                        "elapsed_ms": round((time.monotonic() - opened_at) * 1000),
                        "hits": [], "error": error, "skipped": "no_index"}
            if not found and error and ("доказательств" in error or "не подтверждает" in error):
                # Порог доказательства отказал — это ЧЕСТНОЕ «не найдено», а не
                # отказ корпуса: корпус ответил, фактов в нём нет.
                note, error = error, ""
            stale, stale_reason = None, ""
            if check_stale and time.monotonic() < deadline:
                try:
                    fresh = facade.op_freshness(force=False, auto_reindex=False)
                    fresh_body = fresh.get("result") or {}
                    stale = bool(fresh_body.get("stale"))
                    stale_reason = str(fresh_body.get("warning") or "")
                except Exception:  # noqa: BLE001 — свежесть не имеет права ломать поиск
                    stale, stale_reason = None, "свежесть не проверена: ошибка чтения"
            out_hits = []
            for index, hit in enumerate(hits):
                item = dict(hit)
                item["rank"] = index + 1
                item["corpus"] = target.corpus
                item["index_rev"] = rev
                out_hits.append(item)
            return {
                "corpus": target.corpus,
                "root": _root_of(facade),
                "index_rev": rev,
                "capability": str(payload.get("capability") or ""),
                "stale": stale,
                "stale_reason": stale_reason,
                "elapsed_ms": round((time.monotonic() - opened_at) * 1000),
                "hits": out_hits,
                "error": error,
                "note": note,
            }
        except Exception as exc:  # noqa: BLE001 — отказ одного корпуса изолирован
            return {"corpus": target.corpus, "root": "", "index_rev": "",
                    "capability": "", "stale": None,
                    "elapsed_ms": round((time.monotonic() - opened_at) * 1000),
                    "hits": [], "error": f"{type(exc).__name__}: {exc}"}
        finally:
            # Фасад из пула НЕ закрывается: он общий для следующих вызовов этого
            # потока. Закрывается только тот, что открыла подменённая фабрика.
            if facade is not None and own_facade:
                try:
                    facade.close()
                except Exception:  # noqa: BLE001
                    pass

    executor = None if factory is not None else (
        _executor() if worker_count >= MAX_WORKERS else None)
    if executor is not None:
        blocks = []
        for block in executor.map(worker, targets, key=lambda item: item.corpus):
            if isinstance(block, dict) and block.get("_error") is not None:
                exc = block["_error"]
                blocks.append({"corpus": "", "root": "", "index_rev": "",
                               "capability": "", "stale": None, "elapsed_ms": 0,
                               "hits": [], "error": f"{type(exc).__name__}: {exc}"})
            else:
                blocks.append(block)
        # Блок, потерянный в очереди, не должен исчезнуть из ответа молча.
        for index, block in enumerate(blocks):
            if not block:
                blocks[index] = {"corpus": targets[index].corpus, "root": "",
                                 "index_rev": "", "capability": "", "stale": None,
                                 "elapsed_ms": 0, "hits": [],
                                 "error": "задача не выполнена: очередь закрыта"}
    else:
        # Свой пул — когда потоков меньше потолка: общий поднял бы параллелизм
        # выше заказанного, а это уже другое поведение.
        with ThreadPoolExecutor(max_workers=worker_count,
                                thread_name_prefix="ragraf-fanout-one") as own:
            blocks = list(own.map(worker, targets))

    not_consulted = list(refused)
    for block in blocks:
        if block.get("skipped") == "budget_exhausted":
            not_consulted.append({"corpus": block["corpus"], "reason": "budget_exhausted",
                                  "detail": "бюджет исчерпан до открытия корпуса"})
        elif block.get("skipped") == "no_index":
            not_consulted.append({"corpus": block["corpus"], "reason": "no_index",
                                  "detail": block.get("error") or "индекс не создан"})
        elif block.get("error"):
            not_consulted.append({"corpus": block["corpus"], "reason": "error",
                                  "detail": block["error"]})

    merged: list[dict] = []
    for block in blocks:
        for hit in block.get("hits") or []:
            entry = dict(hit)
            entry["rrf"] = round(1.0 / (RRF_K + int(hit["rank"])), 6)
            merged.append(entry)
    merged.sort(key=lambda item: (-item["rrf"], item["corpus"], item["rank"]))
    for position, hit in enumerate(merged, start=1):
        hit["position"] = position

    used_ms = round((time.monotonic() - started) * 1000)
    exhausted = any(item.get("reason") == "budget_exhausted" for item in not_consulted)
    found = any(block.get("hits") for block in blocks)
    if exhausted:
        limits.append(
            f"бюджет {budget_ms} мс исчерпан: ответ собран по {len(blocks)} корпусам, "
            f"остальные названы в not_consulted")
    if any(block.get("stale") is None and block.get("hits") for block in blocks):
        limits.append("у части корпусов свежесть не проверена (бюджет): `stale` = null")
    return {
        "query": query,
        "found": found,
        "merge": {
            "rule": "rrf", "k": RRF_K,
            "note": "ранги складываются, score между корпусами не сравниваются",
        },
        "corpora": blocks,
        "merged": merged,
        "not_consulted": not_consulted,
        "budget": {"ms": int(budget_ms), "used_ms": used_ms, "exhausted": exhausted},
        "limits": limits,
    }


def _root_of(facade: Any) -> str:
    try:
        return str(facade.cfg.root)
    except Exception:  # noqa: BLE001
        return ""


class _StickyWorkers:
    """Восемь долгоживущих потоков с ПРИВЯЗКОЙ корпуса к потоку.

    Зачем не `ThreadPoolExecutor`. Фасад принадлежит потоку, который его
    открыл. Пул потоков распределяет задачи как попало, поэтому один и тот же
    корпус каждый раз попадал в НОВЫЙ поток и платил открытие заново (замер:
    3 865 мс на корпус вместо 48 мс). Здесь номер потока считается от имени
    корпуса (`crc32`), поэтому корпус возвращается в СВОЙ поток, где его фасад
    уже открыт — и прогрев не теряется между вызовами.
    """

    def __init__(self, count: int, name: str = "ragraf-fanout") -> None:
        import queue as queue_mod
        import threading

        self.count = max(1, int(count))
        self._queues = [queue_mod.Queue() for _ in range(self.count)]
        self._threads: list[Any] = []
        for index in range(self.count):
            thread = threading.Thread(
                target=self._loop, args=(self._queues[index],),
                name=f"{name}-{index}", daemon=True)
            thread.start()
            self._threads.append(thread)

    def _loop(self, inbox: Any) -> None:
        while True:
            item = inbox.get()
            if item is None:
                return
            task, box, done = item
            try:
                box.append((True, task()))
            except BaseException as exc:  # noqa: BLE001 — отказ уходит в свой блок
                box.append((False, exc))
            finally:
                done.set()

    def bucket(self, key: str) -> int:
        import zlib

        return zlib.crc32(key.encode("utf-8")) % self.count

    def map(self, fn: Callable[[Any], Any], items: list[Any],
            key: Callable[[Any], str]) -> list[Any]:
        import threading

        boxes: list[list] = [[] for _ in items]
        events = [threading.Event() for _ in items]
        for index, item in enumerate(items):
            queue_index = self.bucket(key(item))
            self._queues[queue_index].put((lambda it=item: fn(it), boxes[index], events[index]))
        for event in events:
            event.wait()
        out: list[Any] = []
        for box in boxes:
            if not box:
                out.append(None)
                continue
            ok, value = box[0]
            out.append(value if ok else {"_error": value})
        return out


def _executor():
    """Постоянные потоки fan-out (создаются один раз на процесс)."""
    global _EXECUTOR
    with _EXECUTOR_LOCK:
        if _EXECUTOR is None:
            _EXECUTOR = _StickyWorkers(MAX_WORKERS)
        return _EXECUTOR


def _pool():
    """Пул фасадов fan-out: один на процесс, фасады — во владении потоков."""
    global _POOL
    with _POOL_LOCK:
        if _POOL is None:
            from .pool import FacadePool

            _POOL = FacadePool(
                tool="fanout", watch=False, telemetry=False,
                max_per_thread=MAX_WORKERS * 2, ttl_sec=300.0,
            )
        return _POOL


def _open(config_path: str) -> Any:
    """Открыть фасад чтения: сторож выключен — чтение не пересобирает чужое."""
    from .config import load as load_config
    from .facade import Facade

    return Facade(load_config(config_path), tool="fanout", watch=False, telemetry=False)
