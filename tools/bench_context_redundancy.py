#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Замер избыточности контекста ответа (идея redundancy-control-context, QMMR).

Зачем. QMMR (arXiv:2612.28510): в контекст должно попадать релевантное И
минимально избыточное — near-duplicates (копии файлов, переводы, повторные
прогоны) тратят окно модели. Этот инструмент отвечает числом на два вопроса:

  A. Доля near-duplicate хитов в top-k выдачи `op_search`: сколько хитов
     дублируют ранее найденный (косинус по `vec_chunk` ≥ порога, либо тот же
     путь с перекрытием строк, либо Jaccard слов без векторов) и сколько
     символов текста окно теряет на них. `op_search` уже схлопывает выдачу до
     одного чанка на путь, поэтому same-path дубли ожидаются нулём — это
     проверяется, а не предполагается.
  B. `--answer-compare`: живой `op_answer` при `max_passages` 1/2/5/8 с
     контролем избыточности (атрибут фасада `passage_dedup`) и без него —
     доля прохождения по рубрике без модели (`generate.run_rubric`), средняя
     длина промпта и число пассажей.

Запуск:

    python tools/bench_context_redundancy.py --config config/ragraf.yaml \\
        --out .work/bench-redundancy-ragraf.json
    python tools/bench_context_redundancy.py --config config/conbat_bsl_wizard_1_91.yaml \\
        --eval "" --queries "версия прошивки|политика разряда" \\
        --out .work/bench-redundancy-conbat.json
    python tools/bench_context_redundancy.py --config config/ragraf.yaml \\
        --answer-compare --out .work/bench-redundancy-answers.json

Ограничение: доли считаются на одном корпусе и одном наборе вопросов; косинус
берётся из сохранённых векторов чанков только своей ревизии (чужой ревизии
вектор в `vec_chunk` не привязывается к чанку и не читается).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ragraf import generate as gen  # noqa: E402
from ragraf import redundancy as red  # noqa: E402

DEFAULT_K = 10
DEFAULT_PASSAGES = "1,2,5,8"
NL = chr(10)


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def _read_yaml(path: pathlib.Path):
    import yaml

    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def load_questions(eval_path: str, json_path: str, queries: str) -> list[tuple[str, str]]:
    """Вопросы замера: definition+feature из eval.yaml, JSON-набор, строки через `|`."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(qid: str, question: str) -> None:
        q = str(question or "").strip()
        if not q or q in seen:
            return
        seen.add(q)
        out.append((str(qid or f"q{len(out) + 1}"), q))

    if eval_path and pathlib.Path(eval_path).is_file():
        data = _read_yaml(pathlib.Path(eval_path))
        for item in data.get("questions") or []:
            add(str(item.get("id") or ""), str(item.get("question") or ""))
    if json_path and pathlib.Path(json_path).is_file():
        data = json.loads(pathlib.Path(json_path).read_text(encoding="utf-8"))
        items = data.get("questions") if isinstance(data, dict) else data
        for item in items or []:
            if isinstance(item, dict):
                add(str(item.get("id") or ""),
                    str(item.get("query") or item.get("question") or item.get("ask") or ""))
    for chunk in str(queries or "").split("|"):
        if chunk.strip():
            add(f"q{len(out) + 1}", chunk.strip())
    return out


def measure_corpus(fc, questions: list[tuple[str, str]], k: int,
                   threshold: float = red.DUPLICATE_COSINE) -> dict:
    """Часть A: избыточность в top-k выдачи `op_search` и срез контекста."""
    rev = fc.current_rev()
    rows: list[dict] = []
    total_hits = 0
    same_path = 0
    overlapping = 0
    flagged_hits = 0
    pairs = 0
    cos_ge = 0
    chars_before = 0
    chars_after = 0
    examples: list[dict] = []
    for qid, question in questions:
        res = fc.op_search(question, limit=k, mode="auto")
        hits = [h for h in (res.get("result") or [])
                if isinstance(h, dict) and h.get("chunk_id")][:max(1, int(k))]
        texts = {str(h["chunk_id"]): fc.lexvec._chunk_text(rev, str(h["chunk_id"]))
                 for h in hits}
        vectors = red.load_vectors(fc.lexvec.conn, [str(h["chunk_id"]) for h in hits])
        # Кандидаты для замера — ВСЕ хиты top-k (без потолка MAX_PASSAGES
        # пассажей отбора), иначе срез 8 смешался бы с контролем избыточности.
        cands = [{"chunk_id": str(h["chunk_id"]), "path": h.get("path"),
                  "start_line": h.get("start_line"), "end_line": h.get("end_line"),
                  "text": texts.get(str(h["chunk_id"]), "")} for h in hits]
        kept, dropped = red.select_distinct(cands, len(cands) or 1, vectors,
                                            threshold=threshold)
        flagged: set[int] = set()
        for i in range(len(hits)):
            vi = vectors.get(str(hits[i]["chunk_id"]))
            wi = red.words(texts.get(str(hits[i]["chunk_id"]), ""))
            for j in range(i):
                pairs += 1
                if hits[i].get("path") == hits[j].get("path"):
                    same_path += 1
                    si, ei = hits[i].get("start_line"), hits[i].get("end_line")
                    sj, ej = hits[j].get("start_line"), hits[j].get("end_line")
                    if None not in (si, ei, sj, ej) and si <= ej and sj <= ei:
                        overlapping += 1
                        flagged.add(i)
                vj = vectors.get(str(hits[j]["chunk_id"]))
                value = red.cosine(vi, vj)
                if value is not None:
                    if value >= float(threshold):
                        cos_ge += 1
                        flagged.add(i)
                        if len(examples) < 12:
                            examples.append({
                                "question": qid, "cosine": round(value, 3),
                                "kept": hits[j].get("path"), "dup": hits[i].get("path")})
                elif vi is None and vj is None:
                    wj = red.words(texts.get(str(hits[j]["chunk_id"]), ""))
                    if red.jaccard(wi, wj) >= red.JACCARD_FALLBACK:
                        flagged.add(i)
        before = sum(len(str(texts.get(str(h["chunk_id"])) or "")) for h in hits)
        after = sum(len(str(item.get("text") or "")) for item in kept)
        chars_before += before
        chars_after += after
        total_hits += len(hits)
        flagged_hits += len(flagged)
        rows.append({"id": qid, "ans": question, "hits": len(hits),
                     "duplicates": len(flagged), "duplicate_rank": sorted(i + 1 for i in flagged),
                     "chars_before": before, "chars_after": after,
                     "dropped_by_select": [{"rank": d["rank"], "path": d["path"],
                                            "dup_of_rank": d["dup_of_rank"],
                                            "by": d["by"]} for d in dropped]})
    return {
        "index_rev": rev,
        "questions": len(questions),
        "k": int(k),
        "threshold": float(threshold),
        "hits": total_hits,
        "pairs": pairs,
        "same_path_pairs": same_path,
        "overlapping_chunk_pairs": overlapping,
        "cosine_pairs_ge_threshold": cos_ge,
        "duplicate_hits": flagged_hits,
        "duplicate_share": (flagged_hits / total_hits) if total_hits else 0.0,
        "chars_before": chars_before,
        "chars_after": chars_after,
        "chars_saved_share": ((chars_before - chars_after) / chars_before)
        if chars_before else 0.0,
        "examples": examples,
        "rows": rows,
    }


def answer_compare(fc, rubric_data: dict, passages: tuple[int, ...], limit: int,
                   mode: str, threshold: float) -> dict:
    """Часть B: живой op_answer с dedup и без — рубрика, длина промпта, пассажи."""
    map_mod = _load("measure_answer_passages")
    out: dict = {"modes": {}}
    for label, dedup in (("dedup", True), ("nodedup", False)):
        fc.passage_dedup = dedup
        records: list[dict] = []
        prompt_chars: list[int] = []
        passage_counts: list[int] = []
        dropped_total = 0
        for k in passages:
            for scenario in rubric_data["scenarios"]:
                response = fc.op_answer(scenario["question"], mode=mode,
                                        limit=limit, max_passages=k)
                rec = map_mod.record_of(scenario["id"] + f"@k{k}", response, k)
                rec["id"] = scenario["id"]
                records.append(rec)
                if isinstance(rec.get("prompt_chars"), (int, float)):
                    prompt_chars.append(int(rec["prompt_chars"]))
                if isinstance(rec.get("passage_count"), int):
                    passage_counts.append(int(rec["passage_count"]))
                red_info = response.get("redundancy") or {}
                dropped_total += len(red_info.get("dropped") or [])
        summaries: dict[str, dict] = {}
        for k in passages:
            subset = [r for r in records if r.get("k") == k]
            summaries[str(k)] = gen.run_rubric(rubric_data, {"answers": subset})
        out["modes"][label] = {
            "summaries": summaries,
            "mean_prompt_chars": (sum(prompt_chars) / len(prompt_chars))
            if prompt_chars else None,
            "mean_passages": (sum(passage_counts) / len(passage_counts))
            if passage_counts else None,
            "dropped_total": dropped_total,
            "answers": records,
        }
    return out


def format_report(data: dict, part: str) -> str:
    lines: list[str] = []
    if part == "A":
        share = data["duplicate_share"] * 100
        lines.append(
            f"[redundancy] rev={data['index_rev']} вопросы={data['questions']} "
            f"k={data['k']} порог cos={data['threshold']}")
        lines.append(
            f"хитов {data['hits']}, пар {data['pairs']}: same_path {data['same_path_pairs']}, "
            f"перекрытие строк {data['overlapping_chunk_pairs']}, "
            f"cos≥{data['threshold']} {data['cosine_pairs_ge_threshold']}")
        lines.append(
            f"дубликатов {data['duplicate_hits']}/{data['hits']} ({share:.1f} %); "
            f"текст top-k {data['chars_before']} → после среза {data['chars_after']} "
            f"симв. (сэкономлено {data['chars_saved_share'] * 100:.1f} %)")
        for ex in data.get("examples") or []:
            lines.append(
                f"  пример: {ex['question']} cos={ex['cosine']} {ex['kept']} ← {ex['dup']}")
        return NL.join(lines)
    for label in ("dedup", "nodedup"):
        mode = data["modes"][label]
        lines.append(
            f"{label}: снято дубликатов {mode['dropped_total']}, "
            f"средний промпт {round(mode['mean_prompt_chars'] or 0)} симв., "
            f"среднее пассажей {round(mode['mean_passages'] or 0, 2)}")
        for k, ev in sorted(mode["summaries"].items(), key=lambda kv: int(kv[0])):
            s = ev["summary"]
            lines.append(
                f"  k={k}: прошло {s['passed']}/{s['judged']} "
                f"({s['pass_share']:.3f}), ложных отказов {s['false_refusals']}")
    return NL.join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "config" / "ragraf.yaml"))
    parser.add_argument("--eval", default=str(ROOT / "bench" / "eval.yaml"),
                        help="YAML-набор с вопросами; пустая строка — не читать")
    parser.add_argument("--questions-json", default="")
    parser.add_argument("--queries", default="", help="вопросы через | (для другого корпуса)")
    parser.add_argument("--k", type=int, default=DEFAULT_K)
    parser.add_argument("--threshold", type=float, default=red.DUPLICATE_COSINE)
    parser.add_argument("--answer-compare", action="store_true",
                        help="часть B: живой ответ с контролем избыточности и без")
    parser.add_argument("--rubric", default=str(ROOT / "bench" / "answer_rubric.yaml"))
    parser.add_argument("--passages", default=DEFAULT_PASSAGES)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--mode", default="auto", choices=("auto", "code", "docs"))
    parser.add_argument("--out", default="")
    parser.add_argument("--format", default="text", choices=("text", "json"))
    args = parser.parse_args(argv)

    from ragraf.config import load as load_config
    from ragraf.facade import Facade

    cfg = load_config(args.config)
    fc = Facade(cfg, tool="bench_context_redundancy", telemetry=False, watch=False)
    payload: dict = {}
    if args.answer_compare:
        rubric, problems = gen.load_rubric(args.rubric)
        if problems:
            print("рубрика не прошла схему: " + "; ".join(problems[:20]), file=sys.stderr)
            return 2
        eval_data, skipped = {}, []
        if args.eval and pathlib.Path(args.eval).is_file():
            try:
                eval_data = _read_yaml(pathlib.Path(args.eval))
            except Exception:  # noqa: BLE001 — вспомогательный набор
                eval_data = {}
        map_mod = _load("measure_answer_passages")
        full_rubric, skipped = map_mod.build_scenarios(rubric, eval_data)
        passages = tuple(int(x) for x in str(args.passages).replace(" ", "").split(",") if x)
        payload = answer_compare(fc, full_rubric, passages, args.limit, args.mode,
                                 args.threshold)
        payload["index_rev"] = fc.current_rev()
        payload["skipped_eval"] = skipped
        print(format_report(payload, "B"))
    else:
        questions = load_questions(args.eval, args.questions_json, args.queries)
        if not questions:
            print("нет вопросов: задайте --eval, --questions-json или --queries",
                  file=sys.stderr)
            return 2
        payload = measure_corpus(fc, questions, args.k, args.threshold)
        print(format_report(payload, "A"))
    if args.out:
        target = pathlib.Path(args.out)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                          encoding="utf-8", newline="\n")
        print(f"файл: {target}")
    if args.format == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
