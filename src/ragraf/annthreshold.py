"""Стенд exact KNN против ANN на синтетических векторах (ann-threshold-measurement).

Только измерение: боевая схема хранения и поиск RAGRAF не меняются. Точный
эталон — скалярное произведение numpy по нормированным векторам; тот же
exact-поиск исполняется через sqlite-vec (vec0), а приближённый —
инвертированный файл (IVF, MiniBatchKMeans + nprobe списков). HNSW/faiss/qdrant
в окружении не установлены и здесь не подменяются: граница названа в отчёте.
"""

from __future__ import annotations

import sqlite3
import time

import numpy as np

DIM = 384


def normalize(matrix: np.ndarray) -> np.ndarray:
    m = np.asarray(matrix, dtype=np.float32)
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(norms > 0, norms, 1.0)


def make_synthetic(n: int, dim: int = DIM, queries: int = 100,
                   seed: int = 42, noise: float = 0.15) -> tuple[np.ndarray, np.ndarray]:
    """Нормированные векторы и запросы рядом со случайными строками матрицы.

    Запрос = строка матрицы + гауссов шум, снова нормированная. Чисто случайный
    запрос в 384 измерениях почти равноудалён от всех строк, и top-10 становится
    произвольным; сдвиг к известной строке даёт осмысленный эталон и заметную
    цену ошибки ANN.
    """
    rng = np.random.default_rng(int(seed))
    matrix = normalize(rng.normal(size=(int(n), int(dim))).astype(np.float32))
    pick = rng.choice(int(n), size=min(int(queries), int(n)), replace=False)
    q = normalize(matrix[pick] + rng.normal(
        scale=float(noise), size=(len(pick), int(dim))).astype(np.float32))
    return matrix, q


def search_exact_numpy(matrix: np.ndarray, query: np.ndarray, top_k: int = 10) -> tuple[np.ndarray, float]:
    """Точный KNN по скалярному произведению: индексы top-k и время (мс)."""
    q = np.asarray(query, dtype=np.float32).reshape(-1)
    started = time.perf_counter()
    scores = matrix @ q
    k = max(1, min(int(top_k), scores.shape[0]))
    if k < scores.shape[0]:
        part = np.argpartition(-scores, k - 1)[:k]
    else:
        part = np.arange(scores.shape[0])
    order = np.lexsort((part, -scores[part]))
    idx = part[order][:k]
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return idx, elapsed_ms


def recall_at_k(reference: np.ndarray, candidate: np.ndarray, k: int = 10) -> float:
    a = set(int(x) for x in list(reference)[:k])
    b = set(int(x) for x in list(candidate)[:k])
    return len(a & b) / float(max(1, k))


def top_k_diff(reference: np.ndarray, candidate: np.ndarray, k: int = 10) -> int:
    """Сколько позиций top-k не совпало (сравнение множеств)."""
    a = set(int(x) for x in list(reference)[:k])
    b = set(int(x) for x in list(candidate)[:k])
    return len(a ^ b) // 2


def sqlite_vec_search(matrix: np.ndarray, queries: np.ndarray,
                      top_k: int = 10) -> dict:
    """Точный KNN через sqlite-vec vec0: сборка/вставка/запросы по времени."""
    n, dim = matrix.shape
    started = time.perf_counter()
    conn = sqlite3.connect(":memory:")
    conn.enable_load_extension(True)
    import sqlite_vec  # type: ignore

    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    conn.execute(
        f"CREATE VIRTUAL TABLE vec_bench USING vec0("
        f"chunk_id TEXT PRIMARY KEY, embedding FLOAT[{int(dim)}])")
    build_rows_started = time.perf_counter()
    batch = 4096
    for start in range(0, int(n), batch):
        stop = min(int(n), start + batch)
        rows = [(str(i), matrix[i].astype(np.float32).tobytes())
                for i in range(start, stop)]
        conn.executemany(
            "INSERT INTO vec_bench(chunk_id, embedding) VALUES(?, ?)", rows)
    conn.commit()
    insert_ms = (time.perf_counter() - build_rows_started) * 1000.0
    results: list[np.ndarray] = []
    latencies: list[float] = []
    query_started = time.perf_counter()
    for q in np.asarray(queries, dtype=np.float32):
        t0 = time.perf_counter()
        rows = conn.execute(
            "SELECT chunk_id, distance FROM vec_bench"
            " WHERE embedding MATCH ? ORDER BY distance LIMIT ?",
            (q.tobytes(), int(top_k))).fetchall()
        latencies.append((time.perf_counter() - t0) * 1000.0)
        results.append(np.array([int(r[0]) for r in rows], dtype=np.int64))
    query_ms = (time.perf_counter() - query_started) * 1000.0
    conn.close()
    return {
        "vectors": int(n), "dim": int(dim), "queries": int(len(results)),
        "build_ms": round((time.perf_counter() - started) * 1000.0, 2),
        "insert_ms": round(insert_ms, 2),
        "query_total_ms": round(query_ms, 2),
        "latency_ms_mean": round(float(np.mean(latencies)) if latencies else 0.0, 3),
        "latency_ms_median": round(float(np.median(latencies)) if latencies else 0.0, 3),
        "results": results,
    }


class IVFIndex:
    """Инвертированный файл: k-means центроиды, списки и поиск по nprobe."""

    def __init__(self, nlist: int = 256, nprobe: int = 8,
                 train_size: int = 50000, seed: int = 0) -> None:
        self.nlist = max(1, int(nlist))
        self.nprobe = max(1, min(int(nprobe), self.nlist))
        self.train_size = max(self.nlist, int(train_size))
        self.seed = int(seed)
        self.centroids: np.ndarray | None = None
        self.lists: list[np.ndarray] = []
        self.ids: list[np.ndarray] = []
        self.fit_ms = 0.0

    def fit(self, matrix: np.ndarray) -> "IVFIndex":
        from sklearn.cluster import MiniBatchKMeans  # type: ignore

        t0 = time.perf_counter()
        n = matrix.shape[0]
        rng = np.random.default_rng(self.seed)
        train_n = min(self.train_size, n)
        train = matrix[np.sort(rng.choice(n, size=train_n, replace=False))]
        km = MiniBatchKMeans(
            n_clusters=min(self.nlist, train_n),
            batch_size=min(4096, max(256, train_n // 4)),
            n_init=1, max_iter=20, random_state=self.seed, reassignment_ratio=0.01)
        km.fit(train)
        self.centroids = np.asarray(km.cluster_centers_, dtype=np.float32)
        self.nlist = int(self.centroids.shape[0])
        labels = km.predict(matrix)
        order = np.argsort(labels, kind="stable")
        sorted_labels = labels[order]
        bounds = np.searchsorted(sorted_labels, np.arange(self.nlist + 1))
        self.lists = [matrix[order[bounds[i]:bounds[i + 1]]] for i in range(self.nlist)]
        self.ids = [order[bounds[i]:bounds[i + 1]] for i in range(self.nlist)]
        self.fit_ms = (time.perf_counter() - t0) * 1000.0
        return self

    def search(self, query: np.ndarray, top_k: int = 10) -> tuple[np.ndarray, float]:
        started = time.perf_counter()
        q = np.asarray(query, dtype=np.float32).reshape(-1)
        assert self.centroids is not None
        # L2 до центроидов: sqrt не нужен, важен порядок.
        d = (np.sum(self.centroids * self.centroids, axis=1)
             - 2.0 * (self.centroids @ q) + float(q @ q))
        probe = np.argsort(d, kind="stable")[:self.nprobe]
        parts = [self.lists[int(c)] for c in probe if self.lists[int(c)].size]
        ids = [self.ids[int(c)] for c in probe if self.ids[int(c)].size]
        if not parts:
            elapsed = (time.perf_counter() - started) * 1000.0
            return np.zeros(0, dtype=np.int64), elapsed
        cand = np.vstack(parts)
        cand_ids = np.concatenate(ids)
        scores = cand @ q
        k = max(1, min(int(top_k), scores.shape[0]))
        if k < scores.shape[0]:
            part = np.argpartition(-scores, k - 1)[:k]
        else:
            part = np.arange(scores.shape[0])
        order = np.lexsort((cand_ids[part], -scores[part]))
        idx = cand_ids[part][order][:k]
        elapsed = (time.perf_counter() - started) * 1000.0
        return idx.astype(np.int64), elapsed


def faiss_available() -> bool:
    """Установлен ли faiss-cpu для настоящего HNSW-замера."""
    try:
        import faiss  # noqa: F401
        return hasattr(faiss, "IndexHNSWFlat")
    except Exception:  # noqa: BLE001 — отсутствие faiss названо границей
        return False


class FaissHNSWIndex:
    """HNSW через faiss-cpu: граф M/efConstruction и параметр efSearch.

    Индекс строится по L2-нормированным векторам с внутренним произведением
    (`METRIC_INNER_PRODUCT`): для единичных векторов это косинус. Замер честный:
    граф HNSW строится faiss, а не имитируется IVF. При отсутствии faiss
    `fit` называет причину через ImportError.
    """

    def __init__(self, dim: int = DIM, m: int = 32,
                 ef_construction: int = 200, ef_search: int = 64) -> None:
        self.dim = int(dim)
        self.m = max(1, int(m))
        self.ef_construction = max(1, int(ef_construction))
        self.ef_search = max(1, int(ef_search))
        self.index = None
        self.fit_ms = 0.0

    def fit(self, matrix: np.ndarray) -> "FaissHNSWIndex":
        import faiss  # type: ignore

        started = time.perf_counter()
        data = np.ascontiguousarray(matrix, dtype=np.float32)
        index = faiss.IndexHNSWFlat(self.dim, self.m, faiss.METRIC_INNER_PRODUCT)
        index.hnsw.efConstruction = self.ef_construction
        index.add(data)
        self.index = index
        self.fit_ms = (time.perf_counter() - started) * 1000.0
        return self

    def search(self, query: np.ndarray, top_k: int = 10) -> tuple[np.ndarray, float]:
        if self.index is None:
            raise RuntimeError("HNSW-индекс не построен: сначала fit()")
        started = time.perf_counter()
        self.index.hnsw.efSearch = self.ef_search
        q = np.asarray(query, dtype=np.float32).reshape(1, -1)
        _dist, ids = self.index.search(np.ascontiguousarray(q), int(top_k))
        elapsed = (time.perf_counter() - started) * 1000.0
        return np.asarray(ids[0], dtype=np.int64), elapsed
