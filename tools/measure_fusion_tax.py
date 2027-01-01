"""Замер налога слияния RRF на код-корпусе и документном наборе.

Для каждого вопроса сравнивается ранг эталонного пути в гибриде с лучшим
рангом отдельного канала (лексика BM25 / вектор). Печатает per-query
`up/down/unchanged`, долю регрессий, p-значение и вывод о весах.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import bench, fusiondiag  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402


def expected_paths(layer: str, expect: dict) -> set[str]:
    paths = {str(p) for p in (expect.get("paths") or []) if str(p or "").strip()}
    if layer == "code":
        if expect.get("path"):
            paths.add(str(expect["path"]))
        for caller in expect.get("callers") or []:
            item = bench.path_of(caller)
            if item:
                paths.add(item)
    return paths


def _hits(layer: str, facade: Facade, query: str, k: int) -> list[dict]:
    if layer == "docs":
        result = facade.op_doc_search(query=query, limit=k, with_text=False)
        raw = result.get("result") if isinstance(result, dict) else {}
        return [h for h in ((raw or {}).get("hits") or []) if isinstance(h, dict)]
    result = facade.op_search(query=query, limit=k, with_text=False)
    return [h for h in (result.get("result") or []) if isinstance(h, dict)]


def measure(layer: str, set_path: Path, facade: Facade, rev: str, k: int) -> dict:
    data = yaml.safe_load(set_path.read_text(encoding="utf-8")) or {}
    questions = [q for q in (data.get("questions") or []) if isinstance(q, dict)]
    rows: list[dict] = []
    vec_available = bool(facade.embedder.available())
    for question in questions:
        query = str(question.get("question") or question.get("id") or "")
        wanted = expected_paths(layer, dict(question.get("expect") or {}))
        vector = None
        if vec_available:
            try:
                vector = facade.embedder.embed_one(query)
            except Exception:  # noqa: BLE001 — без вектора канал пуст
                vector = None
        lex = facade.lexvec.search_lexical(rev, query, limit=max(k * 4, 20))
        vec = (facade.lexvec.search_vector(rev, vector, limit=max(k * 4, 20))
               if vector else [])
        hybrid = _hits(layer, facade, query, k)
        verdict = fusiondiag.classify_fusion(
            fusiondiag.first_rank(hybrid, wanted, k),
            fusiondiag.first_rank(lex, wanted, k),
            fusiondiag.first_rank(vec, wanted, k))
        rows.append({"id": str(question.get("id") or ""), "kind": str(question.get("kind") or ""),
                     "query": query, **verdict})
    summary = fusiondiag.diagnose(rows, k=k)
    return {"set": set_path.name, "layer": layer, "questions": len(questions),
            "vector_available": vec_available, **summary}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=str(REPO / "config" / "ragraf.yaml"))
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    cfg = load_config(args.config)
    root = Path(cfg.root)
    facade = Facade(cfg, tool="dev", telemetry=False, watch=False)
    rev = facade.current_rev() or ""
    report: dict[str, Any] = {"rev": rev, "k": args.k,
                              "channel_weights": {"default": {"lex": 1.0, "vec": 1.0}},
                              "layers": {}}
    try:
        for layer, name in (("code", "eval.yaml"), ("docs", "eval_docs.yaml")):
            path = root / "bench" / name
            if not path.is_file():
                report["layers"][layer] = {"ok": False, "reason": f"нет набора {name}"}
                continue
            block = measure(layer, path, facade, rev, args.k)
            block["ok"] = True
            report["layers"][layer] = block
            print(f"\n=== {layer}: {name}, n={block['n']} ===")
            print(f"  up={block['up']} down={block['down']} unchanged={block['unchanged']} "
                  f"regression_share={block['regression_share']} "
                  f"p_sign={block['p_value_sign_ranks']} "
                  f"bootstrap_delta={block['bootstrap'].get('delta_pp')} "
                  f"ci={block['bootstrap'].get('ci95')}")
            print(f"  покрытие: {block['coverage']}; single-channel: {block['single_channel_queries']}")
            print(f"  MRR: {block['mrr']}")
            print(f"  вывод: {block['decision'].get('reason')}")
    finally:
        facade.close()
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nотчёт: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
