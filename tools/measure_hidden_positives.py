#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрытые позитивы в code-QA бенчмарках RAGRAF (hidden-positives-code-bench).

Замер по карточке 14j `hidden-positives-code-bench` (arXiv:2612.33656): в
code-retrieval бенчмарках правильные альтернативные реализации считаются
негативами, потому что эталон задан одним путём. Здесь для каждого вопроса
code-QA наборов берутся top-10 кандидатов `op_search`, и кандидат, не входящий
в эталон, но релевантный вопросу, считается «скрытым позитивом».

Судья — детерминированная эвристика (без модели), названа в отчёте полем
`judge: "heuristic"`: кандидат релевантен, если (а) содержит в тексте символ
из вопроса (`expect.symbol` или идентификатор в вопросе), ИЛИ (б) его путь
совпадает с эталонным путём (другой файл/строка того же файла), ИЛИ (в) в его
тексте не меньше двух слов вопроса, при этом длина пересечения ≥ 1 и кандидат
не документ. Эталоны не меняются: пересчёт recall — отдельная колонка.

Запуск:
    python tools/measure_hidden_positives.py -p config/ragraf.yaml \\
        --out .work/bench-hidden-positives-2026-12-29.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

WORD = re.compile(r"[^\W_]+", re.UNICODE)
STOP = set(
    "как где что это для или при без над под чем так его она оно они все уже "
    "еще если есть был была были будет который которая которое которые какой "
    "какая какие можно нужно надо очень также только ещё и в на не с по из от "
    "до за о об у к".split())
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")


def _words(text: str) -> set[str]:
    return {w.casefold() for w in WORD.findall(str(text or ""))} - STOP


def load_eval(path: str) -> list[dict]:
    """Вопросы bench/eval.yaml: id, question, expect (символ/путь/пути)."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    out: list[dict] = []
    for item in data.get("questions") or []:
        expect = item.get("expect") or {}
        paths = list(expect.get("paths") or [])
        if expect.get("path"):
            paths.insert(0, str(expect["path"]))
        out.append({
            "id": str(item.get("id") or ""),
            "question": str(item.get("question") or ""),
            "kind": str(item.get("kind") or ""),
            "symbol": str(expect.get("symbol") or ""),
            "paths": [str(p).replace("\\", "/") for p in paths],
        })
    return out


def load_json_questions(path: str) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8")) or {}
    out: list[dict] = []
    for q in data.get("questions") or []:
        out.append({
            "id": str(q.get("id") or ""),
            "question": str(q.get("query") or q.get("ask") or ""),
            "kind": "json",
            "symbol": "",
            "paths": [str(p).replace("\\", "/") for p in (q.get("expect") or [])],
        })
    return out


def is_expected(path: str, item: dict) -> bool:
    return any(exp in path for exp in item["paths"])


def _identifiers(question: str) -> set[str]:
    ids = {m.group(0).casefold() for m in IDENT.finditer(question)}
    return {x for x in ids if len(x) >= 4}


def judge_candidate(item: dict, path: str, text: str) -> dict:
    """Эвристика релевантности кандидата (без модели)."""
    qwords = _words(item["question"])
    cwords = _words(text)
    overlap = len(qwords & cwords)
    symbol = item["symbol"].casefold()
    ident_hits = [i for i in _identifiers(item["question"])
                  if i in (path + " " + text).casefold()]
    symbol_hit = bool(symbol) and symbol in (path + " " + text).casefold()
    path_hit = is_expected(path, item)
    doc = path.lower().endswith((".md", ".txt", ".rst"))
    relevant = (symbol_hit or path_hit or bool(ident_hits)
                or (overlap >= 2 and not doc))
    return {
        "relevant": bool(relevant),
        "symbol_hit": symbol_hit,
        "path_hit": path_hit,
        "ident_hits": ident_hits,
        "overlap": overlap,
        "doc": doc,
    }


def run_corpus(facade: Facade, items: list[dict], top: int = 10) -> dict:
    rev = facade.current_rev()
    rows: list[dict] = []
    for item in items:
        res = facade.op_search(item["question"], limit=top, mode="auto")
        hits = [h for h in (res.get("result") or []) if isinstance(h, dict)]
        ids = [str(h.get("chunk_id")) for h in hits if h.get("chunk_id")]
        texts = facade.lexvec.chunk_texts(rev, ids) if ids else {}
        candidates: list[dict] = []
        for rank, hit in enumerate(hits[:top], 1):
            path = str(hit.get("path") or "").replace("\\", "/")
            text = str(texts.get(str(hit.get("chunk_id") or "")) or "")
            verdict = judge_candidate(item, path, text)
            candidates.append({
                "rank": rank, "path": path, "start_line": hit.get("start_line"),
                "expected": is_expected(path, item), **verdict,
            })
        hidden = [c for c in candidates if c["relevant"] and not c["expected"]]
        in_expect = [c for c in candidates if c["expected"]]
        strict_recall = 1 if in_expect else 0
        loose_recall = 1 if (in_expect or hidden) else 0
        rows.append({
            "id": item["id"], "question": item["question"],
            "expect_paths": item["paths"],
            "strict_rank": in_expect[0]["rank"] if in_expect else 0,
            "strict_recall": strict_recall,
            "loose_rank": min([c["rank"] for c in in_expect + hidden], default=0),
            "loose_recall": loose_recall,
            "hidden_count": len(hidden),
            "hidden_ranks": [c["rank"] for c in hidden],
            "hidden_paths": [c["path"] for c in hidden][:5],
            "candidates": candidates,
        })
    n = len(rows)
    return {
        "questions": n,
        "strict_hits": sum(r["strict_recall"] for r in rows),
        "loose_hits": sum(r["loose_recall"] for r in rows),
        "strict_recall": round(sum(r["strict_recall"] for r in rows) / n, 4) if n else 0.0,
        "loose_recall": round(sum(r["loose_recall"] for r in rows) / n, 4) if n else 0.0,
        "hidden_total": sum(r["hidden_count"] for r in rows),
        "hidden_questions": sum(1 for r in rows if r["hidden_count"]),
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--eval", default="bench/eval.yaml")
    ap.add_argument("--ragraf-questions", default=".work/bench-questions-ragraf.json")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--out", default=".work/bench-hidden-positives-2026-12-29.json")
    args = ap.parse_args(argv)

    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    eval_items = load_eval(args.eval)
    json_items = (load_json_questions(args.ragraf_questions)
                  if Path(args.ragraf_questions).is_file() else [])
    result = {
        "card": "hidden-positives-code-bench", "date": "2026-12-29",
        "corpus": cfg.project, "index_rev": facade.current_rev(),
        "judge": "heuristic",
        "judge_note": ("кандидат релевантен: символ вопроса в тексте, тот же "
                       "файл, идентификатор вопроса или >=2 общих слова (не .md)"),
        "top": args.top,
        "sets": {
            "eval": run_corpus(facade, eval_items, args.top),
            "ragraf_json": run_corpus(facade, json_items, args.top),
        },
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[hidden-positives] rev={result['index_rev']} top={args.top}")
    for name, block in result["sets"].items():
        print(f"  {name}: вопросов {block['questions']} strict {block['strict_hits']} "
              f"({block['strict_recall']}) loose {block['loose_hits']} "
              f"({block['loose_recall']}) скрытых {block['hidden_total']} "
              f"в {block['hidden_questions']} вопросах")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
