#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер бюджета ответа: сколько токенов стоит штатный ответ операций чтения.

Зачем. Идея `answer-budget` (7/10, очередь идей 14j, 03.12.2026): у операций
чтения объявлен потолок токенов и поле ответа `budget {limit, used, truncated,
reason}`. Числа потолков берутся из замера, а не назначаются на глаз: этот
инструмент на фиксированных наборах (`tools/data/answer_budget_ragraf.json`,
10 вопросов; `tools/data/answer_budget_conbat.json`, 7 вопросов) вызывает пять
операций чтения (`search`, `symbol`, `code`, `callers`, `live_read`) со
штатными параметрами и считает токены JSON их результата (`tiktoken`,
`o200k_base` — тот же счёт, что в `budget.used`).

Параметры штатного вызова: `search` и `symbol` — limit 10 (как зовёт агент и
бенчмарк §4a), `code` — limit 5, `callers` — limit 200, `live_read` — окно по
умолчанию (400 строк). Для `live_read` без поля `path` берётся путь первого
совпадения символа.

Потолок (`src/ragraf/budget.py`) = максимум штатного ответа по ВСЕМ наборам,
округлённый вверх до 500 (`budget.derive_limit`). `--check` сверяет, что
потолок по-прежнему равен правилу от текущего замера: находка — потолок ниже
замеренного максимума или не равен derive_limit(максимум).

Запуск:

    python tools/measure_answer_budget.py --config config/ragraf.yaml --check
    python tools/measure_answer_budget.py --config config/ragraf.yaml \
        --dataset tools/data/answer_budget_ragraf.json \
        --dataset tools/data/answer_budget_conbat.json --format json --out out.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragraf import budget as budget_mod  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

OPS = tuple(budget_mod.BUDGET_OPS)
DEFAULT_DATASETS = (
    ROOT / "tools" / "data" / "answer_budget_ragraf.json",
    ROOT / "tools" / "data" / "answer_budget_conbat.json",
)
NL = chr(10)
BS = chr(92)


def _tokens(value) -> int:
    return budget_mod.tokens_of(value)[0]


def measure(facade, item: dict) -> dict:
    """Токены результата каждой операции на одном вопросе набора."""
    out: dict[str, object] = {"id": item["id"]}
    res = facade.op_search(item["query"], limit=10)
    out["search"] = _tokens(res.get("result"))
    sym = facade.op_symbol(item["symbol"], limit=10)
    out["symbol"] = _tokens(sym.get("result"))
    code = facade.op_code(item["symbol"])
    out["code"] = _tokens(code.get("result"))
    rows = sym.get("result") or []
    fqn = ""
    first_path = ""
    if rows and isinstance(rows[0], dict):
        fqn = str(rows[0].get("fqn") or "")
        first_path = str(rows[0].get("path") or "")
    if fqn:
        callers = facade.op_callers(fqn, limit=200)
        out["callers"] = _tokens(callers.get("result"))
        out["fqn"] = fqn
    else:
        out["callers"] = 0
        out["fqn"] = ""
    path = str(item.get("path") or first_path or "")
    live = facade.op_live_read(path) if path else {"result": None}
    out["live_read"] = _tokens(live.get("result"))
    return out


def summarize(rows: list[dict]) -> dict[str, dict]:
    stats: dict[str, dict] = {}
    for op in OPS:
        vals = sorted(int(r.get(op) or 0) for r in rows)
        n = len(vals)
        stats[op] = {
            "min": vals[0] if n else 0,
            "max": vals[-1] if n else 0,
            "mean": round(sum(vals) / n) if n else 0,
            "median": (vals[n // 2] if n % 2 else round((vals[n // 2 - 1] + vals[n // 2]) / 2))
            if n else 0,
            "n": n,
        }
    return stats


def render_markdown(summary: dict, rows: list[dict], rev: str, corpus: str) -> str:
    lines = [
        "| Операция | min | median | mean | max | Потолок | Из замера (max) |",
        "|---|---|---|---|---|---|---|",
    ]
    for op in OPS:
        st = summary[op]
        spec = budget_mod.BUDGETS.get(op) or {}
        lines.append(
            f"| `{op}` | {st['min']} | {st['median']} | {st['mean']} | {st['max']} "
            f"| {spec.get('limit')} | {spec.get('measured_max')} |"
        )
    lines += ["", f"Ревизия индекса: `{rev}`, корпуса: {corpus}, строк: {len(rows)}.", ""]
    lines.append("| Вопрос | " + " | ".join(f"`{op}`" for op in OPS) + " |")
    lines.append("|---|" + "---|" * len(OPS))
    for r in rows:
        lines.append(f"| {r['id']} | " + " | ".join(str(r.get(op)) for op in OPS) + " |")
    return NL.join(lines) + NL


def check(summary: dict) -> tuple[list[str], list[str]]:
    """(находки, замечания).

    Находка — нарушение правила: замеренный максимум выше потолка или потолок
    не равен `derive_limit` от текущего максимума (замер и потолок разошлись).
    Замечание — записанное в BUDGETS число `measured_max` отличается от замера
    (корпус вырос, ранги сдвинулись на десяток токенов): это не поломка,
    пока потолок по-прежнему равен правилу; число стоит обновить при правке.
    """
    problems: list[str] = []
    notes: list[str] = []
    for op in OPS:
        spec = budget_mod.BUDGETS.get(op)
        if not spec:
            problems.append(f"{op}: потолок не объявлен в budget.BUDGETS")
            continue
        limit = int(spec["limit"])
        top = int(summary[op]["max"])
        if top > limit:
            problems.append(
                f"{op}: замеренный максимум {top} выше потолка {limit} — "
                f"потолок устарел (derive_limit({top}) = {budget_mod.derive_limit(top)})")
        elif budget_mod.derive_limit(top) != limit:
            problems.append(
                f"{op}: потолок {limit} не равен derive_limit({top}) = "
                f"{budget_mod.derive_limit(top)} — потолок не по правилу замера")
        recorded = spec.get("measured_max")
        if recorded is not None and int(recorded) != top:
            notes.append(
                f"{op}: в budget.BUDGETS записан measured_max={recorded}, "
                f"замер дал {top} (в том же шаге 500 — потолок верен)")
    return problems, notes


def main() -> int:
    ap = argparse.ArgumentParser(description="Замер бюджета ответа операций чтения")
    ap.add_argument("--config", required=True)
    ap.add_argument("--dataset", action="append", default=None,
                    help="набор JSON; можно несколько (по умолчанию оба набора корпусов)")
    ap.add_argument("--format", choices=["markdown", "json"], default="markdown")
    ap.add_argument("--out", default="")
    ap.add_argument("--check", action="store_true",
                    help="сверить объявленные потолки с замером (код 1 при расхождении)")
    args = ap.parse_args()

    cfg_path = pathlib.Path(args.config)
    if not cfg_path.is_absolute():
        cfg_path = ROOT / cfg_path
    datasets = [pathlib.Path(p) for p in (args.dataset or DEFAULT_DATASETS)]
    # Без бюджета: замер меряет ШТАТНЫЙ ответ операции до сокращения — со
    # штатными параметрами (не full) и без обрезки потолком. У набора может
    # быть свой корпус: поле `config` в JSON набора (иначе — --config); фасад
    # строится на каждый конфиг один раз.
    facades: dict[str, Facade] = {}
    revs: dict[str, str] = {}
    all_rows: list[dict] = []
    per_dataset: dict[str, dict] = {}
    for path in datasets:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get("items") or []
        if not items:
            raise SystemExit(f"набор пуст: {path}")
        dcfg = pathlib.Path(str(data.get("config") or args.config))
        dcfg_path = dcfg if dcfg.is_absolute() else ROOT / dcfg
        key = str(dcfg_path)
        if key not in facades:
            facades[key] = Facade(load_config(dcfg_path), watch=False,
                                  telemetry=False, budget=False)
            revs[key] = str(facades[key].current_rev())
        facade = facades[key]
        rows = []
        for item in items:
            row = measure(facade, item)
            row["dataset"] = path.stem
            rows.append(row)
        per_dataset[path.stem] = summarize(rows)
        all_rows.extend(rows)

    summary = summarize(all_rows)
    rev = ", ".join(f"{pathlib.Path(k).stem}={v}" for k, v in revs.items())
    report = {
        "rev": rev,
        "datasets": [str(p) for p in datasets],
        "summary": summary,
        "by_dataset": per_dataset,
        "rows": all_rows,
        "declared": {op: budget_mod.declared(op) for op in OPS},
    }
    problems, notes = check(summary)
    report["check"] = {"ok": not problems, "problems": problems, "notes": notes}

    if args.format == "json":
        text = json.dumps(report, ensure_ascii=False, indent=2) + NL
    else:
        text = render_markdown(summary, all_rows, str(rev),
                               ", ".join(str(p.name) for p in datasets))
        for p in problems:
            text += NL + "НАХОДКА: " + p
        for n in notes:
            text += NL + "ЗАМЕЧАНИЕ: " + n
    if args.out:
        pathlib.Path(args.out).write_text(text, encoding="utf-8", newline=NL)
    print(text)
    if args.check and problems:
        print(f"[measure_answer_budget] находок: {len(problems)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
