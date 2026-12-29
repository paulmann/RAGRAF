#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Структура документа и провенанс `doc_search` (doclayout-provenance-bench).

Карточка (arXiv:2612.38955, DocLayout-MM-RAG Bench): привязанное к
структуре извлечение и провенанс элемента. Замер на документном наборе
`bench/eval_docs.yaml` (6 вопросов): провенанс хита `op_doc_search`
(страница/раздел/строка — locator, heading_chain, kind, extraction_status,
provenance.reader), восстановимость адреса (locator → путь:строка) и
«поддерживающее свидетельство» Evidence@k (дословные фразы эталона в
сниппете/тексте выданных хитов, порог `sectioneval`). Без модели и сети.

Запуск:
    python tools/measure_doc_structure.py -p config/ragraf.yaml \\
        --out .work/bench-doclayout-provenance-2026-12-29.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import sectioneval  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

LOCATOR = re.compile(r"^(?P<path>[^:#]+)(?::(?P<start>\d+)(?:-(?P<end>\d+))?)?(?=$|#)")


def probe_provenance(hit: dict) -> dict:
    """Провенанс одного хита: что нужно для привязки свидетельства."""
    locator = str(hit.get("locator") or "")
    path = str(hit.get("path") or "")
    structure = hit.get("structure") if isinstance(hit.get("structure"), dict) else {}
    provenance = hit.get("provenance") if isinstance(hit.get("provenance"), dict) else {}
    m = LOCATOR.match(locator)
    loc_path = m.group("path") if m else ""
    start = m.group("start") if m else None
    return {
        "locator": locator,
        "kind": str(hit.get("kind") or ""),
        "has_path": bool(path),
        "locator_resolves": bool(loc_path and (loc_path == path or loc_path in path)),
        "has_lines": bool(m and m.group("start")),
        "has_heading_chain": bool(structure.get("heading_chain")),
        "has_structure_level": structure.get("level") is not None,
        "importance": structure.get("importance"),
        "reader": str(provenance.get("reader") or ""),
        "extraction_ok": str(hit.get("extraction_status") or "") == "ok",
        "version_id": bool(hit.get("version_id")),
    }


def measure(facade: Facade, questions: list[dict], limit: int = 5) -> dict:
    rows: list[dict] = []
    for q in questions:
        res = facade.op_doc_search(q["question"], limit=limit, text_width=1600)
        block = res.get("result") if isinstance(res.get("result"), dict) else {}
        hits = [h for h in (block.get("hits") or []) if isinstance(h, dict)]
        expect_paths = [str(p).replace("\\", "/") for p in q.get("expect_paths") or []]
        expect_evidence = [str(p) for p in q.get("expect_evidence") or []]
        provenance = [probe_provenance(h) for h in hits]
        rows_eval = [{"path": str(h.get("path") or ""),
                      "text": str(h.get("snippet") or "")} for h in hits]
        metrics = sectioneval.evaluate(rows_eval, expect_paths, expect_evidence, k=limit)
        rows.append({
            "id": q["id"], "question": q["question"],
            "hits": len(hits),
            "expect_paths": expect_paths,
            "provenance": provenance,
            "metrics": metrics,
        })
    total_hits = sum(r["hits"] for r in rows)
    prov_all = [p for r in rows for p in r["provenance"]]
    return {
        "questions": len(rows),
        "hits": total_hits,
        "provenance": {
            "locator_resolves": sum(1 for p in prov_all if p["locator_resolves"]),
            "has_lines": sum(1 for p in prov_all if p["has_lines"]),
            "has_heading_chain": sum(1 for p in prov_all if p["has_heading_chain"]),
            "has_structure_level": sum(1 for p in prov_all if p["has_structure_level"]),
            "extraction_ok": sum(1 for p in prov_all if p["extraction_ok"]),
            "has_version_id": sum(1 for p in prov_all if p["version_id"]),
        },
        "headers": {
            "recall_at_3": round(sum(float(r["metrics"].get("recall_at_3") or 0)
                                     for r in rows) / max(1, len(rows)), 4),
            "recall_at_5": round(sum(float(r["metrics"].get("recall_at_5") or 0)
                                     for r in rows) / max(1, len(rows)), 4),
            "evidence_at_5": round(sum(float(r["metrics"].get("evidence_at_k") or 0)
                                       for r in rows) / max(1, len(rows)), 4),
            "mrr": round(sum(float(r["metrics"].get("mrr") or 0)
                             for r in rows) / max(1, len(rows)), 4),
        },
        "rows": rows,
    }


def load_questions(path: str) -> list[dict]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out: list[dict] = []
    for q in data.get("questions") or []:
        exp = q.get("expect") or {}
        out.append({
            "id": str(q.get("id") or ""),
            "question": str(q.get("question") or ""),
            "expect_paths": [str(p).replace("\\", "/") for p in (exp.get("paths") or [])],
            "expect_evidence": [str(e) for e in (exp.get("evidence") or [])],
        })
    return [x for x in out if x["question"]]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--eval-docs", default="bench/eval_docs.yaml")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--out", default=".work/bench-doclayout-provenance-2026-12-29.json")
    args = ap.parse_args(argv)
    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    questions = load_questions(args.eval_docs)
    data = measure(facade, questions, args.limit)
    payload = {"card": "doclayout-provenance-bench", "date": "2026-12-29",
               "corpus": cfg.project, "index_rev": facade.current_rev(),
               "limit": args.limit, **data}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    p = data["provenance"]
    print(f"[doclayout] rev={payload['index_rev']} вопросов={data['questions']} "
          f"хитов={data['hits']}")
    print(f"  провенанс: locator→{p['locator_resolves']}, строки {p['has_lines']}, "
          f"heading_chain {p['has_heading_chain']}, level {p['has_structure_level']}, "
          f"extraction_ok {p['extraction_ok']}, version_id {p['has_version_id']}")
    print(f"  метрики: recall@3 {data['headers']['recall_at_3']} "
          f"recall@5 {data['headers']['recall_at_5']} "
          f"evidence@5 {data['headers']['evidence_at_5']}")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
