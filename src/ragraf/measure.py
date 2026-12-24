"""Измеритель внутри инструмента: журнал вызовов в JSONL (W7).

ЗАЧЕМ. Замер 30.11.2026 (`_ab/COMPARE.md`) считал стоимость двух рук по журналам,
и журналы оказались неполными: у руки A было 16 записей: ни одного `rg`, ни
одной сборки, ни одного прогона тестов — то есть расход посчитан как НИЖНЯЯ
оценка, а сравнение двух рук опиралось на разные способы учёта. Сводки при этом
расходились с журналами в четырёх полях. Запись, которую делает сам инструмент,
не зависит от добросовестности агента: она появляется там, где произошёл вызов,
и содержит то, что инструмент действительно вернул.

ЧТО ПИШЕТСЯ. Одна строка JSON на вызов:

    {ts, op, args_digest, chars, tokens, tokens_method, ms, found, stale, rev,
     exit_code, phase, query_id, hits, accepted}

`hits` — число элементов выдачи (None — не применимо); `accepted` — эвристика
слоя: 1, если найдено и без ошибки, иначе 0 (None у не-query команд). Пустые
`phase`/`query_id` берутся из окружения `RAGRAF_PHASE`/`RAGRAF_QUERY_ID`, а в
A/B-режиме (они заданы) журнал включается по умолчанию в `<cwd>/.work/measure.jsonl`.

`chars` и `tokens` считаются по ФАКТИЧЕСКОМУ выводу (ответ фасада), а не по
оценке. `tokens_method` называет способ: `tiktoken:o200k_base` или
`approx:chars/4` — второй ставится, когда кодировщика нет в окружении, и
скрывать это нельзя: «токены» и «символы, делённые на четыре» — разные числа.

ВКЛЮЧЕНИЕ. Переменная `RAGRAF_MEASURE=<путь.jsonl>`. Когда она не задана,
модуль не пишет ничего и не платит за проверку. Когда задана, а запись не
удалась — это ошибка инструмента, и она называется (`MeasureError`), а не
глотается: молчащий журнал обесценивает весь замер.

ЗАПИСЬ ДОПИСЫВАЕТСЯ И НЕ ЧИТАЕТСЯ ИЗ ИНДЕКСА: файл замера лежит вне корпуса
(обычно `.work/…`), и попадание его в сумму корпуса сдвигало бы индекс на
каждом вызове — ровно та ловушка, ради которой `.work` исключён из сканирования.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

#: Переменная окружения с путём журнала.
ENV_VAR = "RAGRAF_MEASURE"
#: Контекст замера A/B v2: фаза опыта и номер вопроса (окружение; CLI
#: `--phase`/`--query-id` перекрывают его для query-операций).
PHASE_ENV = "RAGRAF_PHASE"
QUERY_ENV = "RAGRAF_QUERY_ID"
#: Авто-журнал A/B-режима относительно текущего каталога (.work исключён из
#: корпуса, поэтому запись в него не двигает контрольную сумму).
AUTO_RELATIVE = Path(".work") / "measure.jsonl"

_ENC = None
_ENC_TRIED = False


class MeasureError(RuntimeError):
    """Запись замера включена, но не выполнена."""


def context_phase() -> str:
    """Фаза замера из окружения. Пусто — вне замера."""
    return str(os.environ.get(PHASE_ENV) or "").strip()


def context_query() -> str:
    """Номер вопроса замера из окружения. Пусто — вне замера."""
    return str(os.environ.get(QUERY_ENV) or "").strip()


def ab_mode() -> bool:
    """A/B-режим объявлен окружением: названа фаза или номер вопроса."""
    return bool(context_phase() or context_query())


def enabled() -> bool:
    return target() is not None


def target() -> Path | None:
    raw = str(os.environ.get(ENV_VAR) or "").strip()
    if raw:
        return Path(raw)
    # A/B-режим включает журнал ПО УМОЛЧАНИЮ: иначе замер без RAGRAF_MEASURE
    # молчит, и полноту посчитать нечем (идея ab-v2-journal-complete).
    if ab_mode():
        return Path.cwd() / AUTO_RELATIVE
    return None


def _encoder():
    """Кодировщик tiktoken, если он есть. Один раз на процесс."""
    global _ENC, _ENC_TRIED
    if _ENC_TRIED:
        return _ENC
    _ENC_TRIED = True
    try:
        import tiktoken

        _ENC = tiktoken.get_encoding("o200k_base")
    except Exception:  # noqa: BLE001 — отсутствие кодировщика не ошибка, а режим
        _ENC = None
    return _ENC


def count_tokens(text: str) -> tuple[int, str]:
    """(токены, способ). Способ называется всегда — числа без способа не сравнимы."""
    enc = _encoder()
    if enc is not None:
        try:
            return len(enc.encode(text or "")), "tiktoken:o200k_base"
        except Exception:  # noqa: BLE001 — падение кодировщика не должно терять запись
            pass
    # Оценка честно помечена: на русском тексте она занижает, на коде близка.
    return max(1, len(text or "") // 4), "approx:chars/4"


def args_digest(text: str) -> str:
    """Короткий дайджест аргументов: воспроизводимость без сохранения запроса."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()[:16]


def record(*, op: str, payload: str, ms: float, found: bool, stale: bool,
           rev: str, exit_code: int, phase: str = "", query_id: str = "",
           args_text: str = "", extra: dict | None = None,
           hits: int | None = None, accepted: int | None = None) -> dict:
    """Дописать одну запись журнала. Возвращает запись (её же пишет в файл).

    `hits` — число элементов выдачи (None — не применимо, например у `ensure`);
    `accepted` — 1/0 (эвристика слоя: найдено и без ошибки) или None.
    Пустые `phase`/`query_id` берутся из окружения (RAGRAF_PHASE/
    RAGRAF_QUERY_ID) — контекст A/B v2 ставится окружением, а не повтором в
    каждом вызове.
    """
    path = target()
    if path is None:
        return {}
    text = payload or ""
    chars = len(text)
    tokens, method = count_tokens(text)
    entry = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "op": op,
        "args_digest": args_digest(args_text),
        "chars": chars,
        "tokens": tokens,
        "tokens_method": method,
        "ms": round(float(ms), 3),
        "found": bool(found),
        "stale": bool(stale),
        "rev": str(rev or ""),
        "exit_code": int(exit_code),
        "phase": str(phase or "").strip() or context_phase(),
        "query_id": str(query_id or "").strip() or context_query(),
        "hits": None if hits is None else int(hits),
        "accepted": None if accepted is None else (1 if accepted else 0),
    }
    if extra:
        entry.update(extra)
    line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Дозапись одной строкой: читатель видит целые строки, потому что
        # запись одного вызова — один `write` (O_APPEND на уровне ОС).
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(line)
    except OSError as exc:
        raise MeasureError(
            f"журнал замера не записан ({ENV_VAR}={path}): {type(exc).__name__}: {exc}"
        ) from exc
    return entry


def journal_completeness(rows: list[dict]) -> float | None:
    """Доля строк журнала с заполненными `phase`, `query_id` и `exit_code`.

    Полнота — свойство журнала A/B v2: строка без любого из трёх полей делает
    вызов неотличимым от чужого (какая фаза, какой вопрос, чем кончился).
    Пустой журнал — None («измерить нечем»), а не 1.0.
    """
    if not rows:
        return None
    full = sum(1 for row in rows
               if str(row.get("phase") or "").strip()
               and str(row.get("query_id") or "").strip()
               and row.get("exit_code") is not None)
    return round(full / len(rows), 4)


def read(path: str | Path) -> list[dict]:
    """Прочитать журнал целиком (для проверок и сводок). Битые строки называются."""
    out: list[dict] = []
    p = Path(path)
    if not p.exists():
        return out
    for index, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except ValueError as exc:
            raise MeasureError(f"строка {index} журнала не разобрана: {exc}") from exc
    return out
