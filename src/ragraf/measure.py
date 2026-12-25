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
import re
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


#: Признак вызова без аргументов и значимых опций — вместо пустой строки.
NO_ARGS = "no_args"


def _short_value(value, limit: int = 48) -> str:
    """Короткое значение для читаемой метки аргументов (не для хеша)."""
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (int, float)):
        text = str(value)
    elif isinstance(value, str):
        text = " ".join(value.strip().split())
    else:
        try:
            text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str,
                              separators=(",", ":"))
        except Exception:  # noqa: BLE001 — метка не должна ломать запись
            text = str(value)
    if len(text) > limit:
        text = text[:limit - 1] + "…"
    return text


def call_signature(args: tuple | list | None,
                   kwargs: dict | None) -> tuple[str, str]:
    """Каноническая подпись вызова `(canonical_json, метка)`.

    Замер круга 2 (24.12.2026): `facade._measure` брал аргументы только из
    первого ПОЗИЦИОННОГО аргумента, а CLI вызывает операции kwargs — у 14 из
    50 строк `args_digest` был sha256 пустой строки, и запрос по журналу не
    воспроизводился (два `repo_map` с разными detail/budget имели один digest).

    Канонический JSON включает позиционные аргументы (в порядке вызова) и
    kwargs по ключам; значения `None` не входят — «не передано» и «передано
    None» для операции одно и то же. Читаемая метка называет значимые опции
    (`detail=normal; budget_tokens=2000; scope=...`) и служит для глаза; хеш
    считается по каноническому JSON. Вызов без аргументов и опций даёт пустой
    канонический JSON и метку `no_args` — явный признак, а не пустая строка.
    """
    pos = list(args or ())
    kw = {str(k): v for k, v in (kwargs or {}).items() if v is not None}
    if not pos and not kw:
        return "", NO_ARGS
    canonical = json.dumps({"args": pos, "kwargs": kw}, ensure_ascii=False,
                           sort_keys=True, default=str, separators=(",", ":"))
    parts = [f"arg{i}={_short_value(v)}" for i, v in enumerate(pos)]
    parts += [f"{k}={_short_value(kw[k])}" for k in sorted(kw)]
    label = "; ".join(parts)
    if len(label) > 200:
        label = label[:199] + "…"
    return canonical, label


def _phase_source(explicit: str, env_value: str) -> str:
    """Откуда взята метка: явный параметр (CLI) / окружение / нет значения."""
    if str(explicit or "").strip():
        return "cli"
    if str(env_value or "").strip():
        return "env"
    return "none"


#: Формат номера вопроса замера: Q01…Q999 (регистр не важен — стенды пишут q1).
_QUERY_ID_RE = re.compile(r"^[Qq]\d{1,3}$")
#: Явная пометка «имя-метка, а не номер вопроса»: `named: <что угодно>`.
_NAMED_PREFIX = "named:"


def classify_query_id(value) -> str:
    """Вид метки вопроса: qnn (Q01…Q999) / named (явно помечена) / missing / label.

    Полнота журнала (`journal_completeness`) считает любой непустой query_id
    заполненным, поэтому «-» и свободный текст выглядели как метка вопроса
    (замер круга 2: completeness 1.0 при 16 «-» и 1 «Mermaid known gaps»,
    Qnn — только у 33/50). Эта классификация отделяет соответствие формату
    от заполненности: «-» и пусто — missing; свободный текст — label
    (предупреждение с перечнем), явная пометка `named: …` — named.
    """
    text = str(value or "").strip()
    if not text or text == "-":
        return "missing"
    if _QUERY_ID_RE.match(text):
        return "qnn"
    if text.lower().startswith(_NAMED_PREFIX):
        return "named"
    return "label"


def query_id_stats(rows: list[dict], *, allow_label: bool = False) -> dict:
    """Статистика соответствия query_id формату по строкам журнала.

    `conformance` — доля строк с query_id из Qnn или явно помеченных `named:`;
    при `allow_label=True` свободные метки тоже считаются допустимыми (флаг
    `ab_audit --allow-label`). «-» и пусто всегда missing.
    Возвращает счётчики и перечень свободных меток с числом строк.
    """
    counts = {"qnn": 0, "named": 0, "missing": 0, "label": 0}
    labels: dict[str, int] = {}
    for row in rows:
        kind = classify_query_id(row.get("query_id"))
        if kind == "label" and allow_label:
            counts["named"] += 1
            continue
        counts[kind] += 1
        if kind == "label":
            key = str(row.get("query_id") or "").strip()
            labels[key] = labels.get(key, 0) + 1
    total = len(rows)
    conforming = counts["qnn"] + counts["named"]
    return {
        "total": total,
        "conforming": conforming,
        "conformance": round(conforming / total, 4) if total else None,
        "qnn": counts["qnn"],
        "named": counts["named"],
        "missing": counts["missing"],
        "label_count": counts["label"],
        "labels": dict(sorted(labels.items())),
    }


def query_id_conformance(rows: list[dict], *, allow_label: bool = False) -> float | None:
    """Доля строк с query_id из Qnn или named: (None — строк нет)."""
    return query_id_stats(rows, allow_label=allow_label)["conformance"]


def record(*, op: str, payload: str, ms: float, found: bool, stale: bool,
           rev: str, exit_code: int, phase: str = "", query_id: str = "",
           args_text: str = "", extra: dict | None = None,
           hits: int | None = None, accepted: int | None = None,
           args_canonical: str | None = None, args_label: str = "",
           phase_source: str = "", query_id_source: str = "") -> dict:
    """Дописать одну запись журнала. Возвращает запись (её же пишет в файл).

    `hits` — число элементов выдачи (None — не применимо, например у `ensure`);
    `accepted` — 1/0 (эвристика слоя: найдено и без ошибки) или None.
    Пустые `phase`/`query_id` берутся из окружения (RAGRAF_PHASE/
    RAGRAF_QUERY_ID) — контекст A/B v2 ставится окружением, а не повтором в
    каждом вызове.

    `args_canonical` — канонический JSON args+kwargs (см. call_signature):
    если задан, `args_digest` считается по нему, а пустая строка означает
    вызов без аргументов → `args_digest="no_args"`; `args_label` — читаемая
    сводка опций. Без `args_canonical` поведение прежнее (`args_text`).
    `phase_source`/`query_id_source` называют источник метки: cli / env / none.
    """
    path = target()
    if path is None:
        return {}
    text = payload or ""
    chars = len(text)
    tokens, method = count_tokens(text)
    explicit_phase = str(phase or "").strip()
    explicit_query = str(query_id or "").strip()
    if args_canonical is not None:
        if args_canonical == "":
            digest = NO_ARGS
            label = args_label or NO_ARGS
        else:
            digest = args_digest(args_canonical)
            label = args_label
    else:
        digest = args_digest(args_text)
        label = args_label
    entry = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "op": op,
        "args_digest": digest,
        "args_label": label,
        "chars": chars,
        "tokens": tokens,
        "tokens_method": method,
        "ms": round(float(ms), 3),
        "found": bool(found),
        "stale": bool(stale),
        "rev": str(rev or ""),
        "exit_code": int(exit_code),
        "phase": explicit_phase or context_phase(),
        "query_id": explicit_query or context_query(),
        "phase_source": phase_source or _phase_source(explicit_phase, context_phase()),
        "query_id_source": query_id_source or _phase_source(explicit_query, context_query()),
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
