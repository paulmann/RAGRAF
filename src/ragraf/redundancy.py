# -*- coding: utf-8 -*-
"""Контроль избыточности контекста ответа (redundancy-control-context).

Зачем. QMMR (arXiv:2612.28510): отбор в контекст должен давать релевантное И
минимально избыточное — near-duplicates (копии файлов, переводы, повторные
прогоны) тратят окно модели. Выдача `op_search` уже схлопнута до одного чанка
на путь, поэтому контроль нужен на СБОРКЕ КОНТЕКСТА (`op_answer`): из
отобранных пассажей снимается тот, что дублирует уже оставленный.

Правило (детерминированное, порядок = ранг выдачи):
  1. тот же путь и пересекающиеся диапазоны строк → дубль (`lines`);
  2. косинус вектора чанка (`vec_chunk`) с оставленным ≥ порога → дубль
     (`cosine`); порог 0.92 — копии дают 0.98–1.0, переводы 0.93, различное
     на замере ≤ 0.88;
  3. векторов нет (корпус без эмбеддингов) → Jaccard значимых слов ≥ 0.8
     (`jaccard`): идентичный текст ловится (1.0), различное (≤ 0.375) — нет.
Первый по рангу остаётся всегда; снятый называет `dup_of_rank` и `by`.
"""

from __future__ import annotations

import math
import re
import sqlite3
import struct
from typing import Any

DUPLICATE_COSINE = 0.92
JACCARD_FALLBACK = 0.8
MIN_WORD_LEN = 4

_WORD = re.compile(r"[A-Za-zА-Яа-яЁё0-9_]+")


def words(text: str) -> set[str]:
    """Значимые слова пассажа (длина ≥ 4, нижний регистр)."""
    return {w.lower() for w in _WORD.findall(str(text or ""))
            if len(w) >= MIN_WORD_LEN}


def jaccard(a: set[str], b: set[str]) -> float:
    """Jaccard множеств слов; пустое множество — 0."""
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def cosine(a: list[float] | None, b: list[float] | None) -> float | None:
    """Косинус двух векторов; нет вектора или нулевая норма — None."""
    if not a or not b or len(a) != len(b):
        return None
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na <= 0.0 or nb <= 0.0:
        return None
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def blob_to_vec(blob: Any) -> list[float] | None:
    """Вектор из BLOB `vec_chunk.embedding` (little-endian float32)."""
    if blob is None:
        return None
    if isinstance(blob, memoryview):
        blob = blob.tobytes()
    if not isinstance(blob, (bytes, bytearray)):
        return None
    count = len(blob) // 4
    if count <= 0:
        return None
    return list(struct.unpack(f"<{count}f", bytes(blob[:count * 4])))


def load_vectors(conn: Any, chunk_ids: list[str]) -> dict[str, list[float]]:
    """Векторы чанков из `vec_chunk`; нет таблицы/ошибка — пусто, без падения."""
    out: dict[str, list[float]] = {}
    ids = [str(cid) for cid in chunk_ids if cid]
    if conn is None or not ids:
        return out
    placeholders = ",".join("?" for _ in ids)
    try:
        rows = conn.execute(
            f"SELECT chunk_id, embedding FROM vec_chunk WHERE chunk_id IN ({placeholders})",
            ids,
        ).fetchall()
    except sqlite3.Error:
        return out
    for row in rows:
        cid = str(row[0])
        vec = blob_to_vec(row[1])
        if vec is not None:
            out[cid] = vec
    return out


def _lines_overlap(a: dict, b: dict) -> bool:
    """Пересечение диапазонов строк двух пассажей (оба с началом и концом)."""
    a_start, a_end = a.get("start_line"), a.get("end_line")
    b_start, b_end = b.get("start_line"), b.get("end_line")
    if None in (a_start, a_end, b_start, b_end):
        return False
    try:
        a_start, a_end = int(a_start), int(a_end)
        b_start, b_end = int(b_start), int(b_end)
    except (TypeError, ValueError):
        return False
    return a_start <= b_end and b_start <= a_end


def select_distinct(candidates: list[dict], limit: int,
                    vectors: dict[str, list[float]] | None = None,
                    threshold: float = DUPLICATE_COSINE,
                    jaccard_min: float = JACCARD_FALLBACK
                    ) -> tuple[list[dict], list[dict]]:
    """Отобрать пассажи в контекст без near-duplicates.

    `candidates` — пассажи в порядке ранга выдачи (первый — лучший).
    Возвращает `(kept, dropped)`: оставленные (не больше `limit`) и снятые
    дубликаты с причиной. Кандидаты сверх `limit` не считаются дублями и в
    `dropped` не попадают — их судьба у среза `max_passages`.
    """
    vectors = vectors or {}
    want = max(1, int(limit or 1))
    kept: list[dict] = []
    dropped: list[dict] = []
    kept_meta: list[dict] = []
    for index, passage in enumerate(candidates or []):
        if len(kept) >= want:
            break
        rank = index + 1
        cid = str(passage.get("chunk_id") or "")
        vec = vectors.get(cid)
        cwords = words(str(passage.get("text") or ""))
        dup_of: dict | None = None
        by = ""
        for meta in kept_meta:
            if passage.get("path") == meta["path"] and _lines_overlap(passage, meta):
                dup_of, by = meta, "lines"
                break
            value = cosine(vec, meta["vec"])
            if value is not None:
                if value >= float(threshold):
                    dup_of, by = meta, "cosine"
                    break
                continue
            if vec is None and meta["vec"] is None:
                if jaccard(cwords, meta["words"]) >= float(jaccard_min):
                    dup_of, by = meta, "jaccard"
                    break
        if dup_of is not None:
            dropped.append({
                "rank": rank,
                "chunk_id": cid,
                "path": str(passage.get("path") or ""),
                "start_line": passage.get("start_line"),
                "dup_of_rank": dup_of["rank"],
                "dup_of_path": dup_of["path"],
                "by": by,
                "score": passage.get("score"),
            })
            continue
        kept.append(passage)
        kept_meta.append({
            "rank": rank, "chunk_id": cid, "path": str(passage.get("path") or ""),
            "start_line": passage.get("start_line"),
            "end_line": passage.get("end_line"),
            "vec": vec, "words": cwords,
        })
    return kept, dropped
