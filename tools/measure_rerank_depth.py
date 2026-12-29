#!/usr/bin/env python
"""Замер глубины реранка 20/50/100 после гибридного RRF (rerank-depth-and-cost).

Сравнивает на одном наборе и одной конфигурации:
  * без реранка (порядок гибридного RRF на глубине D);
  * дешёвый feature-реранк без модели (имя, плотность, позиция — `rerank.py`);
  * cross-encoder `cross-encoder/ms-marco-MiniLM-L-6-v2` из sentence-transformers,
    если модель доступна (иначе вариант назван недоступным с причиной).

Метрики: recall@1/@3/@5, MRR, top-6, задержка на вопрос. Ничего не
включается по умолчанию. Запуск:

    python tools/measure_rerank_depth.py -p config/ragraf.yaml \
        --questions .work/bench-questions-ragraf.json \
        --out .work/bench-rerank-depth-and-cost-2026-12-28.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import rerank  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

CROSS_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


def _load_cross_encoder() -> tuple[object | None, str]:
    try:
        from sentence_transformers import CrossEncoder

        model = CrossEncoder(CROSS_MODEL, max_length=512)
        return model, ""
    except Exception as exc:  # noqa: BLE001 — отсутствие модели/сети названо
        return None, f"{type(exc).__name__}: {exc}"[:300]


def _metrics_for(hits: list[dict], expect: list[str]) -> tuple[dict, int]:
    paths = [str(h.get("path") or "") for h in hits]
    rank = rerank.rank_of_paths(paths, expect)
    m = rerank.metrics([rank])
    # Для одного вопроса metrics даёт доли 0/1; берём ранг отдельно.
    return m, rank


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--questions", default=".work/bench-questions-ragraf.json")
    ap.add_argument("--out", default=".work/bench-rerank-depth-and-cost-2026-12-28.json")
    ap.add_argument("--label", default="ragraf")
    ap.add_argument("--depths", default="20,50,100")
    ap.add_argument("--mode", default="auto")
    ap.add_argument("--no-cross", action="store_true")
    args = ap.parse_args()

    payload = json.loads(Path(args.questions).read_text(encoding="utf-8"))
    questions = payload.get("questions") or []
    depths = [int(x) for x in args.depths.split(",") if x.strip()]
    max_depth = max(depths)
    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    rev = facade.current_rev()
    cross, cross_reason = ((None, "--no-cross") if args.no_cross
                           else _load_cross_encoder())

    collected: dict[int, dict[str, list[int]]] = {
        d: {"no_rerank": [], "feature": [], "cross_encoder": []} for d in depths
    }
    lat: dict[int, dict[str, list[float]]] = {
        d: {"no_rerank": [], "feature": [], "cross_encoder": []} for d in depths
    }
    cross_pairs = 0
    rows: list[dict] = []

    for q in questions:
        original = q["query"]
        started = time.perf_counter()
        # Чистое гибридное RRF-слияние без порога доказательства и без
        # буфера обрезки op_search: на этом корпусе op_search отдаёт ~39
        # уникальных путей, и глубина 50/100 им не достигалась бы.
        query_vector = None
        try:
            if facade.embedder.available():
                query_vector = facade.embedder.embed_one(original)
        except Exception:  # noqa: BLE001 — без вектора гибрид остаётся лексическим
            query_vector = None
        raw_hits = facade.lexvec.search_hybrid(
            rev, original, query_vector, limit=max_depth,
            question=original, evidence_share=0.0, evidence_floor=0.0)
        search_ms = (time.perf_counter() - started) * 1000.0
        hits = [{
            "chunk_id": h.chunk_id, "path": h.path, "start_line": h.start_line,
            "end_line": h.end_line, "source_kind": h.source_kind,
            "score": h.score, "why": h.why,
        } for h in raw_hits]
        ids = [str(h.get("chunk_id") or "") for h in hits]
        texts = facade.lexvec.chunk_texts(rev, ids) if ids else {}
        row_q = {"id": q.get("id"), "query": original, "hits": len(hits),
                 "search_ms": round(search_ms, 1), "depths": {}}
        for depth in depths:
            cand = hits[:depth]
            expect = q.get("expect") or []
            # no rerank
            t0 = time.perf_counter()
            base_rank = rerank.rank_of_paths([str(h.get("path") or "") for h in cand], expect)
            lat[depth]["no_rerank"].append((time.perf_counter() - t0) * 1000.0)
            collected[depth]["no_rerank"].append(base_rank)
            # feature rerank
            t0 = time.perf_counter()
            feat = rerank.feature_rerank(cand, texts, original)
            feat_ms = (time.perf_counter() - t0) * 1000.0
            lat[depth]["feature"].append(feat_ms)
            feat_rank = rerank.rank_of_paths([str(h.get("path") or "") for h in feat], expect)
            collected[depth]["feature"].append(feat_rank)
            entry = {"no_rerank": base_rank, "feature": feat_rank,
                     "feature_ms": round(feat_ms, 2)}
            # cross-encoder
            if cross is not None and cand:
                t0 = time.perf_counter()
                pairs = [(original, str(texts.get(str(h.get("chunk_id") or ""), ""))[:1500])
                         for h in cand]
                try:
                    scores = cross.predict(pairs)
                    order = sorted(range(len(cand)), key=lambda i: -float(scores[i]))
                    ce = [cand[i] for i in order]
                    ce_rank = rerank.rank_of_paths(
                        [str(h.get("path") or "") for h in ce], expect)
                except Exception as exc:  # noqa: BLE001
                    ce_rank = 0
                    entry["cross_error"] = f"{type(exc).__name__}: {exc}"[:200]
                    cross_reason = entry["cross_error"]
                    cross = None
                ce_ms = (time.perf_counter() - t0) * 1000.0
                cross_pairs += len(pairs)
                lat[depth]["cross_encoder"].append(ce_ms)
                collected[depth]["cross_encoder"].append(ce_rank)
                entry["cross_encoder"] = ce_rank
                entry["cross_ms"] = round(ce_ms, 2)
            row_q["depths"][str(depth)] = entry
        rows.append(row_q)

    depths_out: dict = {}
    for depth in depths:
        d_out: dict = {}
        for variant in ("no_rerank", "feature", "cross_encoder"):
            ranks = collected[depth][variant]
            if variant == "cross_encoder" and cross is None and not ranks:
                d_out[variant] = {"available": False,
                                  "reason": cross_reason or "cross-encoder недоступен"}
                continue
            m = rerank.metrics(ranks)
            times = lat[depth][variant]
            m["latency_ms_mean"] = round(sum(times) / len(times), 2) if times else 0.0
            m["latency_ms_total"] = round(sum(times), 2)
            d_out[variant] = m
        depths_out[str(depth)] = d_out

    data = {
        "card": "rerank-depth-and-cost",
        "date": "2026-12-28",
        "label": args.label,
        "corpus": cfg.project,
        "index_rev": rev,
        "questions_file": str(args.questions),
        "questions": len(questions),
        "mode": args.mode,
        "depths": depths,
        "cross_encoder": {
            "model": CROSS_MODEL,
            "available": cross is not None and cross_reason == "",
            "reason": cross_reason,
            "pairs_scored": cross_pairs,
        },
        "existing_second_pass": {
            "card": "rerank-second-pass",
            "status": "planned rev 3 — в коде не реализована; сравнение с ней невозможно",
        },
        "results": depths_out,
        "rows": rows,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[rerank-depth-and-cost] {cfg.project} rev={rev} вопросов {len(questions)} mode={args.mode}")
    for depth, variants in depths_out.items():
        print(f"  глубина {depth}")
        for name, res in variants.items():
            if res.get("available") is False:
                print(f"    {name}: НЕДОСТУПНО — {res.get('reason')}")
                continue
            print(f"    {name}: recall@1 {res['recall_at']['1']} @3 {res['recall_at']['3']} "
                  f"@5 {res['recall_at']['5']} MRR {res['mrr']} top6 {res['top6']} "
                  f"ms {res['latency_ms_mean']}")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
