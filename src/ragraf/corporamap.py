"""Карта корпусов: имя, корень, ревизия, файлы, идёт ли индексация — дёшево.

Зачем модуль
    Этап 3 задания 11.12.2026 (§4): агенту нужен список всех корпусов с их
    состоянием, чтобы выбрать, куда идти. Стоимость — главное свойство: цель
    ≤ 50 мс на 100 корпусов. Поэтому здесь НЕТ ни одного открытия фасада, ни
    SQLite, ни обхода дерева: только реестр (один JSON), `stat` файлов
    состояния и, по явному запросу, чтение снимков.

Что стоит денег и потому вынесено за умолчание
    * свежесть (`stale`) честно считается только сверкой отпечатка входа, а
      это обход дерева каждого корпуса — секунды на сотню. Поэтому по
      умолчанию `stale: null` с причиной, а `check_stale=true` — отдельный,
      названный режим (и он уже не обязан укладываться в 50 мс);
    * чтение снимков статуса (`index_status_snapshot.json`) — файл на корпус;
      по умолчанию берётся только `stat` (время и размер), содержимое — при
      `detail=true`.

Битый снимок не ломает карту: у корпуса появляется `error` с причиной, строка
остаётся в ответе, остальные корпуса не страдают.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

#: Имя файла снимка статуса — то же, что пишет фасад.
SNAPSHOT_NAME = "index_status_snapshot.json"


def _iso(seconds: float) -> str:
    if not seconds:
        return ""
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(seconds))


def _row(entry: Any, *, locks_dir: Path, detail: bool, check_stale: bool) -> dict:
    """Одна строка карты: только дешёвые чтения, сбои — в поле `error`."""
    row: dict[str, Any] = {
        "corpus": str(getattr(entry, "category", "") or ""),
        "root": str(getattr(entry, "root", "") or ""),
        "config": str(getattr(entry, "config", "") or ""),
        "index_rev": str(getattr(entry, "rev_id", "") or ""),
        "capability": str(getattr(entry, "capability", "") or ""),
        "files": int(getattr(entry, "file_count", 0) or 0),
        "nodes": int(getattr(entry, "node_count", 0) or 0),
        "edges": int(getattr(entry, "edge_count", 0) or 0),
        "last_indexed_at": str(getattr(entry, "indexed_at", "") or ""),
        "state": str(getattr(entry, "state", "") or ""),
        "indexing": False,
        "lock_age_s": None,
        "stale": None,
        "stale_reason": "",
        "snapshot_at": "",
        "snapshot_rev": "",
        "error": "",
    }
    name = row["corpus"] or "corpus"
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in name)[:80]
    lock = locks_dir / f"{safe or 'corpus'}.lock"
    try:
        age = time.time() - lock.stat().st_mtime
        row["indexing"] = True
        row["lock_age_s"] = round(age, 1)
    except OSError:
        row["indexing"] = False

    index_dir = None
    if row["root"]:
        index_dir = Path(row["root"]) / ".ragraf"
    elif row["config"]:
        # Запасной путь — по соглашению проекта: конфиг лежит в `<корень>/config/`.
        index_dir = Path(row["config"]).parent.parent / ".ragraf"
    snapshot = (index_dir / SNAPSHOT_NAME) if index_dir else None
    if snapshot is not None and snapshot.is_file():
        try:
            info = snapshot.stat()
            row["snapshot_at"] = _iso(info.st_mtime)
            if detail:
                import json

                data = json.loads(snapshot.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    row["snapshot_rev"] = str(data.get("rev") or "")
                    payload = data.get("payload") or {}
                    fresh: dict = {}
                    if isinstance(payload, dict):
                        # Свежесть лежит либо в корне снимка, либо в его блоке
                        # `result` — обе формы встречаются в истории файла.
                        for source in (payload.get("freshness"),
                                       (payload.get("result") or {}).get("freshness")
                                       if isinstance(payload.get("result"), dict) else None):
                            if isinstance(source, dict) and "stale" in source:
                                fresh = source
                                break
                    if fresh:
                        row["stale"] = bool(fresh.get("stale"))
        except Exception as exc:  # noqa: BLE001 — битый снимок не ломает карту
            row["error"] = f"снимок не прочитан: {type(exc).__name__}"

    if check_stale and row["config"]:
        try:
            from . import watch as watch_mod
            from .config import load as load_config

            cfg = load_config(row["config"])
            fresh = watch_mod.quick_check(cfg)
            if fresh is not None:
                row["stale"] = bool(getattr(fresh, "changed", False))
                row["stale_reason"] = "сверка отпечатка входа"
            else:
                row["stale_reason"] = "отпечаток разошёлся или его нет: нужна полная сверка"
        except Exception as exc:  # noqa: BLE001
            row["stale_reason"] = f"свежесть не проверена: {type(exc).__name__}"
    elif row["stale"] is None:
        row["stale_reason"] = ("не проверена: карта не обходит деревья "
                               "(свежесть — freshness/ensure или check_stale=true)")
    return row


def build(*, catalog: Any = None, check_stale: bool = False, detail: bool = False,
          context: str = "", caller_config: str | Path | None = None) -> dict:
    """Собрать карту корпусов. Без открытия фасадов и без SQLite корпусов."""
    started = time.perf_counter()
    limits = [
        "карта читает реестр и `stat` файлов состояния: фасады не открываются, "
        "деревья корпусов не обходятся",
        "`stale` по умолчанию null: честная свежесть — сверка отпечатка входа, "
        "это отдельный режим (check_stale=true) и другая цена",
    ]
    if catalog is None:
        from .catalog import Catalog

        catalog = Catalog()
    entries = catalog.entries()
    names = sorted(entries)
    if context:
        if not caller_config:
            raise ValueError("набор `context` требует конфигурации корпуса-вызывающего")
        from . import fanout as fanout_mod

        try:
            members = fanout_mod.context_members(caller_config, context)
        except KeyError as exc:
            raise ValueError(str(exc).strip("'\"")) from exc
        wanted = {str(item) for item in members}
        names = [name for name in names if name in wanted]
    locks_dir = Path(getattr(catalog, "lock_path", Path("."))).parent / "locks"
    rows: list[dict] = []
    for name in names:
        entry = catalog.get(name)
        if entry is None:
            continue
        rows.append(_row(entry, locks_dir=locks_dir, detail=detail,
                         check_stale=check_stale))
    elapsed = round((time.perf_counter() - started) * 1000, 1)
    contexts: dict[str, int] = {}
    if caller_config:
        # Именованные наборы читаются из конфигурации вызывающего — один файл.
        # Без этого агент не знает, какие имена наборов существуют, и вынужден
        # перечислять корпуса вручную — ровно то, от чего наборы избавляют.
        try:
            import yaml

            raw = yaml.safe_load(Path(caller_config).read_text(encoding="utf-8")) or {}
            for name, members in (raw.get("contexts") or {}).items():
                contexts[str(name)] = (len(members) if isinstance(members, (list, tuple))
                                       else (len(str(members).split(",")) if members else 0))
        except Exception:  # noqa: BLE001 — наборы не обязаны быть
            contexts = {}
    if check_stale:
        limits.append("check_stale=true: сверка отпечатка входа по каждому корпусу — "
                      "цена обхода деревьев, порог 50 мс к этому режиму не относится")
    return {
        "corpora": rows,
        "count": len(rows),
        "context": context or "",
        "available_contexts": contexts,
        "elapsed_ms": elapsed,
        "limits": limits,
    }
