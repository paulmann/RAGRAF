#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Пост-фильтрация абзацев после RRF (longrag-postretrieval-filtering).

Карточка 14j (arXiv:2612.39410, E-LongRAG): после гибридного RRF абзацы
переоцениваются cross-encoder'ом с адаптивным порогом
τ(q) = max(τ_min, μ_s − α·σ_s) и косинусной дедупликацией. Замер на
документных вопросах (`bench/eval_docs.yaml`, 6): три варианта —
(a) текущий порог доказательства `evidence_share=0.5`;
(б) абзацная пост-фильтрация cross-encoder (22M MiniLM) с адаптивным порогом
и дедупликацией; (в) без фильтра. Метрики: recall@5, длина промпта (символов),
задержка (мс). Без сети при отсутствии модели — вариант помечается
недоступным с причиной.

Запуск:
    python tools/measure_postretrieval_filter.py -p config/ragraf.yaml \\
        --out .work/bench-longrag-postretrieval-filtering-2026-12-29.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import evidence as ev  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

CROSS_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
TOKEN = re.compile(r"[0-9a-zа-яё_]+", re.IGNORECASE)


def paragraphs(text: str) -> list[str]:
    """Абзацы пассажа: пустая строка или одиночный перевод строки."""
    parts = [p.strip() for p in re.split(r"\n\s*\n|\n", str(text or "")) if p.strip()]
    return parts


def adaptive_threshold(scores: list[float], alpha: float = 0.5,
                       tau_min: float = 0.0) -> float:
    """τ(q) = max(τ_min, μ_s − α·σ_s)."""
    if not scores:
        return float(tau_min)
    mean = sum(scores) / len(scores)
    var = sum((s - mean) ** 2 for s in scores) / len(scores)
    return max(float(tau_min), mean - alpha * math.sqrt(var))


def _vec(text: str) -> dict[str, float]:
    toks = [t.casefold() for t in TOKEN.findall(str(text or ""))]
    out: dict[str, float] = {}
    for tok in toks:
        out[tok] = out.get(tok, 0.0) + 1.0
    norm = math.sqrt(sum(v * v for v in out.values())) or 1.0
    return {k: v / norm for k, v in out.items()}


def cosine(a: str, b: str) -> float:
    va, vb = _vec(a), _vec(b)
    if not va or not vb:
        return 0.0
    return sum(v * vb.get(k, 0.0) for k, v in va.items())


def dedup(items: list[dict], threshold: float = 0.9,
          key: str = "text") -> list[dict]:
    """Оставить первые (по порядку) абзацы, не похожие на уже взятые."""
    kept: list[dict] = []
    for item in items:
        if all(cosine(str(item.get(key) or ""), str(k.get(key) or "")) < threshold
               for k in kept):
            kept.append(item)
    return kept


def filter_by_cross_encoder(question: str, hits: list[dict], texts: dict[str, str],
                            scorer, *, alpha: float = 0.5, tau_min: float = 0.0,
                            dedup_threshold: float = 0.9) -> list[dict]:
    """Абзацы переоценены cross-encoder, порог адаптивный, дубли убраны.

    Возвращает по одному элементу на исходный хит (chunk): оставлен, если
    хотя бы один его абзац прошёл порог; score хита — лучший балл абзаца,
    `_para` — склеенные оставленные абзацы (то, что идёт в промпт).
    """
    items: list[dict] = []
    for hit_index, hit in enumerate(hits):
        cid = str(hit.get("chunk_id") or "")
        text = str(texts.get(cid) or "")
        for index, para in enumerate(paragraphs(text)):
            items.append({"hit_index": hit_index, "hit": hit,
                          "para_index": index, "text": para})
    if not items:
        return []
    pairs = [(str(question), str(it["text"])[:1200]) for it in items]
    scores = [float(s) for s in scorer(pairs)]
    for it, score in zip(items, scores, strict=False):
        it["ce_score"] = score
    tau = adaptive_threshold(scores, alpha=alpha, tau_min=tau_min)
    kept = [it for it in items if it["ce_score"] >= tau]
    kept = dedup(kept, threshold=dedup_threshold)
    by_hit: dict[int, dict] = {}
    for it in kept:
        idx = int(it["hit_index"])
        if idx not in by_hit:
            hit = dict(it["hit"])
            hit["_ce_index"] = idx
            hit["_ce_score"] = it["ce_score"]
            hit["_para"] = it["text"]
            by_hit[idx] = hit
        else:
            if it["ce_score"] > float(by_hit[idx]["_ce_score"]):
                by_hit[idx]["_ce_score"] = it["ce_score"]
            by_hit[idx]["_para"] = by_hit[idx]["_para"] + "\n" + it["text"]
    out = sorted(by_hit.values(), key=lambda h: -float(h.get("_ce_score") or 0.0))
    return out


def load_questions(path: str) -> list[dict]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out: list[dict] = []
    for q in data.get("questions") or []:
        exp = q.get("expect") or {}
        out.append({"id": str(q.get("id") or ""),
                    "question": str(q.get("question") or ""),
                    "expect": [str(p).replace("\\", "/")
                               for p in (exp.get("paths") or [])]})
    return [x for x in out if x["question"]]


def _rank(hits: list[dict], expect: list[str]) -> int:
    for i, h in enumerate(hits, 1):
        path = str(h.get("path") or "").replace("\\", "/")
        if any(e in path for e in expect):
            return i
    return 0


def _load_cross() -> tuple[object | None, str]:
    try:
        from sentence_transformers import CrossEncoder

        model = CrossEncoder(CROSS_MODEL, max_length=512)
        return model, ""
    except Exception as exc:  # noqa: BLE001 — причина названа
        return None, f"{type(exc).__name__}: {exc}"[:300]


def measure(facade: Facade, questions: list[dict], limit: int = 10,
            cross: object | None = None, cross_reason: str = "") -> dict:
    rev = facade.current_rev()
    rows: list[dict] = []
    for q in questions:
        question = q["question"]
        t0 = time.perf_counter()
        facade.evidence_share = 0.0
        facade.evidence_floor = 0.0
        res_none = facade.op_search(question, limit=limit, mode="auto")
        ms_none = (time.perf_counter() - t0) * 1000.0
        hits_none = [h for h in (res_none.get("result") or [])
                     if isinstance(h, dict) and h.get("chunk_id")]
        ids = [str(h["chunk_id"]) for h in hits_none]
        texts = facade.lexvec.chunk_texts(rev, ids) if ids else {}

        t0 = time.perf_counter()
        facade.evidence_share = 0.5
        res_share = facade.op_search(question, limit=limit, mode="auto")
        ms_share = (time.perf_counter() - t0) * 1000.0
        hits_share = [h for h in (res_share.get("result") or [])
                      if isinstance(h, dict) and h.get("chunk_id")]
        facade.evidence_share = 0.5
        facade.evidence_floor = 0.0

        ce_block: dict
        if cross is not None:
            t0 = time.perf_counter()
            hits_ce = filter_by_cross_encoder(
                question, hits_none, texts,
                lambda pairs: cross.predict(pairs))
            ms_ce = (time.perf_counter() - t0) * 1000.0
            ce_block = {
                "recall_at_5": 1 if 0 < _rank(hits_ce, q["expect"]) <= 5 else 0,
                "rank": _rank(hits_ce, q["expect"]),
                "hits": len(hits_ce),
                "prompt_chars": sum(len(str(h.get("_para") or "")) for h in hits_ce),
                "latency_ms": round(ms_ce, 1),
            }
        else:
            ce_block = {"available": False, "reason": cross_reason or "cross-encoder недоступен"}

        rows.append({
            "id": q["id"],
            "expect": q["expect"],
            "none": {
                "rank": _rank(hits_none, q["expect"]),
                "recall_at_5": 1 if 0 < _rank(hits_none, q["expect"]) <= 5 else 0,
                "hits": len(hits_none),
                "prompt_chars": sum(len(str(texts.get(str(h["chunk_id"]), "")) or "")
                                    for h in hits_none),
                "latency_ms": round(ms_none, 1),
            },
            "share_0.5": {
                "rank": _rank(hits_share, q["expect"]),
                "recall_at_5": 1 if 0 < _rank(hits_share, q["expect"]) <= 5 else 0,
                "hits": len(hits_share),
                "prompt_chars": sum(
                    len(str(texts.get(str(h["chunk_id"]), "")) or "")
                    for h in hits_share),
                "latency_ms": round(ms_share, 1),
            },
            "cross_encoder": ce_block,
        })
    n = len(rows)

    def _agg(key: str) -> dict:
        block = [r[key] for r in rows]
        avail = [b for b in block if not b.get("available") is False]
        if not avail:
            return {"available": False, "reason": block[0].get("reason", "") if block else ""}
        return {
            "recall_at_5": round(sum(b["recall_at_5"] for b in avail) / len(avail), 4),
            "hits_mean": round(sum(b["hits"] for b in avail) / len(avail), 2),
            "prompt_chars_mean": round(sum(b["prompt_chars"] for b in avail) / len(avail), 1),
            "latency_ms_mean": round(sum(float(b["latency_ms"]) for b in avail) / len(avail), 1),
        }

    return {"questions": n, "limit": limit,
            "summary": {"none": _agg("none"), "share_0.5": _agg("share_0.5"),
                        "cross_encoder": _agg("cross_encoder")},
            "rows": rows}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--eval-docs", default="bench/eval_docs.yaml")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--no-cross", action="store_true")
    ap.add_argument("--out", default=".work/bench-longrag-postretrieval-filtering-2026-12-29.json")
    args = ap.parse_args(argv)
    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    questions = load_questions(args.eval_docs)
    cross, cross_reason = ((None, "--no-cross") if args.no_cross else _load_cross())
    data = measure(facade, questions, args.limit, cross, cross_reason)
    payload = {"card": "longrag-postretrieval-filtering", "date": "2026-12-29",
               "corpus": cfg.project, "index_rev": facade.current_rev(),
               "cross_encoder": {"model": CROSS_MODEL,
                                 "available": cross is not None,
                                 "reason": cross_reason}, **data}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[longrag-filter] rev={payload['index_rev']} вопросов={data['questions']}")
    for name, block in data["summary"].items():
        print(f"  {name}: {block}")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
