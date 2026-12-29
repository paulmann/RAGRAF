#!/usr/bin/env python
"""Замер профилей точности векторов f32/f16/int8/binary (vector-precision-profile).

Читает векторы активной ревизии из `vec_chunk` (только чтение; боевое
хранение не меняется), считает размер, recall@k к точному f32 и задержку
линейного сканирования для четырёх профилей. Запросы — вопросы базового
набора RAGRAF (через штатный эмбеддер) и контрольная выборка векторов самого
индекса (self-query). ANN против exact KNN — отдельная карточка
`ann-threshold-measurement`, здесь она не делается.

Запуск:
    python tools/measure_vector_precision.py -p config/ragraf.yaml \
        --questions .work/bench-questions-ragraf.json \
        --out .work/bench-vector-precision-profile-2026-12-28.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import store, vectorprecision  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402


def _load_active_vectors(cfg, rev: str) -> tuple[np.ndarray, list[str], str]:
    conn = store.connect(cfg.lexvec_db)
    try:
        store.try_load_extension(conn, "vec0")
    except Exception:  # noqa: BLE001
        pass
    rows = []
    try:
        rows = conn.execute(
            "SELECT v.chunk_id AS chunk_id, v.embedding AS embedding FROM vec_chunk v "
            "JOIN chunk_map c ON c.chunk_id = v.chunk_id AND c.rev_id = ?",
            (rev,)).fetchall()
    except Exception:  # noqa: BLE001
        rows = []
    if not rows:
        # Иной способ хранения rev_id: берём строки, чей chunk_id есть в chunk_map
        # активной ревизии, без условия на rev_id внутри vec_chunk.
        try:
            rows = conn.execute(
                "SELECT v.chunk_id AS chunk_id, v.embedding AS embedding FROM vec_chunk v "
                "WHERE v.chunk_id IN (SELECT chunk_id FROM chunk_map WHERE rev_id = ?)",
                (rev,)).fetchall()
        except Exception as exc:  # noqa: BLE001
            conn.close()
            return np.zeros((0, 384), dtype=np.float32), [], f"{type(exc).__name__}: {exc}"
    ids: list[str] = []
    vecs: list[np.ndarray] = []
    for row in rows:
        emb = row["embedding"] if hasattr(row, "keys") else row[1]
        cid = row["chunk_id"] if hasattr(row, "keys") else row[0]
        if emb is None:
            continue
        arr = np.frombuffer(bytes(emb), dtype=np.float32)
        if arr.size == 0:
            continue
        vecs.append(arr)
        ids.append(str(cid))
    conn.close()
    if not vecs:
        return np.zeros((0, 384), dtype=np.float32), [], "векторов активной ревизии нет"
    return np.stack(vecs), ids, ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--questions", default=".work/bench-questions-ragraf.json")
    ap.add_argument("--out", default=".work/bench-vector-precision-profile-2026-12-28.json")
    ap.add_argument("--label", default="ragraf")
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--self-samples", type=int, default=100)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    rev = facade.current_rev()
    matrix, ids, problem = _load_active_vectors(cfg, rev)
    data: dict = {
        "card": "vector-precision-profile",
        "date": "2026-12-28",
        "label": args.label,
        "corpus": cfg.project,
        "index_rev": rev,
        "storage": {
            "schema": "vec_chunk.embedding FLOAT[384] (sqlite-vec vec0)",
            "vectors": int(matrix.shape[0]) if matrix.ndim == 2 else 0,
            "dim": int(matrix.shape[1]) if matrix.ndim == 2 else 0,
            "active_f32_bytes": int(matrix.nbytes) if matrix.ndim == 2 else 0,
            "active_f32_mb": round(float(matrix.nbytes) / (1024 * 1024), 2) if matrix.ndim == 2 else 0.0,
            "bytes_per_vector": {p: vectorprecision.bytes_per_vector(p, int(matrix.shape[1]) if matrix.ndim == 2 else 384)
                                 for p in vectorprecision.PRECISIONS},
            "problem": problem,
        },
        "ann_note": "exact KNN vs ANN — отдельная карточка ann-threshold-measurement (planned, 6/10)",
        "results": {},
    }
    if problem or matrix.shape[0] == 0:
        print(f"[vector-precision-profile] НЕ ИЗМЕРЕНО: {problem}")
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
        return 1

    # 1. Вопросы базового набора RAGRAF: штатный эмбеддер.
    qfile = Path(args.questions)
    queries: list[np.ndarray] = []
    qids: list[str] = []
    qproblem = ""
    if qfile.exists() and facade.embedder.available():
        payload = json.loads(qfile.read_text(encoding="utf-8"))
        for q in payload.get("questions") or []:
            try:
                vec = facade.embedder.embed_one(str(q.get("query") or ""))
                if vec is not None:
                    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
                    if arr.size == matrix.shape[1]:
                        queries.append(arr)
                        qids.append(str(q.get("id") or ""))
            except Exception as exc:  # noqa: BLE001
                qproblem = f"{type(exc).__name__}: {exc}"[:200]
    else:
        qproblem = ("набор вопросов не найден" if not qfile.exists()
                    else "эмбеддер недоступен")
    if queries:
        data["results"]["questions"] = {
            "source": str(qfile), "ids": qids, "problem": qproblem,
            **vectorprecision.evaluate_precision(
                matrix, np.stack(queries), top_k=args.top_k, k=args.top_k),
        }
    else:
        data["results"]["questions"] = {"available": False, "reason": qproblem}

    # 2. Self-query: контрольная выборка векторов индекса как запросы.
    rng = np.random.default_rng(args.seed)
    n = matrix.shape[0]
    sample_n = min(max(1, args.self_samples), n)
    sample_idx = np.sort(rng.choice(n, size=sample_n, replace=False))
    self_q = matrix[sample_idx]
    data["results"]["self_sample"] = {
        "source": f"случайная выборка {sample_n} векторов индекса (seed={args.seed})",
        **vectorprecision.evaluate_precision(
            matrix, self_q, top_k=args.top_k, k=args.top_k),
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[vector-precision-profile] {cfg.project} rev={rev} "
          f"векторов {matrix.shape[0]} dim={matrix.shape[1]} "
          f"f32 {data['storage']['active_f32_mb']} МБ")
    for block, payload in data["results"].items():
        if payload.get("available") is False:
            print(f"  {block}: НЕДОСТУПНО — {payload.get('reason')}")
            continue
        print(f"  {block}: запросов {payload['queries']}")
        for p, res in payload["profiles"].items():
            print(f"    {p}: {res['bytes_per_vector']} Б/вектор, "
                  f"{res['storage_mb']} МБ, recall@{args.top_k} {res['recall_at_k']} "
                  f"hit@1 {res['hit_at_1']}, {res['latency_ms_mean']} мс/запрос")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
