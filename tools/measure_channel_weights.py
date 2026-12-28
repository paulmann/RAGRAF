#!/usr/bin/env python
"""Замер весов каналов по входам: lex_weight 0 / 0.4 / 1.0 для кода и документов.

Идея `channel-weights-per-inlet`, важность 8/10. Глобальный вывод «BM25 мешает»
не переносится между доменами: в статье на русских нормативах BM25 испортил
12 вопросов, на финансовых таблицах он обошёл dense, а untuned RRF может
вредить. RAGRAF FTS5 использует unicode61 без русской морфологии — отдельный
риск для русскоязычных документов.

Замер: два золотых набора — код (`bench/eval.yaml`, вопросы definition /
callpath / feature) и документы (`bench/eval_docs.yaml`, пути-эталоны). Для
каждого слоя вес лексики задаётся только своему входу (`inlets.inlet_of`):
слой «код» меняет `code.lex`, слой «документы» — `docs.lex`, второй вход
остаётся по умолчанию. Метрики: hit@k (эталонный путь в выдаче), MRR (место
первого эталона), share (доля релевантных хитов) и число хитов с множителем
роли/пути в `why`.

По умолчанию веса НЕ меняются (значения совпадают с прежними общими):
инструмент даёт числа для решения владельца.

Запуск:
    python tools/measure_channel_weights.py --config config/ragraf.yaml \
        --out .work/bench-channel-weights.json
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

from ragraf import bench as bench_mod  # noqa: E402
from ragraf import lexvec  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

LAYERS = (
    ("code", "eval.yaml"),
    ("docs", "eval_docs.yaml"),
)
DEFAULT_VARIANTS = (0.0, 0.4, 1.0)


def expected_paths(layer: str, expect: dict) -> set[str]:
    """Эталонные пути вопроса: `paths`, `path` и вызыватели (для кода)."""
    paths = {str(p) for p in (expect.get("paths") or []) if str(p or "").strip()}
    if layer == "code":
        if expect.get("path"):
            paths.add(str(expect["path"]))
        for caller in expect.get("callers") or []:
            item = bench_mod.path_of(caller)
            if item:
                paths.add(item)
    return paths


def _hits(layer: str, facade: Facade, query: str, k: int) -> list[dict]:
    if layer == "docs":
        found = facade.op_doc_search(query=query, limit=k, with_text=False)
        raw = found.get("result")
        if not isinstance(raw, dict):
            return []
        return [h for h in (raw.get("hits") or []) if isinstance(h, dict)]
    found = facade.op_search(query=query, limit=k, with_text=False)
    return [h for h in (found.get("result") or []) if isinstance(h, dict)]


def score_hits(hits: list[dict], wanted: set[str]) -> dict:
    """Показатели одного вопроса по его выдаче."""
    paths = [str(h.get("path") or "") for h in hits]
    rank = 0
    for index, path in enumerate(paths, 1):
        if path in wanted:
            rank = index
            break
    relevant = sum(1 for path in paths if path in wanted)
    return {
        "hits": len(paths),
        "rank": rank,
        "hit": 1.0 if rank else 0.0,
        "mrr": round(1.0 / rank, 4) if rank else 0.0,
        "share": round(relevant / len(paths), 4) if paths else None,
        "penalized": sum(1 for h in hits if "множитель" in str(h.get("why") or "")),
    }


def summarize(rows: list[dict]) -> dict:
    """Средние по вопросам слоя для одного варианта веса."""
    counts = len(rows)
    shares = [r["share"] for r in rows if r.get("share") is not None]
    return {
        "questions": counts,
        "hit_rate": round(sum(float(r["hit"]) for r in rows) / counts, 4) if counts else None,
        "mrr": round(sum(float(r["mrr"]) for r in rows) / counts, 4) if counts else None,
        "share": round(sum(shares) / len(shares), 4) if shares else None,
        "penalized_hits": sum(int(r.get("penalized") or 0) for r in rows),
        "rows": rows,
    }


def measure_variant(
    layer: str, questions: list[dict], facade: Facade, k: int, value: float
) -> dict:
    """Все вопросы слоя при одном весе `lex` для входа этого слоя."""
    weights = {layer: {"lex": float(value)}}
    rows: list[dict] = []
    with lexvec.override_channel_weights(weights):
        for question in questions:
            query = str(question.get("question") or question.get("id") or "")
            expect = dict(question.get("expect") or {})
            row: dict[str, Any] = {
                "id": str(question.get("id") or ""),
                "kind": str(question.get("kind") or ""),
                "query": query,
            }
            try:
                hits = _hits(layer, facade, query, k)
                row.update(score_hits(hits, expected_paths(layer, expect)))
            except Exception as exc:  # noqa: BLE001 — вопрос не роняет замер
                row.update(
                    {
                        "error": f"{type(exc).__name__}: {exc}",
                        "hit": 0.0,
                        "mrr": 0.0,
                        "share": None,
                        "penalized": 0,
                    }
                )
            rows.append(row)
    return summarize(rows)


def load_questions(root: Path, name: str) -> list[dict]:
    path = root / "bench" / name
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [q for q in (data.get("questions") or []) if isinstance(q, dict)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=str(REPO / "config" / "ragraf.yaml"))
    parser.add_argument("--out", default="")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--variants", default=",".join(str(v) for v in DEFAULT_VARIANTS))
    args = parser.parse_args()

    cfg = load_config(args.config)
    variants = [float(v) for v in args.variants.split(",") if v.strip()]
    root = Path(cfg.root)
    facade = Facade(cfg, tool="dev", telemetry=False, watch=False)
    report: dict = {
        "config": str(args.config),
        "rev": facade.current_rev(),
        "k": int(args.limit),
        "variants": variants,
        "layers": {},
    }
    for layer, name in LAYERS:
        questions = load_questions(root, name)
        if not questions:
            report["layers"][layer] = {"ok": False, "reason": f"нет вопросов в {name}"}
            continue
        by_variant = {}
        for value in variants:
            by_variant[str(value)] = measure_variant(layer, questions, facade, args.limit, value)
        report["layers"][layer] = {
            "ok": True,
            "set": name,
            "inlet": layer,
            "questions": len(questions),
            "variants": by_variant,
        }
        print(f"\n=== слой {layer}: {name}, вопросов {len(questions)} ===")
        for value in variants:
            item = by_variant[str(value)]
            print(
                f"  lex={value:<4} hit@{args.limit}={item['hit_rate']} "
                f"mrr={item['mrr']} share={item['share']} "
                f"множителей={item['penalized_hits']}"
            )
    print(f"\nревизия: {report['rev']}; k={report['k']}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"отчёт: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
