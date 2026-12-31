#!/usr/bin/env python
"""Замер порога exact KNN против ANN (карточка ann-threshold-measurement).

Синтетический стенд: 384-мерные нормированные векторы на 50k / 100k / 500k;
экземпляры запросов — сдвиг к известной строке матрицы. Сравниваются:
  * точный эталон numpy (скалярное произведение);
  * exact KNN через sqlite-vec vec0 (как в боевом RAGRAF);
  * ANN: IVF (MiniBatchKMeans + nprobe списков);
  * ANN: HNSW через faiss-cpu (IndexHNSWFlat, METRIC_INNER_PRODUCT) при
    установленном faiss; иначе HNSW называется недоступным, не подменяется.

Запуск:
    python tools/measure_ann_threshold.py --sizes 50000,100000,500000 \
        --queries 100 --out .work/bench-ann-threshold-2026-12-28.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import annthreshold  # noqa: E402


def _rss_mb() -> float:
    return round(psutil.Process().memory_info().rss / 1048576.0, 1)


def _run_size(n: int, args) -> dict:
    t0 = time.perf_counter()
    matrix, queries = annthreshold.make_synthetic(
        n, dim=args.dim, queries=args.queries, seed=args.seed)
    gen = {
        "vectors": int(n), "dim": int(args.dim), "queries": int(len(queries)),
        "matrix_mb": round(float(matrix.nbytes) / 1048576.0, 2),
        "generate_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "rss_mb": _rss_mb(),
    }
    rss_before = _rss_mb()

    exact_idx: list[np.ndarray] = []
    exact_ms: list[float] = []
    t0 = time.perf_counter()
    for q in queries:
        idx, ms = annthreshold.search_exact_numpy(matrix, q, top_k=args.top_k)
        exact_idx.append(idx)
        exact_ms.append(ms)
    exact_total_ms = (time.perf_counter() - t0) * 1000.0
    exact = {
        "latency_ms_mean": round(float(np.mean(exact_ms)), 3),
        "latency_ms_median": round(float(np.median(exact_ms)), 3),
        "latency_ms_p95": round(float(np.percentile(exact_ms, 95)), 3),
        "total_ms": round(exact_total_ms, 1),
        "rss_mb": _rss_mb(),
    }

    sqlite_block: dict = {"available": False, "reason": ""}
    try:
        sv = annthreshold.sqlite_vec_search(matrix, queries, top_k=args.top_k)
        sv_results = sv.pop("results")
        rec = [annthreshold.recall_at_k(ref, got, args.top_k)
               for ref, got in zip(exact_idx, sv_results, strict=False)]
        sv["recall_at_k_mean"] = round(float(np.mean(rec)), 4)
        sv["top_k_diff_total"] = int(sum(
            annthreshold.top_k_diff(ref, got, args.top_k)
            for ref, got in zip(exact_idx, sv_results, strict=False)))
        sqlite_block = {"available": True, **sv}
    except Exception as exc:  # noqa: BLE001 — недоступный vec0 называется причиной
        sqlite_block = {"available": False,
                        "reason": f"{type(exc).__name__}: {exc}"[:300]}

    ann_block: dict = {"available": False, "reason": ""}
    nlist = args.nlist if n <= 100000 else max(args.nlist, 256)
    try:
        ivf = annthreshold.IVFIndex(
            nlist=nlist, nprobe=args.nprobe,
            train_size=min(args.train_size, n), seed=args.seed).fit(matrix)
        sweep: dict[str, dict] = {}
        for nprobe in args.nprobe_list:
            ivf.nprobe = max(1, min(int(nprobe), ivf.nlist))
            ann_idx: list[np.ndarray] = []
            ann_ms: list[float] = []
            for q in queries:
                idx, ms = ivf.search(q, top_k=args.top_k)
                ann_idx.append(idx)
                ann_ms.append(ms)
            recalls = [annthreshold.recall_at_k(ref, got, args.top_k)
                       for ref, got in zip(exact_idx, ann_idx, strict=False)]
            diffs = [annthreshold.top_k_diff(ref, got, args.top_k)
                     for ref, got in zip(exact_idx, ann_idx, strict=False)]
            sweep[str(ivf.nprobe)] = {
                "nprobe": ivf.nprobe,
                "latency_ms_mean": round(float(np.mean(ann_ms)), 3),
                "latency_ms_median": round(float(np.median(ann_ms)), 3),
                "latency_ms_p95": round(float(np.percentile(ann_ms, 95)), 3),
                "recall_at_k_mean": round(float(np.mean(recalls)), 4),
                "recall_at_k_min": round(float(np.min(recalls)), 4),
                "top_k_diff_mean": round(float(np.mean(diffs)), 3),
                "top_k_diff_total": int(sum(diffs)),
            }
        primary = str(max(1, min(args.nprobe, ivf.nlist)))
        ann_block = {
            "available": True, "method": "IVF (MiniBatchKMeans)",
            "nlist": ivf.nlist, "nprobe": int(primary),
            "fit_ms": round(ivf.fit_ms, 1),
            "sweep_nprobe": sweep,
            **sweep[primary],
            "rss_mb": _rss_mb(),
        }
    except Exception as exc:  # noqa: BLE001 — sklearn/память: причина, не выдумка
        ann_block = {"available": False,
                     "reason": f"{type(exc).__name__}: {exc}"[:300]}

    hnsw_block: dict = {"available": False, "reason": ""}
    if annthreshold.faiss_available():
        try:
            hnsw = annthreshold.FaissHNSWIndex(
                dim=matrix.shape[1], m=args.hnsw_m,
                ef_construction=args.hnsw_ef_construction,
                ef_search=args.hnsw_ef_search).fit(matrix)
            hnsw_sweep: dict[str, dict] = {}
            for ef in args.hnsw_ef_list:
                hnsw.ef_search = max(1, int(ef))
                h_idx: list[np.ndarray] = []
                h_ms: list[float] = []
                for q in queries:
                    idx, ms = hnsw.search(q, top_k=args.top_k)
                    h_idx.append(idx)
                    h_ms.append(ms)
                recalls = [annthreshold.recall_at_k(ref, got, args.top_k)
                           for ref, got in zip(exact_idx, h_idx, strict=False)]
                diffs = [annthreshold.top_k_diff(ref, got, args.top_k)
                         for ref, got in zip(exact_idx, h_idx, strict=False)]
                hnsw_sweep[str(hnsw.ef_search)] = {
                    "ef_search": hnsw.ef_search,
                    "latency_ms_mean": round(float(np.mean(h_ms)), 3),
                    "latency_ms_median": round(float(np.median(h_ms)), 3),
                    "latency_ms_p95": round(float(np.percentile(h_ms, 95)), 3),
                    "recall_at_k_mean": round(float(np.mean(recalls)), 4),
                    "recall_at_k_min": round(float(np.min(recalls)), 4),
                    "top_k_diff_mean": round(float(np.mean(diffs)), 3),
                    "top_k_diff_total": int(sum(diffs)),
                }
            primary = str(max(1, int(args.hnsw_ef_search)))
            hnsw_block = {
                "available": True, "method": "HNSW (faiss IndexHNSWFlat)",
                "M": hnsw.m, "ef_construction": hnsw.ef_construction,
                "ef_search": int(primary),
                "fit_ms": round(hnsw.fit_ms, 1),
                "sweep_ef_search": hnsw_sweep,
                **hnsw_sweep[primary],
                "rss_mb": _rss_mb(),
            }
        except Exception as exc:  # noqa: BLE001 — faiss упал: причина, не выдумка
            hnsw_block = {"available": False,
                          "reason": f"{type(exc).__name__}: {exc}"[:300]}
    else:
        hnsw_block = {
            "available": False,
            "reason": "faiss-cpu не установлен: IndexHNSWFlat недоступен",
        }

    # Повтор exact sqlite-vec с расхождением top-k: нужен результат запросов,
    # который выше уже был извлечён; пересчёт не нужен — сохранён в sv не был.
    return {
        "vectors": int(n), "dim": int(args.dim), "queries": int(len(queries)),
        "top_k": int(args.top_k),
        "generation": gen,
        "exact_numpy": exact,
        "sqlite_vec_exact": sqlite_block,
        "ann_ivf": ann_block,
        "ann_hnsw": hnsw_block,
        "rss_before_mb": rss_before,
        "rss_after_mb": _rss_mb(),
        "elapsed_sec": round(time.perf_counter() - t0, 1),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sizes", default="50000,100000,500000")
    ap.add_argument("--dim", type=int, default=384)
    ap.add_argument("--queries", type=int, default=100)
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--nlist", type=int, default=128)
    ap.add_argument("--nprobe", type=int, default=8)
    ap.add_argument("--nprobe-list", default="1,8,32,64")
    ap.add_argument("--train-size", type=int, default=50000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--hnsw-m", type=int, default=32)
    ap.add_argument("--hnsw-ef-construction", type=int, default=200)
    ap.add_argument("--hnsw-ef-search", type=int, default=64)
    ap.add_argument("--hnsw-ef-list", default="16,64,128")
    ap.add_argument("--out", default=".work/bench-ann-threshold-2026-12-28.json")
    args = ap.parse_args(argv)
    args.nprobe_list = [int(x) for x in str(args.nprobe_list).split(",") if x.strip()]
    args.hnsw_ef_list = [int(x) for x in str(args.hnsw_ef_list).split(",") if x.strip()]
    if args.hnsw_ef_search not in args.hnsw_ef_list:
        args.hnsw_ef_list.append(args.hnsw_ef_search)
    args.hnsw_ef_list.sort()

    sizes = [int(x) for x in str(args.sizes).split(",") if x.strip()]
    import importlib.util

    faiss_version = ""
    try:
        import faiss as _faiss
        faiss_version = str(getattr(_faiss, "__version__", "?"))
    except Exception:  # noqa: BLE001 — версия не обязательна
        pass
    hnswlib_present = importlib.util.find_spec("hnswlib") is not None
    qdrant_present = importlib.util.find_spec("qdrant_client") is not None
    data: dict = {
        "card": "ann-threshold-measurement",
        "date": "2026-12-31",
        "environment": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "hnswlib": hnswlib_present,
            "faiss": faiss_version or False,
            "qdrant_client": qdrant_present,
            "ann_note": (
                ("HNSW измерен через faiss-cpu " + faiss_version
                 if faiss_version else "faiss-cpu не установлен — HNSW не измерен")
                + "; hnswlib " + ("установлен" if hnswlib_present else "не установлен")
                + "; qdrant-client " + ("установлен" if qdrant_present else "не установлен")
            ),
        },
        "settings": {"sizes": sizes, "dim": args.dim, "queries": args.queries,
                     "top_k": args.top_k, "nlist": args.nlist,
                     "nprobe": args.nprobe, "nprobe_list": args.nprobe_list,
                     "hnsw_m": args.hnsw_m,
                     "hnsw_ef_construction": args.hnsw_ef_construction,
                     "hnsw_ef_search": args.hnsw_ef_search,
                     "hnsw_ef_list": args.hnsw_ef_list,
                     "seed": args.seed},
        "results": [],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    for n in sizes:
        block = _run_size(n, args)
        data["results"].append(block)
        print(f"[ann] n={n}: exact numpy {block['exact_numpy']['latency_ms_mean']} мс; "
              f"sqlite-vec {block['sqlite_vec_exact'].get('latency_ms_mean', '—')} мс; "
              f"IVF recall@10 {block['ann_ivf'].get('recall_at_k_mean', '—')} "
              f"({block['ann_ivf'].get('latency_ms_mean', '—')} мс); "
              f"HNSW recall@10 {block['ann_hnsw'].get('recall_at_k_mean', '—')} "
              f"({block['ann_hnsw'].get('latency_ms_mean', '—')} мс)", flush=True)
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
