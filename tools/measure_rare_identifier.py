#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Редкие идентификаторы в поиске RAGRAF (imprint-rare-identifier-recall).

Карточка 14j (arXiv:2612.30095, IMPRINT): редкие идентификаторы тонут в
mean-pooling dense-эмбеддингов. Замер: канал IDF-взвешенного точного
совпадения identifier-подобных токенов (snake_case, CamelCase, пути, числа)
поверх выдачи `op_search`: вопросы с редкими идентификаторами, recall и ранг с
каналом и без; по умолчанию канал НЕ включается.

Судья без модели: эталон — путь из `bench/eval.yaml` (`expect.path`/`paths`)
и подстроки `expect` из `.work/bench-questions-ragraf.json`.

Запуск:
    python tools/measure_rare_identifier.py -p config/ragraf.yaml \\
        --out .work/bench-rare-identifier-2026-12-29.json
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

#: identifier-подобный токен: snake_case, CamelCase, путь с «/», число ≥3 цифр.
IDENT = re.compile(
    r"[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+|"          # snake_case
    r"[A-Za-z]+(?:[A-Z][a-z0-9]+)+|"                 # CamelCase
    r"[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+|"             # путь
    r"\b\d{3,}\b")                                    # число
TOKEN = re.compile(r"[A-Za-z0-9_]+")


def extract_identifiers(text: str) -> list[str]:
    """Identifier-подобные токены вопроса (уникальные, в порядке появления)."""
    seen: list[str] = []
    for m in IDENT.finditer(str(text or "")):
        tok = m.group(0).strip(".,;:")
        if len(tok) >= 4 and tok.casefold() not in {x.casefold() for x in seen}:
            seen.append(tok)
    return seen


def idf(df: int, total: int) -> float:
    """IDF токена: log(1 + N / (1 + df)); редкий токен весит больше."""
    if total <= 0:
        return 0.0
    return round(math.log(1.0 + total / (1.0 + max(0, df))), 4)


def token_in(text: str, token: str) -> bool:
    """Точное вхождение токена как слова/части пути (без регистра)."""
    low = str(text or "").casefold()
    needle = str(token or "").casefold()
    if not needle:
        return False
    if "/" in needle:
        return needle in low
    return needle in TOKEN.findall(low) or needle in low


def rerank(hits: list[dict], scores: dict[int, float], alpha: float = 1.0) -> list[dict]:
    """Переставить хиты: base_score + alpha * idf_score (порядок стабилен)."""
    order = list(range(len(hits)))
    order.sort(key=lambda i: (-(float(hits[i].get("score") or 0.0)
                                + alpha * float(scores.get(i, 0.0))), i))
    return [hits[i] for i in order]


def load_questions(eval_path: str, json_path: str) -> list[dict]:
    items: list[dict] = []
    data = yaml.safe_load(Path(eval_path).read_text(encoding="utf-8")) or {}
    for q in data.get("questions") or []:
        exp = q.get("expect") or {}
        paths = list(exp.get("paths") or [])
        if exp.get("path"):
            paths.insert(0, str(exp["path"]))
        items.append({"id": str(q.get("id") or ""),
                      "question": str(q.get("question") or ""),
                      "expect": [str(p).replace("\\", "/") for p in paths]})
    if Path(json_path).is_file():
        payload = json.loads(Path(json_path).read_text(encoding="utf-8")) or {}
        for q in payload.get("questions") or []:
            items.append({"id": str(q.get("id") or ""),
                          "question": str(q.get("query") or q.get("ask") or ""),
                          "expect": [str(p).replace("\\", "/")
                                     for p in (q.get("expect") or [])]})
    return [x for x in items if x["question"] and x["expect"]]


def _rank_of(hits: list[dict], expect: list[str]) -> int:
    for pos, h in enumerate(hits, 1):
        path = str(h.get("path") or "").replace("\\", "/")
        if any(e in path for e in expect):
            return pos
    return 0


def channel_candidates(conn, rev: str, idents: list[str],
                       weights: dict[str, float], limit: int) -> list[dict]:
    """Кандидаты канала: чанки с точным вхождением идентификатора, вес = Σ IDF."""
    if not idents:
        return []
    found: dict[str, dict] = {}
    for token in idents:
        weight = float(weights.get(token) or 0.0)
        if weight <= 0:
            continue
        rows = conn.execute(
            "SELECT chunk_id, path, text FROM chunk_text WHERE rev_id = ? "
            "AND lower(text) LIKE ? LIMIT 400",
            (rev, f"%{token.casefold()}%")).fetchall()
        for chunk_id, path, text in rows:
            if not token_in(text, token):
                continue
            key = str(chunk_id)
            if key not in found:
                found[key] = {"chunk_id": key, "path": str(path or ""),
                              "score": 0.0, "tokens": []}
            found[key]["score"] += weight
            found[key]["tokens"].append(token)
    ordered = sorted(found.values(),
                     key=lambda item: (-item["score"], item["chunk_id"]))
    return ordered[:limit]


def measure(facade: Facade, questions: list[dict], limit: int = 10) -> dict:
    rev = facade.current_rev()
    conn = facade.lexvec.conn
    total = int(conn.execute(
        "SELECT COUNT(*) FROM chunk_text WHERE rev_id = ?", (rev,)).fetchone()[0])
    df_cache: dict[str, int] = {}

    def df_of(token: str) -> int:
        key = token.casefold()
        if key not in df_cache:
            df_cache[key] = int(conn.execute(
                "SELECT COUNT(*) FROM chunk_text WHERE rev_id = ? AND lower(text) LIKE ?",
                (rev, f"%{key}%")).fetchone()[0])
        return df_cache[key]

    rows: list[dict] = []
    for item in questions:
        idents = extract_identifiers(item["question"])
        res = facade.op_search(item["question"], limit=limit, mode="auto")
        hits = [h for h in (res.get("result") or []) if isinstance(h, dict)][:limit]
        base_rank = _rank_of(hits, item["expect"])
        weights = {t: idf(df_of(t), total) for t in idents}
        candidates = channel_candidates(conn, rev, idents, weights, limit)
        channel_rank = _rank_of(candidates, item["expect"])
        # Слияние RRF: baseline-ранг и ранг канала; k=60.
        fused: dict[str, dict] = {}
        for pos, h in enumerate(hits, 1):
            key = str(h.get("path") or "") + "#b" + str(pos)
            fused[key] = {"path": str(h.get("path") or ""),
                          "score": 1.0 / (60.0 + pos)}
        for pos, c in enumerate(candidates, 1):
            fused["c#" + c["chunk_id"]] = {
                "path": c["path"], "score": 1.0 / (60.0 + pos)}
        ranked = sorted(fused.values(), key=lambda x: -x["score"])[:limit]
        fused_rank = _rank_of(ranked, item["expect"])
        rows.append({
            "id": item["id"], "question": item["question"],
            "identifiers": idents, "idf": weights, "hits": len(hits),
            "channel_candidates": len(candidates),
            "base_rank": base_rank, "channel_rank": channel_rank,
            "fused_rank": fused_rank,
            "moved_up": bool(fused_rank and (not base_rank or fused_rank < base_rank)),
            "moved_down": bool(base_rank and (not fused_rank or fused_rank > base_rank)),
        })
    n = len(rows)

    def _share(key: str, k: int) -> float:
        return round(sum(1 for r in rows if 0 < r[key] <= k) / n, 4) if n else 0.0

    return {
        "questions": n, "limit": limit, "chunks": total,
        "with_identifiers": sum(1 for r in rows if r["identifiers"]),
        "baseline": {"at_1": _share("base_rank", 1), "at_5": _share("base_rank", 5),
                     "at_10": _share("base_rank", 10)},
        "channel": {"at_1": _share("channel_rank", 1),
                    "at_5": _share("channel_rank", 5),
                    "at_10": _share("channel_rank", 10)},
        "fused": {"at_1": _share("fused_rank", 1), "at_5": _share("fused_rank", 5),
                  "at_10": _share("fused_rank", 10)},
        "moved_up": sum(1 for r in rows if r["moved_up"]),
        "moved_down": sum(1 for r in rows if r["moved_down"]),
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--eval", default="bench/eval.yaml")
    ap.add_argument("--questions", default=".work/bench-questions-ragraf.json")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--out", default=".work/bench-rare-identifier-2026-12-29.json")
    args = ap.parse_args(argv)
    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    questions = load_questions(args.eval, args.questions)
    data = measure(facade, questions, args.limit)
    payload = {"card": "imprint-rare-identifier-recall", "date": "2026-12-29",
               "corpus": cfg.project, "index_rev": facade.current_rev(),
               "alpha": 1.0, **data}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[rare-identifier] rev={payload['index_rev']} вопросов={data['questions']} "
          f"с идентификаторами={data['with_identifiers']} chunks={data['chunks']}")
    print(f"  без канала: @1 {data['baseline']['at_1']} @5 {data['baseline']['at_5']} "
          f"@10 {data['baseline']['at_10']}")
    print(f"  канал:      @1 {data['channel']['at_1']} @5 {data['channel']['at_5']} "
          f"@10 {data['channel']['at_10']}")
    print(f"  слито RRF:  @1 {data['fused']['at_1']} @5 {data['fused']['at_5']} "
          f"@10 {data['fused']['at_10']}  выше {data['moved_up']}, ниже {data['moved_down']}")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
