"""Диагностика налога слияния: гибрид против лучшего отдельного канала.

Идея `fusion-tax-diagnostic` (Habr 1127324, arXiv:2610.30612 Fusion Tax):
RRF может поставить релевантный пассаж ниже, чем он стоял в лучшем из двух
каналов (лексика BM25 или вектор). Здесь чистые функции: ранг эталона в
канале, классификация `up/down/unchanged`, сводка с p-значением и вывод о
весах по измеренному балансу, а не по общему совету.
"""
from __future__ import annotations

from typing import Any

from . import bench


def first_rank(hits: list[Any], wanted: set[str], k: int = 5) -> int | None:
    """Первый ранг (1..k) эталонного пути среди уникальных путей выдачи."""
    seen: set[str] = set()
    rank = 0
    for hit in hits or []:
        path = str(hit.get("path") if isinstance(hit, dict) else getattr(hit, "path", ""))
        if not path or path in seen:
            continue
        seen.add(path)
        rank += 1
        if rank > int(k):
            break
        if path in wanted:
            return rank
    return None


def classify_fusion(hybrid_rank: int | None, lexical_rank: int | None,
                    vector_rank: int | None) -> dict:
    """Сравнить ранг гибрида с лучшим рангом лексики/вектора."""
    available = [r for r in (lexical_rank, vector_rank)
                 if isinstance(r, int) and r > 0]
    best_rank = min(available) if available else None
    if best_rank is None:
        best_channel = ""
    elif lexical_rank == best_rank and vector_rank == best_rank:
        best_channel = "both"
    elif lexical_rank == best_rank:
        best_channel = "lexical"
    else:
        best_channel = "vector"
    if best_rank is None:
        direction = "up" if hybrid_rank else "unchanged"
    elif hybrid_rank is None:
        direction = "down"
    elif hybrid_rank < best_rank:
        direction = "up"
    elif hybrid_rank > best_rank:
        direction = "down"
    else:
        direction = "unchanged"
    return {
        "hybrid_rank": hybrid_rank, "lexical_rank": lexical_rank,
        "vector_rank": vector_rank, "best_rank": best_rank,
        "best_channel": best_channel, "direction": direction,
        "delta": ((int(hybrid_rank) - int(best_rank))
                  if hybrid_rank is not None and best_rank is not None else None),
    }


def _mrr(rows: list[dict], key: str) -> float:
    values = [1.0 / r[key] for r in rows if isinstance(r.get(key), int) and r[key] > 0]
    return round(sum(values) / len(rows), 4) if rows else 0.0


def diagnose(rows: list[dict], k: int = 5) -> dict:
    """Сводка по вопросам: up/down/unchanged, регрессии, p, баланс каналов."""
    items = [r for r in (rows or []) if isinstance(r, dict)]
    up = sum(1 for r in items if r.get("direction") == "up")
    down = sum(1 for r in items if r.get("direction") == "down")
    unchanged = sum(1 for r in items if r.get("direction") == "unchanged")
    n = len(items)
    lex_hits = sum(1 for r in items if r.get("lexical_rank"))
    vec_hits = sum(1 for r in items if r.get("vector_rank"))
    hyb_hits = sum(1 for r in items if r.get("hybrid_rank"))
    only_lex = [str(r.get("id") or "") for r in items
                if r.get("lexical_rank") and not r.get("vector_rank")]
    only_vec = [str(r.get("id") or "") for r in items
                if r.get("vector_rank") and not r.get("lexical_rank")]
    single = [str(r.get("id") or "") for r in items
              if bool(r.get("lexical_rank")) != bool(r.get("vector_rank"))]
    base_rows = [{"id": str(r.get("id") or ""), "kind": "doc", "split": "dev",
                  "verdict": "hit" if r.get("best_rank") else "miss"} for r in items]
    cur_rows = [{"id": str(r.get("id") or ""), "kind": "doc", "split": "dev",
                 "verdict": "hit" if r.get("hybrid_rank") else "miss"} for r in items]
    bootstrap = (bench.paired_bootstrap(base_rows, cur_rows, split="all")
                 if n >= 2 else {"error": "мало вопросов для bootstrap"})
    sign = (bench.paired_sign_test(base_rows, cur_rows, split="all")
            if n >= 1 else {"p_value": 1.0})
    summary = {
        "n": n, "k": int(k),
        "up": up, "down": down, "unchanged": unchanged,
        "regression_share": round(down / n, 4) if n else None,
        "regression_ids": [str(r.get("id") or "") for r in items
                           if r.get("direction") == "down"],
        "single_channel_queries": single,
        "only_lexical": only_lex, "only_vector": only_vec,
        "coverage": {"lexical": lex_hits, "vector": vec_hits, "hybrid": hyb_hits},
        "mrr": {"lexical": _mrr(items, "lexical_rank"),
                "vector": _mrr(items, "vector_rank"),
                "hybrid": _mrr(items, "hybrid_rank"),
                "best_channel": round(sum(
                    1.0 / r["best_rank"] for r in items
                    if isinstance(r.get("best_rank"), int) and r["best_rank"] > 0
                ) / n, 4) if n else 0.0},
        "p_value_sign_ranks": round(bench.sign_test_pvalue(up, down), 6),
        "paired_test": {"sign": sign.get("p_value"), "up": sign.get("up"),
                        "down": sign.get("down"), "unchanged": sign.get("unchanged")},
        "bootstrap": {key: bootstrap.get(key) for key in
                      ("delta_pp", "ci95", "significant", "n_pairs", "error")},
        "rows": items,
    }
    summary["decision"] = recommend_weights(summary)
    return summary


def recommend_weights(summary: dict, current: dict[str, float] | None = None) -> dict:
    """Решение о весах по измеренному балансу, а не по общему совету."""
    weights = {"lex": 1.0, "vec": 1.0}
    if current:
        weights.update({key: float(value) for key, value in current.items()
                        if key in weights})
    coverage = summary.get("coverage") or {}
    n = int(summary.get("n") or 0)
    if n and not coverage.get("vector"):
        return {"change": False, "weights": weights,
                "reason": "векторный канал не дал попаданий: менять веса вслепую нельзя"}
    mrr = summary.get("mrr") or {}
    lex_mrr, vec_mrr = float(mrr.get("lexical") or 0.0), float(mrr.get("vector") or 0.0)
    balance = round(lex_mrr - vec_mrr, 4)
    regressions = float(summary.get("regression_share") or 0.0)
    if regressions <= 0.10 and abs(balance) < 0.15:
        return {"change": False, "weights": weights,
                "balance_mrr": balance,
                "reason": "каналы близки по MRR, доля регрессий не больше 10 % — веса не меняем"}
    if abs(balance) < 0.15:
        return {"change": False, "weights": weights, "balance_mrr": balance,
                "reason": "каналы близки по MRR — вес не перекашиваем без доказательства пользы"}
    if balance > 0:
        proposed = dict(weights, lex=round(weights.get("lex", 1.0) * 1.2, 3),
                        vec=round(weights.get("vec", 1.0) * 0.8, 3))
        reason = "лексика сильнее по MRR; предложение проверить отдельным прогоном"
    else:
        proposed = dict(weights, lex=round(weights.get("lex", 1.0) * 0.8, 3),
                        vec=round(weights.get("vec", 1.0) * 1.2, 3))
        reason = "вектор сильнее по MRR; предложение проверить отдельным прогоном"
    return {"change": False, "proposed": proposed, "weights": weights,
            "balance_mrr": balance,
            "reason": reason + " (в этом выпуске веса по умолчанию не меняются)"}
