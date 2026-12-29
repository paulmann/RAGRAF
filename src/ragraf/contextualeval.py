"""Контекстные слои эмбеддинга: префиксы и метрики (contextual-embedding-layer-eval).

Только стенд: боевой эмбеддер и настройки не меняются. «Late chunking» здесь —
честно названная модель контекстного префикса (путь + цепочка заголовков перед
текстом чанка), потому что fastembed отдаёт уже усреднённый вектор и скрытых
состояний токенов не открывает. ConTra-префиксы — инструкции к запросу и
документу; это внешний слой, не требующий переобучения модели.
"""

from __future__ import annotations

import json

import numpy as np

from . import sectioneval

QUERY_PREFIX = "Найди в документе фрагмент, отвечающий на вопрос: "
DOC_PREFIX = "Фрагмент технического документа:\n"


def heading_chain(item: dict) -> list[str]:
    structure = item.get("structure")
    if isinstance(structure, str):
        try:
            structure = json.loads(structure)
        except Exception:  # noqa: BLE001
            structure = {}
    if isinstance(structure, dict):
        chain = structure.get("heading_chain") or []
        if isinstance(chain, list):
            return [str(x).strip() for x in chain if str(x).strip()]
    return sectioneval.heading_chain(item)


def late_text(chunk: dict) -> str:
    """Контекстный префикс чанка: путь и цепочка заголовков (не переобучение)."""
    path = str(chunk.get("path") or "")
    chain = heading_chain(chunk)
    context = " / ".join([p for p in [path, *chain] if p])
    text = str(chunk.get("text") or "")
    return f"{context}\n{text}" if context else text


def contra_doc_text(chunk: dict) -> str:
    return DOC_PREFIX + str(chunk.get("text") or "")


def contra_query(text: str) -> str:
    return QUERY_PREFIX + str(text or "")


def normalize_vectors(vectors) -> np.ndarray:
    m = np.asarray(vectors, dtype=np.float32)
    if m.ndim == 1:
        m = m.reshape(1, -1)
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(norms > 0, norms, 1.0)


def rank_scores(chunk_vecs: np.ndarray, query_vec: np.ndarray,
                top_k: int = 10) -> list[int]:
    """Индексы top-k по косинусу (векторы уже нормированы)."""
    q = np.asarray(query_vec, dtype=np.float32).reshape(-1)
    scores = chunk_vecs @ q
    k = max(1, min(int(top_k), scores.shape[0]))
    if k < scores.shape[0]:
        part = np.argpartition(-scores, k - 1)[:k]
    else:
        part = np.arange(scores.shape[0])
    order = np.lexsort((part, -scores[part]))
    return [int(x) for x in part[order][:k]]


def evaluate_one(doc_ids: list[dict], indices: list[int], expect_paths: list[str],
                 evidence: list[str], k: int = 10) -> dict:
    rows = [doc_ids[i] for i in indices[:k] if 0 <= i < len(doc_ids)]
    paths = [str(r.get("path") or "") for r in rows]
    texts = [str(r.get("text") or "") for r in rows]
    rank = sectioneval.rank_of(paths, expect_paths)
    ev = sectioneval.evidence_found(evidence, texts) if evidence else None
    return {
        "rank": rank,
        "document_at_k": 1 if 0 < rank <= k else 0,
        "answer_at_k": 1 if (0 < rank <= k and (ev is not False)) else 0,
        "evidence_at_k": None if ev is None else (1 if ev else 0),
        "mrr": round(1.0 / rank, 4) if rank else 0.0,
    }


def summarize(rows: list[dict], k: int = 10) -> dict:
    total = max(1, len(rows))
    ev = [r["evidence_at_k"] for r in rows if r.get("evidence_at_k") is not None]
    return {
        "questions": len(rows),
        "document_at_k": round(sum(r["document_at_k"] for r in rows) / total, 4),
        "answer_at_k": round(sum(r["answer_at_k"] for r in rows) / total, 4),
        "evidence_at_k": round(sum(ev) / len(ev), 4) if ev else None,
        "mrr": round(sum(float(r["mrr"]) for r in rows) / total, 4),
        "hit_at_1": round(sum(1 for r in rows if r["rank"] == 1) / total, 4),
        "k": int(k),
    }
