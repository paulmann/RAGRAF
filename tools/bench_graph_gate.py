#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер гейта графового канала: 10 вопросов трёх типов на корпусе CONBAT.

Зачем. Идея `graph-justification-gate` (7/10, 19.07.2026) требует проверки на
10 вопросах трёх типов: один факт / цепочка / сводка по корпусу — со
сравнением top-1 и латентности ПО ТИПАМ, а не средним по всем. Набор —
`tools/data/graph_gate_conbat.json` (CONBAT_BSL_WIZARD_1_91, rev-0024).

Что измеряется по каждому вопросу:

  * решение гейта (`op_route_question`): question_kind, graph.decision,
    graph_skipped.reason, graph.walk (длина пути, узлы), время решения;
  * плоский канал (`op_search` limit 10): путь первого хита (top-1) и время;
  * графовый канал: для цепочки — достигнут ли ожидаемый fqn обходом и с
    какого хопа (время — решение с обходом); для единого факта граф НЕ
    звался (skipped, 0 мс, причина названа); для сводки — назван ли канал
    сообществ и карты (обход рёбер не выполнялся).

Правило вывода — по типам: отдельные строки single_fact / chain / summary,
без усреднения разных типов в одно число.

Запуск:

    python tools/bench_graph_gate.py --dataset tools/data/graph_gate_conbat.json
    python tools/bench_graph_gate.py --dataset tools/data/graph_gate_conbat.json \\
        --format json --out .work/logs/graph_gate.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragraf import routing  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

TYPES = ("single_fact", "chain", "summary")
NL = chr(10)


def _first_path(result) -> str:
    if isinstance(result, list) and result and isinstance(result[0], dict):
        return str(result[0].get("path") or result[0].get("file") or "")
    return ""


def measure(facade, item: dict) -> dict:
    qtype = str(item.get("type") or "")
    question = str(item.get("question") or "")
    entity = str(item.get("entity") or "")
    row: dict = {"id": item.get("id"), "type": qtype, "question": question}

    t0 = time.perf_counter()
    route = facade.op_route_question(question, entity=entity)
    row["route_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
    res = route.get("result") or {}
    graph = res.get("graph") or {}
    walk = graph.get("walk") or {}
    skipped = route.get("graph_skipped") or {}
    row["kind"] = res.get("question_kind") or ""
    row["gate_decision"] = graph.get("decision") or ""
    row["gate_ops"] = list(graph.get("ops") or [])
    row["graph_called"] = bool(graph.get("decision") == "used")
    row["graph_skipped_reason"] = skipped.get("reason") or ""
    row["walk_found"] = bool(walk.get("found"))
    row["walk_path_length"] = int(walk.get("path_length") or 0)
    row["walk_count"] = int(walk.get("count") or 0)

    t0 = time.perf_counter()
    search = facade.op_search(question, limit=10)
    row["flat_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
    first = _first_path(search.get("result"))
    row["flat_top1"] = first
    expect_path = str(item.get("expect_path") or "")
    if expect_path and qtype in ("single_fact", "chain"):
        row["flat_top1_hit"] = expect_path in first
    else:
        row["flat_top1_hit"] = None

    if qtype == "chain":
        expect_fqn = str(item.get("expect_fqn") or "")
        nodes = walk.get("nodes") or []
        level = None
        for node in nodes:
            if str(node.get("fqn") or "") == expect_fqn:
                level = int(node.get("level") or 0)
                break
        row["graph_hit"] = level is not None
        row["graph_hit_level"] = level
        row["graph_ms"] = row["route_ms"]
    elif qtype == "single_fact":
        row["graph_hit"] = None
        row["graph_hit_level"] = None
        row["graph_ms"] = 0.0 if row["gate_decision"] == "skipped" else row["route_ms"]
    else:
        expect_channel = str(item.get("expect_channel") or "")
        row["graph_hit"] = expect_channel in (graph.get("ops") or [])
        row["graph_hit_level"] = None
        row["graph_ms"] = row["route_ms"]

    row["gate_ok"] = row["kind"] == qtype and (
        (qtype == "single_fact" and row["gate_decision"] == "skipped"
         and len(row["gate_ops"]) == 0
         and row["graph_skipped_reason"] == "single fact, chain length 0")
        or (qtype == "chain" and row["gate_decision"] == "used" and bool(graph.get("walk")))
        or (qtype == "summary" and row["gate_decision"] == "used"
            and not graph.get("walk") and len(row["gate_ops"]) > 0)
    )
    return row


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 1) if values else 0.0


def summarize(rows: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for qtype in TYPES:
        block = [r for r in rows if r["type"] == qtype]
        n = len(block)
        flat_hits = [r for r in block if r.get("flat_top1_hit") is True]
        flat_scored = [r for r in block if r.get("flat_top1_hit") is not None]
        graph_hits = [r for r in block if r.get("graph_hit") is True]
        levels = [int(r["graph_hit_level"]) for r in block
                  if r.get("graph_hit_level") is not None]
        skipped = sum(1 for r in block if r["gate_decision"] == "skipped")
        out[qtype] = {
            "n": n,
            "gate_ok": sum(1 for r in block if r.get("gate_ok")),
            "graph_called": sum(1 for r in block if r.get("graph_called")),
            "graph_skipped": skipped,
            "flat_top1": f"{len(flat_hits)}/{len(flat_scored)}" if flat_scored else "—",
            "flat_ms_mean": _mean([r["flat_ms"] for r in block]),
            "graph_hit": f"{len(graph_hits)}/{n}" if n else "—",
            "graph_level_mean": _mean([float(x) for x in levels]) if levels else "—",
            "graph_ms_mean": _mean([r["graph_ms"] for r in block]),
            "route_ms_mean": _mean([r["route_ms"] for r in block]),
        }
    return out


def render_markdown(summary: dict, rows: list[dict], rev: str, name: str) -> str:
    lines = [
        "| Тип | n | гейт верен | плоский top-1 | плоский мс | граф | граф мс | решение мс |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for qtype in TYPES:
        s = summary[qtype]
        if qtype == "single_fact":
            graph = f"не звался ({s['graph_skipped']}/{s['n']} skipped)"
        elif qtype == "chain":
            graph = f"цель достигнута {s['graph_hit']}, средний хоп {s['graph_level_mean']}"
        else:
            graph = f"канал назван {s['graph_hit']}"
        lines.append(
            f"| `{qtype}` | {s['n']} | {s['gate_ok']}/{s['n']} | {s['flat_top1']} "
            f"| {s['flat_ms_mean']} | {graph} | {s['graph_ms_mean']} | {s['route_ms_mean']} |"
        )
    lines += ["", f"Корпус: {name}, ревизия: `{rev}`.", ""]
    lines.append("| Вопрос | тип | гейт | решение | длина пути | узлов | плоский top-1 | плоский мс | решение мс |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        lines.append(
            f"| {r['id']} | {r['type']} | {r['gate_decision']} | "
            f"{'да' if r.get('graph_hit') else ('—' if r.get('graph_hit') is None else 'нет')} | "
            f"{r.get('walk_path_length') or '—'} | {r.get('walk_count') or '—'} | "
            f"{r.get('flat_top1') or '—'} | {r['flat_ms']} | {r['route_ms']} |"
        )
    return NL.join(lines) + NL


def main() -> int:
    ap = argparse.ArgumentParser(description="Замер гейта графового канала по типам вопросов")
    ap.add_argument("--dataset",
                    default=str(ROOT / "tools" / "data" / "graph_gate_conbat.json"))
    ap.add_argument("--config", default="")
    ap.add_argument("--format", choices=["markdown", "json"], default="markdown")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    path = pathlib.Path(args.dataset)
    data = json.loads(path.read_text(encoding="utf-8"))
    questions = data.get("questions") or []
    if not questions:
        raise SystemExit("набор пуст: замер невозможен")
    cfg_path = pathlib.Path(args.config or str(data.get("config") or ""))
    if not cfg_path.is_absolute():
        cfg_path = ROOT / cfg_path
    cfg = load_config(cfg_path)
    facade = Facade(cfg, watch=False, telemetry=False)
    rows = [measure(facade, item) for item in questions]
    summary = summarize(rows)
    report = {
        "corpus": data.get("name", ""),
        "dataset": str(path),
        "rev": facade.current_rev(),
        "rules": {"hop_budget": routing.GRAPH_HOP_BUDGET,
                  "question_kinds": list(routing.QUESTION_KINDS)},
        "summary": summary,
        "rows": rows,
    }
    if args.format == "json":
        text = json.dumps(report, ensure_ascii=False, indent=2) + NL
    else:
        text = render_markdown(summary, rows, str(report["rev"]), str(report["corpus"]))
    if args.out:
        pathlib.Path(args.out).write_text(text, encoding="utf-8", newline=NL)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
