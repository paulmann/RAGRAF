#!/usr/bin/env python
"""Замер контекстных слоёв эмбеддинга на документном корпусе RAGRAF.

Карточка contextual-embedding-layer-eval: текущая модель
paraphrase-multilingual-MiniLM-L12-v2 (384d) против:
  * late chunking — контекстный префикс чанка (путь + цепочка заголовков);
  * ConTra-префикс запроса и документа (инструкция без переобучения);
  * combined — late-префикс + ConTra.
pplx-embed-v2-context-0.6B/int8 в кэше модели не найден — названо
недоступным, числа не выдумываются. Боевой эмбеддер и настройки не меняются.

Запуск:
    python tools/measure_contextual_embedding.py -p config/ragraf.yaml \
        --eval-docs bench/eval_docs.yaml --out \
        .work/bench-contextual-embedding-eval-2026-12-28.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import contextualeval  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402


def _load_yaml(path: Path) -> dict:
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _doc_chunks(facade: Facade, rev: str, limit: int = 0) -> list[dict]:
    conn = facade._doc_conn()  # noqa: SLF001 — читатель документного слоя
    rows = conn.execute(
        "SELECT chunk_id, path, locator, kind, text, structure_json"
        " FROM document_chunk WHERE rev_id = ? ORDER BY path, locator, chunk_id",
        (rev,)).fetchall()
    out: list[dict] = []
    for row in rows:
        item = dict(row)
        structure = item.get("structure_json") or "{}"
        try:
            structure = json.loads(str(structure))
        except Exception:  # noqa: BLE001
            structure = {}
        out.append({
            "chunk_id": str(item.get("chunk_id") or ""),
            "path": str(item.get("path") or ""),
            "locator": str(item.get("locator") or ""),
            "kind": str(item.get("kind") or ""),
            "text": str(item.get("text") or ""),
            "structure": structure,
        })
    return out[:limit] if limit else out


def _embed_variant(facade: Facade, texts: list[str]) -> tuple[np.ndarray, dict]:
    started = time.perf_counter()
    vectors = facade.embedder.embed(texts)
    elapsed = (time.perf_counter() - started) * 1000.0
    matrix = contextualeval.normalize_vectors(vectors)
    return matrix, {
        "texts": len(texts),
        "elapsed_ms": round(elapsed, 1),
        "ms_per_text": round(elapsed / max(1, len(texts)), 3),
        "backend": facade.embedder.last_backend_fingerprint,
        "index_bytes": int(matrix.nbytes),
        "index_mb": round(float(matrix.nbytes) / 1048576.0, 2),
    }


def _query_vectors(facade: Facade, queries: list[str]) -> tuple[np.ndarray, dict]:
    started = time.perf_counter()
    vectors = facade.embedder.embed(queries)
    elapsed = (time.perf_counter() - started) * 1000.0
    matrix = contextualeval.normalize_vectors(vectors)
    return matrix, {
        "queries": len(queries),
        "elapsed_ms": round(elapsed, 1),
        "ms_per_query": round(elapsed / max(1, len(queries)), 3),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--eval-docs", default="bench/eval_docs.yaml")
    ap.add_argument("--out",
                    default=".work/bench-contextual-embedding-eval-2026-12-28.json")
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--limit-chunks", type=int, default=0)
    args = ap.parse_args(argv)

    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    rev = facade.current_rev()
    chunks = _doc_chunks(facade, rev, args.limit_chunks)
    yml = _load_yaml(Path(args.eval_docs))
    questions = [{
        "id": q.get("id"),
        "question": str(q.get("question") or ""),
        "expect_paths": list((q.get("expect") or {}).get("paths") or []),
        "evidence": list((q.get("expect") or {}).get("evidence") or []),
    } for q in (yml.get("questions") or [])]

    data: dict = {
        "card": "contextual-embedding-layer-eval",
        "date": "2026-12-28",
        "corpus": cfg.project,
        "index_rev": rev,
        "model": cfg.embedding.model,
        "dim": int(cfg.embedding.dim),
        "chunks": len(chunks),
        "questions": len(questions),
        "top_k": args.top_k,
        "pplx_embed": {
            "available": False,
            "reason": ("модель pplx-embed-v2-context-0.6B/int8 не найдена в кэше "
                       "RAGRAF_MODEL_CACHE; загрузка не запускалась, числа статьи "
                       "не подменяют замер"),
        },
        "variants": {},
        "rows": {},
    }
    if not chunks or not questions:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8", newline="\n")
        print("[contextual-embedding-eval] НЕ ИЗМЕРЕНО: нет чанков или вопросов")
        return 1

    variants = {
        "baseline": (chunks, [q["question"] for q in questions]),
        "late_chunking_prefix": (
            [dict(c, text=contextualeval.late_text(c)) for c in chunks],
            [q["question"] for q in questions]),
        "contra_query_prefix": (
            chunks, [contextualeval.contra_query(q["question"]) for q in questions]),
        "contra_doc_and_query": (
            [dict(c, text=contextualeval.contra_doc_text(c)) for c in chunks],
            [contextualeval.contra_query(q["question"]) for q in questions]),
    }
    for name, (docs, queries) in variants.items():
        matrix, doc_meta = _embed_variant(facade, [c["text"] for c in docs])
        qmatrix, q_meta = _query_vectors(facade, queries)
        rows = []
        for qi, q in enumerate(questions):
            idx = contextualeval.rank_scores(matrix, qmatrix[qi], args.top_k)
            ev = contextualeval.evaluate_one(
                docs, idx, q["expect_paths"], q["evidence"], args.top_k)
            rows.append({"id": q["id"], "question": q["question"], **ev})
        data["variants"][name] = {
            "summary": contextualeval.summarize(rows, args.top_k),
            "embedding": doc_meta,
            "query_embedding": q_meta,
        }
        data["rows"][name] = rows
        print(f"[contextual] {name}: hit@1 {data['variants'][name]['summary']['hit_at_1']} "
              f"Doc@{args.top_k} {data['variants'][name]['summary']['document_at_k']} "
              f"Evidence@{args.top_k} {data['variants'][name]['summary']['evidence_at_k']} "
              f"MRR {data['variants'][name]['summary']['mrr']}", flush=True)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
