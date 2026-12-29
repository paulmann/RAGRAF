#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер: сколько пассажей оставлять в контексте ответа (идея evidence-averaging-second-passage).

Зачем. NQ/TriviaQA, десять моделей 1.5B–72B (arXiv:2612.36181): замена филлера
вторым релевантным, но более слабым пассажем СНИЖАЛА вероятность правильного
ответа — модель усредняет свидетельства, а не складывает. Здесь проверяется,
проявляется ли это в штатном `op_answer`: один и тот же набор вопросов
прогоняется при `max_passages` 1 / 2 / 5 / 8, ответы оцениваются рубрикой без
модели (`generate.run_rubric`: поведение, обязательные факты, цитаты).

Набор. Сценарии `bench/answer_rubric.yaml` (6: 3 ответных и 3 отказа) плюс
определения из `bench/eval.yaml` (вид `definition`: обязательный факт — имя
символа, допустимый источник — путь эталона, минимум цитат 1). Наборы не
правятся: эталоны заморожены. Дубль вопроса (одинаковый текст) не удваивается.

Офлайн-режим. `--answers-from <json>` пересчитывает сводку по сохранённым
генерациям (файл `--out` прошлого прогона) без сети и без модели — для
повторяемости и тестов.

Ограничение честности: один прогон, одна модель, небольшой набор — числа
сравнимы только между собой на одной ревизии индекса и одном наборе.

Запуск:

    python tools/measure_answer_passages.py --config config/ragraf.yaml \\
        --out .work/measure-answer-passages.json
    python tools/measure_answer_passages.py --config config/ragraf.yaml \\
        --answers-from .work/measure-answer-passages.json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragraf import generate as gen  # noqa: E402

DEFAULT_RUBRIC = ROOT / "bench" / "answer_rubric.yaml"
DEFAULT_EVAL = ROOT / "bench" / "eval.yaml"
DEFAULT_PASSAGES = (1, 2, 5, 8)
DEFAULT_LIMIT = 5
DEFAULT_MODE = "auto"
NL = chr(10)


def _read_json(path: pathlib.Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _read_yaml(path: pathlib.Path):
    """YAML-набор (bench/eval.yaml); PyYAML в стеке проекта."""
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _norm_question(text: str) -> str:
    return " ".join(str(text or "").casefold().split())


def scenarios_from_eval(eval_data: dict) -> list[dict]:
    """Definition-вопросы eval.yaml как сценарии ответа (эталон — символ и путь)."""
    out: list[dict] = []
    for item in eval_data.get("questions") or []:
        if str(item.get("kind") or "") != "definition":
            continue
        expect = item.get("expect") or {}
        symbol = str(expect.get("symbol") or "").strip()
        path = str(expect.get("path") or "").strip()
        question = str(item.get("question") or "").strip()
        if not question or not symbol or not path:
            continue
        out.append({
            "id": "eval-" + str(item.get("id") or ""),
            "question": question,
            "expect_behavior": "answer",
            "required_facts": [symbol],
            "allowed_sources": [path],
            "min_citations": 1,
            "note": f"эталон из bench/eval.yaml: символ {symbol}, путь {path}",
            "stratum": "normal",
        })
    return out


def build_scenarios(rubric_data: dict, eval_data: dict) -> tuple[dict, list[str]]:
    """Рубрика замера: сценарии рубрики + определения eval.yaml без дублей."""
    scenarios = [dict(item) for item in rubric_data.get("scenarios") or []]
    seen = {_norm_question(item["question"]) for item in scenarios}
    skipped: list[str] = []
    for item in scenarios_from_eval(eval_data):
        key = _norm_question(item["question"])
        if key in seen:
            skipped.append(item["id"])
            continue
        seen.add(key)
        scenarios.append(item)
    data = {
        "schema": gen.RUBRIC_SCHEMA,
        "fixed_at": str(rubric_data.get("fixed_at") or ""),
        "source": ("bench/answer_rubric.yaml + definition bench/eval.yaml"),
        "scenarios": scenarios,
    }
    return data, skipped


def record_of(scenario_id: str, response: dict, k: int) -> dict:
    """Ответ op_answer в запись рубрики плюс след контекста для сравнения."""
    result = response.get("result") if isinstance(response.get("result"), dict) else {}
    error = str(response.get("error") or "")
    code = str(result.get("code") or "")
    if not code and error:
        code = error.split(":", 1)[0].strip()
    trace = response.get("served_context") or []
    trace = trace if isinstance(trace, list) else []
    ratio = None
    if len(trace) >= 2:
        s1 = trace[0].get("score")
        s2 = trace[1].get("score")
        if isinstance(s1, (int, float)) and isinstance(s2, (int, float)) and float(s1) > 0:
            ratio = round(float(s2) / float(s1), 4)
    return {
        "id": scenario_id,
        "k": int(k),
        "text": str(result.get("text") or result.get("answer") or ""),
        "citations": list(result.get("citations") or []),
        "invented": list(result.get("invented") or []),
        "absent": bool(result.get("absent")),
        "code": code,
        "found": bool(response.get("found")),
        "passages": list(result.get("passages") or []),
        "passage_count": response.get("passages"),
        "second_score_ratio": ratio,
        "prompt_chars": result.get("prompt_chars"),
        "faithfulness": response.get("faithfulness") or {},
        "llm": response.get("llm") or {},
    }


def run_live(cfg_path: str, rubric_data: dict, passages: tuple[int, ...],
             limit: int, mode: str, out_path: str) -> dict:
    """Живой прогон: op_answer по каждому k на одной ревизии индекса."""
    from ragraf.config import load as load_config
    from ragraf.facade import Facade

    cfg = load_config(cfg_path)
    fc = Facade(cfg, tool="measure_answer_passages", telemetry=False, watch=False)
    rev = fc.current_rev()
    answers: dict[str, list[dict]] = {}
    summaries: dict[str, dict] = {}
    for k in passages:
        records: list[dict] = []
        for scenario in rubric_data["scenarios"]:
            response = fc.op_answer(scenario["question"], mode=mode,
                                    limit=limit, max_passages=k)
            records.append(record_of(scenario["id"], response, k))
        answers[str(k)] = records
        evaluated = gen.run_rubric(rubric_data, {"answers": records})
        summaries[str(k)] = evaluated
    payload = {
        "schema": 1,
        "index_rev": rev,
        "settings": {"limit": limit, "mode": mode, "passages": list(passages)},
        "scenarios": len(rubric_data["scenarios"]),
        "answers": answers,
        "evaluations": summaries,
    }
    _write(out_path, payload, summaries, passages)
    return payload


def _write(out_path: str, payload: dict, summaries: dict, passages: tuple[int, ...]) -> None:
    """Записать JSON замера (ответы + оценки)."""
    data = {
        "schema": 1,
        "index_rev": payload.get("index_rev") or "",
        "settings": payload.get("settings") or {"passages": list(passages)},
        "scenarios": payload.get("scenarios"),
        "answers": payload.get("answers") or {},
        "evaluations": summaries,
    }
    target = pathlib.Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8",
                      newline="\n")


def evaluate_saved(rubric_data: dict, saved: dict) -> dict[str, dict]:
    """Оценка сохранённых генераций по рубрике (без сети и модели)."""
    out: dict[str, dict] = {}
    answers = saved.get("answers") or {}
    for key, records in answers.items():
        if not isinstance(records, list):
            continue
        out[str(key)] = gen.run_rubric(rubric_data, {"answers": records})
    return out


def compare(summaries: dict[str, dict], baseline: str = "1") -> dict:
    """Сравнить долю прохождения каждого k с базовым k (по пройденным вопросам)."""
    base_rows = {row["id"]: row for row in (summaries.get(baseline) or {}).get("rows") or []}
    out: dict[str, dict] = {}
    for key in sorted(summaries, key=lambda x: int(x) if str(x).isdigit() else 0):
        rows = {row["id"]: row for row in (summaries.get(key) or {}).get("rows") or []}
        improved = sorted(i for i in rows if rows[i].get("passed") and not base_rows.get(i, {}).get("passed"))
        regressed = sorted(i for i in rows if not rows[i].get("passed") and base_rows.get(i, {}).get("passed"))
        same = sorted(set(rows) & set(base_rows)) 
        out[str(key)] = {
            "improved": improved,
            "regressed": regressed,
            "unchanged": sorted(i for i in same if i not in improved and i not in regressed),
        }
    return out


def format_report(summaries: dict[str, dict], comparisons: dict, rev: str,
                  passages: tuple[int, ...]) -> str:
    lines: list[str] = []
    if rev:
        lines.append(f"[measure_answer_passages] rev={rev} k={','.join(str(p) for p in passages)}")
    for key in sorted(summaries, key=lambda x: int(x) if str(x).isdigit() else 0):
        summary = summaries.get(key, {}).get("summary") or {}
        judged = summary.get("judged") or 0
        passed = summary.get("passed") or 0
        share = summary.get("pass_share")
        share_text = f"{share:.3f}" if isinstance(share, (int, float)) else "n/a"
        cmp = comparisons.get(str(key)) or {}
        lines.append(
            f"k={key}: прошло {passed}/{judged} ({share_text}); "
            f"ответных {summary.get('correct_refusals')}/{summary.get('refusals_expected')} отказов, "
            f"ложных отказов {summary.get('false_refusals')}, "
            f"недоступно {summary.get('unavailable')}; "
            f"лучше k=1: {cmp.get('improved') or []}, хуже: {cmp.get('regressed') or []}")
    return NL.join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "config" / "ragraf.yaml"))
    parser.add_argument("--rubric", default=str(DEFAULT_RUBRIC))
    parser.add_argument("--eval", default=str(DEFAULT_EVAL))
    parser.add_argument("--passages", default=",".join(str(p) for p in DEFAULT_PASSAGES))
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    parser.add_argument("--mode", default=DEFAULT_MODE, choices=("auto", "code", "docs"))
    parser.add_argument("--out", default=str(ROOT / ".work" / "measure-answer-passages.json"))
    parser.add_argument("--answers-from", default="",
                        help="JSON прошлого прогона: пересчитать сводку без сети")
    parser.add_argument("--format", default="text", choices=("text", "json"))
    args = parser.parse_args(argv)

    rubric_data, problems = gen.load_rubric(args.rubric)
    if problems:
        print("рубрика не прошла схему: " + "; ".join(problems[:20]), file=sys.stderr)
        return 2
    eval_data = {}
    eval_path = pathlib.Path(args.eval)
    if eval_path.is_file():
        try:
            eval_data = _read_yaml(eval_path)
        except Exception as exc:  # noqa: BLE001 — набор eval вспомогательный
            print(f"eval.yaml не прочитан: {type(exc).__name__}: {exc}", file=sys.stderr)
            eval_data = {}
    full_rubric, skipped = build_scenarios(rubric_data, eval_data)
    for item in full_rubric["scenarios"]:
        if item.get("expect_behavior") not in gen.EXPECT_BEHAVIOURS or item.get("stratum") not in gen.STRATA:
            print(f"собранный сценарий {item.get('id')!r} вне схемы рубрики", file=sys.stderr)
            return 2

    passages = tuple(int(x) for x in str(args.passages).replace(" ", "").split(",") if x)
    if args.answers_from:
        saved = _read_json(pathlib.Path(args.answers_from))
        summaries = evaluate_saved(full_rubric, saved)
        rev = str(saved.get("index_rev") or "")
        comparisons = compare(summaries)
        print(format_report(summaries, comparisons, rev, passages))
        if args.format == "json":
            print(json.dumps({"summaries": {k: v.get("summary") for k, v in summaries.items()},
                              "compare": comparisons, "skipped_eval": skipped},
                             ensure_ascii=False, indent=2))
        return 0

    payload = run_live(args.config, full_rubric, passages, args.limit, args.mode, args.out)
    summaries = payload["evaluations"]
    comparisons = compare(summaries)
    print(format_report(summaries, comparisons, str(payload.get("index_rev") or ""), passages))
    if skipped:
        print("дубли вопросов из eval пропущены: " + ", ".join(skipped))
    print(f"файл: {pathlib.Path(args.out)}")
    if args.format == "json":
        print(json.dumps({"summaries": {k: v.get("summary") for k, v in summaries.items()},
                          "compare": comparisons, "skipped_eval": skipped},
                         ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
