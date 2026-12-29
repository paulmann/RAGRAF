"""Профили точности векторов: f32/f16/int8/binary — замер без правки хранения.

Модуль только считает. Боевая схема `vec_chunk.embedding FLOAT[384]` не
меняется: карточка `vector-precision-profile` просит снять размер, recall@k и
задержку для четырёх профилей на векторах индекса RAGRAF, а не переключить
хранилище. Размерность 384 — магическое число трёх мест (AGENTS.md §4 п. 10) —
здесь передаётся параметром, но в скрипте берётся из фактической матрицы.
"""

from __future__ import annotations

import math
import time

import numpy as np

PRECISIONS = ("f32", "f16", "int8", "binary")


def bytes_per_vector(precision: str, dim: int = 384) -> int:
    """Сколько байт занимает один вектор профиля (без служебной обвязки)."""
    dim = int(dim)
    if precision == "f32":
        return dim * 4
    if precision == "f16":
        return dim * 2
    if precision == "int8":
        return dim + 4  # int8-координаты + float32 масштаб на вектор
    if precision == "binary":
        return int(math.ceil(dim / 8))
    raise ValueError(f"неизвестный профиль точности: {precision!r}")


def _scale_int8(matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    max_abs = np.max(np.abs(matrix), axis=1, keepdims=True)
    scale = np.where(max_abs > 0, max_abs / 127.0, 1.0).astype(np.float32)
    q = np.clip(np.round(matrix / scale), -127, 127).astype(np.int8)
    return q, scale


def encode_matrix(matrix: np.ndarray, precision: str) -> dict:
    """Закодировать матрицу векторов в профиль и вернуть то, чем ищем.

    Для f16/int8 поиск идёт скалярным произведением по восстановленным
    векторам (так же, как точный KNN в RAGRAF). Для binary — по упакованным
    битам и расстоянию Хэмминга. `storage_bytes` — фактический размер массива
    профиля, а не только формула.
    """
    m = np.asarray(matrix, dtype=np.float32)
    if precision == "f32":
        payload = m.copy()
        return {"precision": "f32", "mode": "dot", "vectors": payload,
                "storage_bytes": int(payload.nbytes)}
    if precision == "f16":
        stored = m.astype(np.float16)
        payload = stored.astype(np.float32)
        return {"precision": "f16", "mode": "dot", "vectors": payload,
                "storage_bytes": int(stored.nbytes)}
    if precision == "int8":
        q, scale = _scale_int8(m)
        payload = q.astype(np.float32) * scale
        return {"precision": "int8", "mode": "dot", "vectors": payload,
                "storage_bytes": int(q.nbytes + scale.astype(np.float32).nbytes)}
    if precision == "binary":
        bits = (m >= 0.0)
        packed = np.packbits(bits, axis=1)
        signs = np.where(m >= 0.0, 1.0, -1.0).astype(np.float32)
        return {"precision": "binary", "mode": "hamming", "vectors": signs,
                "packed": packed, "storage_bytes": int(packed.nbytes)}
    raise ValueError(f"неизвестный профиль точности: {precision!r}")


def search_profile(encoded: dict, query: np.ndarray, top_k: int = 10) -> tuple[np.ndarray, float]:
    """Топ-k индексов и время поиска (мс) для профиля и одного запроса."""
    q = np.asarray(query, dtype=np.float32).reshape(1, -1)
    top_k = max(1, int(top_k))
    started = time.perf_counter()
    if encoded["mode"] == "dot":
        scores = (encoded["vectors"] @ q.T).reshape(-1)
        index = np.argsort(-scores, kind="stable")[:top_k]
    else:
        # binary: знак запроса упаковывается теми же битами; Хэмминг через
        # таблицу popcount по байтам — без распаковки в матрицу float.
        q_packed = np.packbits(q >= 0.0, axis=1)
        pop = _POPCOUNT
        xor = np.bitwise_xor(encoded["packed"], q_packed)
        dist = pop[xor].sum(axis=1)
        index = np.argsort(dist, kind="stable")[:top_k]
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return index, elapsed_ms


_POPCOUNT = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def recall_at_k(reference: np.ndarray, candidate: np.ndarray, k: int) -> float:
    """Доля общих индексов в первых k двух выдач (0..1)."""
    a = set(int(x) for x in list(reference)[:k])
    b = set(int(x) for x in list(candidate)[:k])
    return len(a & b) / float(max(1, k))


def evaluate_precision(matrix: np.ndarray, queries: np.ndarray, top_k: int = 10,
                       k: int = 10) -> dict:
    """Сравнить профили с точным f32 на наборе запросов.

    Возвращает для каждого профиля: размер одного вектора и всего массива,
    recall@k (доля общих соседей в top-k), hit@1 (тот же первый сосед),
    среднюю задержку на запрос. Точка отсчёта — f32-поиск по той же матрице.
    """
    m = np.asarray(matrix, dtype=np.float32)
    qs = np.asarray(queries, dtype=np.float32)
    if qs.ndim == 1:
        qs = qs.reshape(1, -1)
    ref_encoded = encode_matrix(m, "f32")
    reference: list[np.ndarray] = []
    ref_ms: list[float] = []
    for q in qs:
        idx, ms = search_profile(ref_encoded, q, top_k)
        reference.append(idx)
        ref_ms.append(ms)
    out: dict = {
        "vectors": int(m.shape[0]),
        "dim": int(m.shape[1]),
        "queries": int(qs.shape[0]),
        "top_k": int(top_k),
        "profiles": {},
    }
    for precision in PRECISIONS:
        encoded = encode_matrix(m, precision)
        recalls: list[float] = []
        hits: list[int] = []
        latencies: list[float] = []
        for q, ref in zip(qs, reference, strict=False):
            idx, ms = search_profile(encoded, q, top_k)
            recalls.append(recall_at_k(ref, idx, min(k, top_k)))
            hits.append(1 if int(idx[0]) == int(ref[0]) else 0)
            latencies.append(ms)
        n = max(1, len(latencies))
        out["profiles"][precision] = {
            "bytes_per_vector": bytes_per_vector(precision, m.shape[1]),
            "storage_bytes": int(encoded["storage_bytes"]),
            "storage_mb": round(encoded["storage_bytes"] / (1024 * 1024), 2),
            "recall_at_k": round(sum(recalls) / n, 4),
            "hit_at_1": round(sum(hits) / n, 4),
            "latency_ms_mean": round(sum(latencies) / n, 3),
            "latency_ms_median": round(sorted(latencies)[len(latencies) // 2], 3) if latencies else 0.0,
        }
    return out
