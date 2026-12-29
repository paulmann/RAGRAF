#!/usr/bin/env python
"""Абляция поиска по разделам (карточка section-search-ablation, 28.12.2026).

Сравнивает на одном наборе и одной конфигурации:
  * текущие структурные чанки (порядок гибридного поиска);
  * префикс пути заголовков (буст по `heading_chain`, модель префикса);
  * отдельный section-level retrieval с голосованием (сумма голосов секции);
  * расширение соседними чанками того же документа (Evidence@k);
  * глобальный/локальный уровень `doc_search_levels` (если доступен).

Метрики: recall@1/@3/@5, MRR, Evidence@5 (есть ли фраза-свидетельство в
top-5), доля чужих документов в top-1. Настройки поиска не меняются.

Запуск:
    python tools/measure_section_search.py -p config/ragraf.yaml \
        --eval-docs bench/eval_docs.yaml \
        --questions .work/bench-questions-ragraf.json \
        --out .work/bench-section-search-ablation-2026-12-28.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import sectioneval  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402


def _load_yaml(path: Path) -> dict:
    try:
        import yaml

        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 — без PyYAML набор пропускается с причиной
        return {}


def _doc_rows(facade: Facade, rev: str) -> list[dict]:
    """Все документные чанки активной ревизии (для соседей и structure)."""
    conn = None
    try:
        conn = facade._doc_conn()  # noqa: SLF001 — читатель документного слоя
    except Exception:  # noqa: BLE001
        conn = None
    if conn is None:
        return []
    try:
        rows = conn.execute(
            "SELECT chunk_id, doc_id, path, locator, kind, text, structure_json"
            " FROM document_chunk WHERE rev_id = ?", (rev,)).fetchall()
    except Exception:  # noqa: BLE001 — слоя нет
        return []
    out: list[dict] = []
    for row in rows:
        data = dict(row) if hasattr(row, "keys") else {
            "chunk_id": row[0], "doc_id": row[1], "path": row[2],
            "locator": row[3], "kind": row[4], "text": row[5],
            "structure_json": row[6]}
        structure = {}
        try:
            structure = json.loads(str(data.get("structure_json") or "{}"))
        except Exception:  # noqa: BLE001
            structure = {}
        locator = str(data.get("locator") or "")
        start = 0
        tail = locator.rsplit(":", 1)[-1] if ":" in locator else ""
        digits = "".join(ch for ch in tail.split("-")[0] if ch.isdigit())
        if digits:
            start = int(digits)
        out.append({
            "chunk_id": data.get("chunk_id"), "path": data.get("path"),
            "start_line": start, "text": data.get("text") or "",
            "structure": structure, "kind": data.get("kind"),
        })
    return out


def _rows_from_hits(hits: list[dict], texts: dict[str, str],
                    doc_by_chunk: dict[str, dict]) -> list[dict]:
    rows: list[dict] = []
    for hit in hits:
        cid = str(hit.get("chunk_id") or "")
        doc = doc_by_chunk.get(cid) or {}
        rows.append({
            "chunk_id": cid,
            "path": hit.get("path"),
            "score": hit.get("score"),
            "text": doc.get("text") or texts.get(cid) or hit.get("snippet") or "",
            "structure": doc.get("structure") or hit.get("structure") or {},
            "start_line": doc.get("start_line") or hit.get("start_line") or 0,
        })
    return rows


def _levels_hits(facade: Facade, query: str, limit: int) -> tuple[list[dict], str]:
    try:
        res = facade.op_doc_search_levels(query, limit=limit, mode="both")
    except Exception as exc:  # noqa: BLE001
        return [], f"{type(exc).__name__}: {exc}"[:200]
    if not res.get("found"):
        return [], str(res.get("error") or "пусто")
    result = res.get("result") or {}
    local = (result.get("local") or {}).get("hits") or []
    paths = []
    rows: list[dict] = []
    for hit in local:
        rows.append({"chunk_id": hit.get("chunk_id"), "path": hit.get("path"),
                     "text": "", "structure": {}, "score": hit.get("score")})
        paths.append(hit.get("path"))
    global_block = result.get("global") or {}
    return rows, ("" if rows or global_block else "локальный уровень пуст")


def _run_set(facade: Facade, rev: str, name: str, questions: list[dict],
             limit: int) -> dict:
    doc_all = _doc_rows(facade, rev)
    doc_by_chunk = {str(r.get("chunk_id")): r for r in doc_all}
    variants = {k: [] for k in ("current", "heading_prefix", "section_vote",
                                "neighbor_expansion", "levels")}
    rows_out: list[dict] = []
    for q in questions:
        question = q.get("question") or q.get("query") or q.get("ask") or ""
        expect = q.get("expect_paths") or q.get("expect") or []
        evidence = q.get("expect_evidence") or []
        res = facade.op_search(question, limit=limit, mode="auto")
        hits = [h for h in (res.get("result") or []) if isinstance(h, dict)]
        ids = [str(h.get("chunk_id") or "") for h in hits]
        texts = facade.lexvec.chunk_texts(rev, ids) if ids else {}
        current = _rows_from_hits(hits, texts, doc_by_chunk)
        variants["current"].append(
            sectioneval.evaluate(current, expect, evidence, k=5))
        boosted = sectioneval.heading_boost(current, question)
        variants["heading_prefix"].append(
            sectioneval.evaluate(boosted, expect, evidence, k=5))
        voted = sectioneval.section_vote(current)
        variants["section_vote"].append(
            sectioneval.evaluate(voted, expect, evidence, k=5))
        expanded = sectioneval.neighbor_rows(current[:limit], doc_all, radius=1)
        variants["neighbor_expansion"].append(
            sectioneval.evaluate(expanded, expect, evidence, k=5))
        lrows, lreason = _levels_hits(facade, question, min(limit, 20))
        if lreason:
            variants["levels"].append({
                "rank": 0, "recall_at_1": 0, "recall_at_3": 0,
                "recall_at_5": 0, "mrr": 0.0, "evidence_at_k": None,
                "foreign_top1": 1, "levels_reason": lreason})
        else:
            # Уровни отдают локальные хиты без текста; оценка — по путям.
            ev = sectioneval.evaluate(
                [{"path": r.get("path"), "text": ""} for r in lrows], expect, None, k=5)
            variants["levels"].append(ev)
        rows_out.append({
            "id": q.get("id"), "question": question, "expect": expect,
            "current": variants["current"][-1],
            "heading_prefix": variants["heading_prefix"][-1],
            "section_vote": variants["section_vote"][-1],
            "neighbor_expansion": variants["neighbor_expansion"][-1],
            "levels": variants["levels"][-1],
        })
    return {
        "questions": len(questions),
        "variants": {name_: sectioneval.summarize(list_) for name_, list_ in variants.items()},
        "rows": rows_out,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--eval-docs", default="bench/eval_docs.yaml")
    ap.add_argument("--questions", default=".work/bench-questions-ragraf.json")
    ap.add_argument("--scribe-config", default="config/md.scribe.yaml")
    ap.add_argument("--scribe-questions", default=".work/bench-questions-scribe.json")
    ap.add_argument("--out", default=".work/bench-section-search-ablation-2026-12-28.json")
    ap.add_argument("--label", default="ragraf")
    ap.add_argument("--limit", type=int, default=20)
    args = ap.parse_args()

    specs: list[dict] = []
    cfg_path = Path(args.project)
    cfg = load_config(str(cfg_path))
    facade = Facade(cfg, watch=False)
    rev = facade.current_rev()
    eval_path = Path(args.eval_docs)
    if eval_path.exists():
        yml = _load_yaml(eval_path)
        qs = []
        for q in yml.get("questions") or []:
            expect = q.get("expect") or {}
            qs.append({
                "id": q.get("id"), "question": q.get("question"),
                "expect_paths": expect.get("paths") or [],
                "expect_evidence": expect.get("evidence") or [],
            })
        if qs:
            specs.append({"name": f"{cfg.project}:eval_docs", "facade": facade,
                          "rev": rev, "questions": qs})
    qfile = Path(args.questions)
    if qfile.exists():
        payload = json.loads(qfile.read_text(encoding="utf-8"))
        qs = [{"id": q.get("id"), "question": q.get("query") or q.get("ask"),
               "expect_paths": q.get("expect") or [], "expect_evidence": []}
              for q in payload.get("questions") or []]
        if qs:
            specs.append({"name": f"{cfg.project}:{qfile.stem}", "facade": facade,
                          "rev": rev, "questions": qs})

    scribe_cfg = Path(args.scribe_config)
    scribe_q = Path(args.scribe_questions)
    if scribe_cfg.exists() and scribe_q.exists():
        try:
            scfg = load_config(str(scribe_cfg))
            sfacade = Facade(scfg, watch=False)
            srev = sfacade.current_rev()
            if srev:
                payload = json.loads(scribe_q.read_text(encoding="utf-8"))
                qs = [{"id": q.get("id"), "question": q.get("query") or q.get("ask"),
                       "expect_paths": q.get("expect") or [], "expect_evidence": []}
                      for q in payload.get("questions") or []]
                if qs:
                    specs.append({"name": f"{scfg.project}:{scribe_q.stem}",
                                  "facade": sfacade, "rev": srev, "questions": qs})
        except Exception as exc:  # noqa: BLE001 — чужой корпус необязателен
            specs.append({"name": "MD.Scribe:unavailable",
                          "error": f"{type(exc).__name__}: {exc}"[:200]})

    suites: dict = {}
    for spec in specs:
        if "error" in spec:
            suites[spec["name"]] = {"available": False, "reason": spec["error"]}
            continue
        suites[spec["name"]] = _run_set(
            spec["facade"], spec["rev"], spec["name"], spec["questions"], args.limit)

    data = {
        "card": "section-search-ablation",
        "date": "2026-12-28",
        "label": args.label,
        "corpus": cfg.project,
        "index_rev": rev,
        "limit": args.limit,
        "variants_note": (
            "текущие структурные чанки — порядок op_search; префикс заголовков — "
            "буст по heading_chain (не переиндексация); section-level — голос "
            "секции суммой обратных рангов; соседние чанки — расширение по "
            "document_chunk; doc_search_levels — локальный уровень (mode=both)"),
        "suites": suites,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[section-search-ablation] {cfg.project} rev={rev}")
    for sname, suite in suites.items():
        if suite.get("available") is False:
            print(f"  {sname}: НЕДОСТУПНО — {suite.get('reason')}")
            continue
        print(f"  {sname}: вопросов {suite['questions']}")
        for vname, res in suite["variants"].items():
            print(f"    {vname}: R@1 {res['recall_at_1']} @3 {res['recall_at_3']} "
                  f"@5 {res['recall_at_5']} MRR {res['mrr']} "
                  f"Evidence@5 {res['evidence_at_k']} чужих@1 {res['foreign_top1']}")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
