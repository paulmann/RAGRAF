"""Бюджет документного чанка против vector_partial: варианты 1200 / 950 / 800.

Идея `doc-chunk-vector-budget` (важность 8/10). Зачем: `docchunk.BUDGETS` держит
у видов узлов максимум 1200 «токенов» (~5040 символов при `CHARS_PER_TOKEN=4.2`),
а предел входа эмбеддера — 4000 символов (`EMBED_MAX_CHARS`); чанк длиннее
уходит в модель обрезанным (`vector_partial`). Модуль умеет:

  * `budgets(max_tokens)` — временно выставить всем видам общий максимум
    (контекстный менеджер, состояние `docchunk.BUDGETS`/`DEFAULT_BUDGET``
    восстанавливается в `finally`);
  * `summarize(chunks)` — доля `vector_partial`, суммарные символы, максимум
    чанка, разбивка по видам;
  * `rechunk(nodes_by_doc)` — пересобрать чанки из сохранённых узлов документа
    (`docchunk.chunk_nodes`) для варианта бюджета;
  * `compare_variants(nodes_by_doc, variants)` — таблица «вариант → сводка».

Границы: это замер, а не смена бюджета. Настройка бюджета — отдельное решение
владельца по числам замера (см. `docs/03_implementation/DOC-CHUNK-BUDGET.md`).
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterable, Iterator
from typing import Any

from . import docchunk

#: Максимумы бюджета, которые сравниваются замером (в «токенах»).
VARIANT_MAX_TOKENS: tuple[int, ...] = (1200, 950, 800)

#: Предел эмбеддера в символах: чанк длиннее — `vector_partial`.
EMBED_MAX_CHARS = docchunk.EMBED_MAX_CHARS


@contextlib.contextmanager
def budgets(max_tokens: int) -> Iterator[None]:
    """Временно дать всем видам общий максимум `max_tokens` (минимум не выше)."""
    old_budgets = dict(docchunk.BUDGETS)
    old_default = docchunk.DEFAULT_BUDGET
    try:
        for kind, (lo, _hi) in list(old_budgets.items()):
            docchunk.BUDGETS[kind] = (min(int(lo), int(max_tokens)), int(max_tokens))
        docchunk.DEFAULT_BUDGET = (min(int(old_default[0]), int(max_tokens)), int(max_tokens))
        yield
    finally:
        docchunk.BUDGETS.clear()
        docchunk.BUDGETS.update(old_budgets)
        docchunk.DEFAULT_BUDGET = old_default


def summarize(chunks: Iterable[Any]) -> dict:
    """Сводка по чанкам: сколько, доля vector_partial, символы, вид разбивки."""
    items = list(chunks)
    by_kind: dict[str, dict] = {}
    partial = 0
    chars = 0
    vector_chars = 0
    max_chars = 0
    for chunk in items:
        text = str(getattr(chunk, "text", "") or "")
        size = len(text)
        chars += size
        vector_chars += min(size, EMBED_MAX_CHARS)
        max_chars = max(max_chars, size)
        is_partial = size > EMBED_MAX_CHARS
        partial += 1 if is_partial else 0
        kind = str(getattr(chunk, "kind", "") or "")
        slot = by_kind.setdefault(kind, {"n": 0, "vector_partial": 0, "chars": 0})
        slot["n"] += 1
        slot["chars"] += size
        slot["vector_partial"] += 1 if is_partial else 0
    total = len(items)
    return {
        "chunks": total,
        "vector_partial": partial,
        "vector_partial_share": round(partial / total, 6) if total else 0.0,
        "chars": chars,
        "vector_chars": vector_chars,
        "max_chunk_chars": max_chars,
        "by_kind": by_kind,
    }


def rechunk(nodes_by_doc: dict[str, list[Any]]) -> list[Any]:
    """Пересобрать документные чанки из узлов для текущего состояния бюджетов."""
    out: list[Any] = []
    for doc_id in sorted(nodes_by_doc):
        out.extend(docchunk.chunk_nodes(list(nodes_by_doc[doc_id]), doc_id))
    return out


def compare_variants(
    nodes_by_doc: dict[str, list[Any]], variants: Iterable[int] | None = None
) -> dict[str, dict]:
    """Сводка по каждому варианту максимума бюджета: {'1200': {...}, '950': {...}, ...}."""
    result: dict[str, dict] = {}
    for max_tokens in variants if variants is not None else VARIANT_MAX_TOKENS:
        with budgets(int(max_tokens)):
            chunks = rechunk(nodes_by_doc)
        result[str(int(max_tokens))] = summarize(chunks)
    return result
