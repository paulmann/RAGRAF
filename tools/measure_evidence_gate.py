#!/usr/bin/env python
"""Абляция порога доказательства evidence_share/evidence_floor.

Карточка evidence-gate-ablation: на существующем индексе RAGRAF, без правки
настроек по умолчанию, сравнить share=0 / 0.25 / 0.5 (и floor=0.2/0.3) на
документных вопросах и ручных перефразировках. Считаются: отсечённые хиты,
сколько из них были верными, recall@k/MRR/Evidence@k, а также спасение верных
хитов каналом имён и терминами глоссария.

Запуск:
    python tools/measure_evidence_gate.py -p config/ragraf.yaml \
        --out .work/bench-evidence-gate-ablation-2026-12-28.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import evidencegate, sectioneval  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

PARAPHRASES = {
    "doc-outline-passages": "чем длинный текст режется на куски по заголовкам и где у него хранится вес важности",
    "doc-ab-journal-fields": "из каких колонок состоит журнал сравнительного прогона и откуда берётся коэффициент полноты",
    "doc-ensure-entry-config": "что делать, если команда подготовки индекса споткнулась о повреждённую строку списка разработок",
    "doc-facts-erase": "как безвозвратно удалить запись из памяти с резервной копией и следом в аудите",
    "doc-facts-supersede": "как заменить устаревшее утверждение новым и каким полем помечается старое",
    "doc-contract-pin": "как зафиксированный контракт узнаёт о правке описания и где хранится снимок его хеша",
}

VARIANTS = [
    ("share_0", 0.0, 0.0),
    ("share_0.25", 0.25, 0.0),
    ("share_0.5", 0.5, 0.0),
    ("share_0.5_floor_0.2", 0.5, 0.2),
    ("share_0.5_floor_0.3", 0.5, 0.3),
]


def _search(facade: Facade, question: str, share: float, floor: float,
            limit: int) -> dict:
    facade.evidence_share = float(share)
    facade.evidence_floor = float(floor)
    res = facade.op_search(question, limit=limit, mode="auto")
    return res


def _texts(facade: Facade, rev: str, hits: list[dict]) -> dict[str, str]:
    ids = [str(h.get("chunk_id")) for h in hits if h.get("chunk_id")]
    return facade.lexvec.chunk_texts(rev, ids) if ids else {}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--eval-docs", default="bench/eval_docs.yaml")
    ap.add_argument("--questions", default=".work/bench-questions-ragraf.json")
    ap.add_argument("--out", default=".work/bench-evidence-gate-ablation-2026-12-28.json")
    ap.add_argument("--limit", type=int, default=10)
    args = ap.parse_args(argv)

    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    rev = facade.current_rev()
    eval_payload = yaml.safe_load(Path(args.eval_docs).read_text(encoding="utf-8")) or {}
    questions: list[dict] = []
    for q in eval_payload.get("questions") or []:
        expect = q.get("expect") or {}
        item = {
            "id": q.get("id"), "set": "eval_docs",
            "question": str(q.get("question") or ""),
            "expect_paths": list(expect.get("paths") or []),
            "expect_evidence": list(expect.get("evidence") or []),
        }
        questions.append(item)
        if item["id"] in PARAPHRASES:
            questions.append({
                **item, "id": f"paraphrase-{item['id']}", "set": "paraphrase",
                "question": PARAPHRASES[item["id"]],
            })
    qpath = Path(args.questions)
    if qpath.exists():
        payload = json.loads(qpath.read_text(encoding="utf-8"))
        for q in payload.get("questions") or []:
            questions.append({
                "id": q.get("id"), "set": "ragraf_questions",
                "question": str(q.get("query") or q.get("question") or ""),
                "expect_paths": list(q.get("expect") or []),
                "expect_evidence": [],
            })

    rows: list[dict] = []
    bypass = {"correct_base": 0, "by_name_correct": 0, "term_correct": 0,
              "by_name_saved_at_0.5": 0, "term_saved_at_0.5": 0}
    for q in questions:
        base = _search(facade, q["question"], 0.0, 0.0, args.limit)
        base_hits = [h for h in (base.get("result") or []) if isinstance(h, dict)]
        base_texts = _texts(facade, rev, base_hits)
        terms = [str(t) for t in (base.get("terms_terms") or [])]
        base_classes = [
            evidencegate.classify(h, base_texts, terms, q["expect_paths"], q["expect_evidence"])
            for h in base_hits
        ]
        for h, cls in zip(base_hits, base_classes, strict=False):
            if cls["correct"]:
                bypass["correct_base"] += 1
                if cls["by_name"]:
                    bypass["by_name_correct"] += 1
                if cls["term_hit"]:
                    bypass["term_correct"] += 1
        base_correct_ids = {
            str(h.get("chunk_id") or h.get("path")) for h, cls in zip(
                base_hits, base_classes, strict=False) if cls["correct"]}
        variants: dict[str, dict] = {}
        variant_hit_ids: dict[str, set[str]] = {}
        for vname, share, floor in VARIANTS:
            res = _search(facade, q["question"], share, floor, args.limit)
            hits = [h for h in (res.get("result") or []) if isinstance(h, dict)]
            texts = _texts(facade, rev, hits)
            ev_rows = [{"path": evidencegate.hit_path(h),
                        "text": evidencegate.hit_text(h, texts)} for h in hits]
            metrics = sectioneval.evaluate(
                ev_rows, q["expect_paths"], q["expect_evidence"], k=5)
            stats = dict(getattr(facade.lexvec, "last_evidence", {}) or {})
            if share <= 0:
                stats = {"share": 0.0, "floor": 0.0, "before": len(hits),
                         "kept": len(hits), "dropped": 0, "by": {}}
            hit_ids = {str(h.get("chunk_id") or h.get("path")) for h in hits}
            variant_hit_ids[vname] = hit_ids
            dropped_correct = len(base_correct_ids - hit_ids)
            variants[vname] = {
                **metrics,
                "found": bool(res.get("found")),
                "stats": stats,
                "dropped_correct_from_base_top10": dropped_correct,
                "kept_hits": len(hits),
                "saved_by_name": sum(
                    1 for h, cls in zip(base_hits, base_classes, strict=False)
                    if cls["correct"] and cls["by_name"]
                    and str(h.get("chunk_id") or h.get("path")) in hit_ids),
                "saved_by_term": sum(
                    1 for h, cls in zip(base_hits, base_classes, strict=False)
                    if cls["correct"] and cls["term_hit"]
                    and str(h.get("chunk_id") or h.get("path")) in hit_ids),
            }
        default_ids = variant_hit_ids["share_0.5"]
        for h, cls in zip(base_hits, base_classes, strict=False):
            if not cls["correct"]:
                continue
            key = str(h.get("chunk_id") or h.get("path"))
            if key not in default_ids:
                continue
            if cls["by_name"]:
                bypass["by_name_saved_at_0.5"] += 1
            if cls["term_hit"]:
                bypass["term_saved_at_0.5"] += 1
        rows.append({"id": q["id"], "set": q["set"], "question": q["question"],
                     "expect_paths": q["expect_paths"], "variants": variants})

    summary: dict[str, dict] = {}
    for vname, _, _ in VARIANTS:
        block = [r["variants"][vname] for r in rows]
        total = max(1, len(block))
        ev = [b["evidence_at_k"] for b in block if b.get("evidence_at_k") is not None]
        summary[vname] = {
            "questions": len(block),
            "recall_at_1": round(sum(b["recall_at_1"] for b in block) / total, 4),
            "recall_at_3": round(sum(b["recall_at_3"] for b in block) / total, 4),
            "recall_at_5": round(sum(b["recall_at_5"] for b in block) / total, 4),
            "mrr": round(sum(float(b["mrr"]) for b in block) / total, 4),
            "evidence_at_5": round(sum(ev) / len(ev), 4) if ev else None,
            "foreign_top1": round(sum(int(b["foreign_top1"]) for b in block) / total, 4),
            "dropped_total": int(sum(int(b["stats"].get("dropped") or 0) for b in block)),
            "kept_total": int(sum(int(b["stats"].get("kept") or 0) for b in block)),
            "dropped_correct_total": int(sum(b["dropped_correct_from_base_top10"] for b in block)),
        }
    by_set: dict[str, dict] = {}
    for r in rows:
        by_set.setdefault(r["set"], []).append(r)
    for sname, items in by_set.items():
        by_set[sname] = {"questions": len(items)}
        for vname, _, _ in VARIANTS:
            block = [r["variants"][vname] for r in items]
            total = max(1, len(block))
            ev = [b["evidence_at_k"] for b in block if b.get("evidence_at_k") is not None]
            by_set[sname][vname] = {
                "recall_at_5": round(sum(b["recall_at_5"] for b in block) / total, 4),
                "mrr": round(sum(float(b["mrr"]) for b in block) / total, 4),
                "evidence_at_5": round(sum(ev) / len(ev), 4) if ev else None,
                "dropped_total": int(sum(int(b["stats"].get("dropped") or 0) for b in block)),
                "dropped_correct_total": int(sum(b["dropped_correct_from_base_top10"] for b in block)),
            }

    data = {
        "card": "evidence-gate-ablation", "date": "2026-12-28",
        "corpus": cfg.project, "index_rev": rev, "limit": args.limit,
        "variants": [v[0] for v in VARIANTS],
        "summary": summary, "by_set": by_set,
        "bypass": bypass, "rows": rows,
        "note": ("настройки по умолчанию не менялись; переопределение жило "
                 "только на время вызова op_search"),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[evidence-gate] rev={rev} вопросов={len(rows)}")
    for vname, s in summary.items():
        print(f"  {vname}: R@5 {s['recall_at_5']} MRR {s['mrr']} "
              f"Evidence@5 {s['evidence_at_5']} dropped {s['dropped_total']} "
              f"из них верных {s['dropped_correct_total']}")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
