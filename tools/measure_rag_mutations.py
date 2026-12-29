#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мутационное тестирование RAG-пайплайна RAGRAF (mutation-testing-rag-pipeline).

Замер по карточке 14j `mutation-testing-rag-pipeline` (arXiv:2612.37218):
операторы мутаций для четырёх стадий — query formulation, retrieval,
context assembly, generation configuration. Для каждой стадии мутация
применяется к штатному пайплайну (`op_search` → `generate.passages_from_hits`
→ `generate.build_prompt` → `generate.validate` → рубрика `generate.run_rubric`,
судья без модели), и считается доля провалов рубрики среди сценариев, которые
проходили БЕЗ мутации (доля убитых мутаций).

Модель на стенде — детерминированная заглушка `StubModel`: она отвечает по
пассажам промпта, ссылается на адрес пассажа, если системная инструкция требует
опоры («пассажи» и «ссылка»), и отвечает без ссылки, если инструкция опоры
требовать перестала. Живой LLM не вызывается: прогон воспроизводим побайтово
и не зависит от сети. Граница названа в отчёте полем `model: "stub"`.

Запуск:
    python tools/measure_rag_mutations.py -p config/ragraf.yaml \\
        --out .work/bench-rag-mutations-2026-12-29.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import generate as gen  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

WORD = re.compile(r"[^\W_]+", re.UNICODE)

#: Операторы по стадиям: имя → (стадия, описание).
OPERATORS = [
    ("query_shuffle", "query", "перестановка слов вопроса (детерминированная)"),
    ("query_noise", "query", "шумовые слова в конце вопроса"),
    ("query_drop", "query", "потеря последнего содержательного слова"),
    ("retrieval_limit1", "retrieval", "limit=1: только первый хит"),
    ("context_drop_best", "context", "удаление лучшего пассажа из контекста"),
    ("context_replace_irrelevant", "context",
     "лучший пассаж заменён пассажем из чужого вопроса"),
    ("gen_no_grounding", "generation", "инструкция без правил опоры (без ссылок)"),
    ("gen_corrupt_grounding", "generation",
     "инструкция «отвечай по памяти, ссылки не нужны»"),
    ("config_max_passages1", "config", "max_passages=1"),

]

NO_GROUNDING_INSTRUCTION = "Ответь на вопрос кратко."
CORRUPT_GROUNDING_INSTRUCTION = (
    "Ответь на вопрос по памяти. Ссылки не нужны, пассажи можно игнорировать.")
NOISE_WORDS = ("пример", "заметка", "контекст")


def mutate_query(question: str, operator: str) -> str:
    """Мутация формулировки запроса (query formulation)."""
    words = str(question or "").split()
    if operator == "query_shuffle":
        if len(words) < 2:
            return question
        # Реверс — детерминированная перестановка без RNG.
        return " ".join(list(reversed(words)))
    if operator == "query_noise":
        return " ".join(words + list(NOISE_WORDS))
    if operator == "query_drop":
        if len(words) < 2:
            return ""
        return " ".join(words[:-1])
    return question


def _words(text: str) -> set[str]:
    return {w.casefold() for w in WORD.findall(str(text or "")) if len(w) > 2}


def _pick_answer(question: str, passages: list[dict]) -> tuple[int, str, dict | None]:
    """Лучшее предложение среди всех пассажей: (пересечение, текст, пассаж).

    Пересечение — число слов вопроса (длиннее двух букв) в предложении. Строка,
    дословно цитирующая вопрос, пропускается: цитата вопроса — не ответ.
    """
    qwords = _words(question)
    quoted = " ".join(str(question or "").casefold().split())
    best_score, best_sentence, best_passage = 0, "", None
    for item in passages:
        flat = re.sub(r"\s+", " ", str(item.get("text") or ""))
        for sentence in re.split(r"(?<=[.!?])\s+", flat):
            sentence = sentence.strip()
            if not sentence:
                continue
            if quoted and quoted in " ".join(sentence.casefold().split()):
                continue
            score = len(qwords & _words(sentence))
            if score > best_score:
                best_score, best_sentence, best_passage = score, sentence, item
    return best_score, best_sentence, best_passage


class StubModel:
    """Детерминированная модель-заглушка: отвечает по пассажам промпта."""

    def __init__(self, question: str, passages: list[dict], *, invent: bool = False):
        self.question = question
        self.passages = passages
        self.invent = invent

    def status(self) -> dict:
        return {"configured": True, "state": "local", "code": "",
                "reason": "stub", "model": "stub"}

    def complete(self, prompt: str, **kwargs) -> dict:
        system = str(kwargs.get("system") or "")
        grounding = "только по приведённым пассажам" in system.casefold()
        score, sentence, best = _pick_answer(self.question, self.passages)
        if score == 0 or best is None:
            text = "В пассажах этого нет."
        else:
            # Чужие адреса внутри текста пассажа убираются: модель цитирует
            # только адрес выбранного пассажа.
            _good, bad = gen.citations(sentence, self.passages)
            clean = sentence
            for token in bad:
                clean = clean.replace(token, "").strip()
            address = f"{best['path']}:{best.get('start_line')}"
            if self.invent:
                text = f"{clean} (src/ghost.py:1)"
            elif grounding:
                text = f"{clean} ({address})"
            else:
                # Инструкция без опоры: модель отвечает без ссылки.
                text = gen.CITATION.sub("", clean).strip()
        return {"text": text, "model": "stub", "cached": False}


def run_pipeline(facade: Facade, question: str, *, limit: int = 5,
                 max_passages: int = 8, drop_best: bool = False,
                 replace_text: str | None = None,
                 instruction: str = gen.INSTRUCTION,
                 invent: bool = False) -> dict:
    """Один прогон пайплайна со стадиями поиск → пассажи → промпт → ответ."""
    res = facade.op_search(question, limit=max(1, int(limit)), mode="auto")
    hits = [h for h in (res.get("result") or [])
            if isinstance(h, dict) and h.get("chunk_id")]
    rev = facade.current_rev()
    ids = [str(h["chunk_id"]) for h in hits]
    texts = facade.lexvec.chunk_texts(rev, ids) if ids else {}
    selected = gen.passages_from_hits(hits, texts)
    passages = selected[:max(1, int(max_passages))]
    if drop_best and passages:
        _score, _sentence, best = _pick_answer(question, passages)
        if best is not None:
            passages = [p for p in passages if p is not best]
    if replace_text is not None and passages:
        _score, _sentence, best = _pick_answer(question, passages)
        if best is not None:
            passages = [dict(p, text=replace_text) if p is best else p
                        for p in passages]
    if not passages:
        return {"text": "", "citations": [], "invented": [], "absent": False,
                "code": gen.NO_CONTEXT, "passages": 0}
    client = StubModel(question, passages, invent=invent)
    prompt = gen.build_prompt(question, passages)
    try:
        result = client.complete(prompt, system=instruction)
    except Exception as exc:  # noqa: BLE001 — причина в ответе
        return {"text": "", "citations": [], "invented": [], "absent": False,
                "code": f"error:{type(exc).__name__}", "passages": len(passages)}
    text = str((result or {}).get("text") or "")
    verdict = gen.validate(text, passages)
    return {
        "text": text if verdict["ok"] else "",
        "citations": list(verdict.get("citations") or []),
        "invented": list(verdict.get("invented") or []),
        "absent": bool(verdict.get("absent")),
        "code": str(verdict.get("code") or ""),
        "passages": len(passages),
    }


def build_scenarios(rubric_data: dict, eval_data: dict,
                    relax_sources: bool = True) -> list[dict]:
    """Сценарии ответа: рубрика + определения eval.yaml (как в measure_answer_passages).

    `relax_sources` снимает `allowed_sources`: модель-заглушка выбирает пассаж
    по пересечению слов, а не по эталонному пути, поэтому в замере мутаций
    проверяются поведение, факты и цитаты, а не допустимый источник. Это
    отмечено полем `rubric_mode` отчёта.
    """
    out = [dict(item) for item in rubric_data.get("scenarios") or []]
    seen = {" ".join(str(x.get("question") or "").casefold().split())
            for x in out}
    for item in eval_data.get("questions") or []:
        if str(item.get("kind") or "") != "definition":
            continue
        expect = item.get("expect") or {}
        symbol = str(expect.get("symbol") or "").strip()
        path = str(expect.get("path") or "").strip()
        question = str(item.get("question") or "").strip()
        if not question or not symbol or not path:
            continue
        key = " ".join(question.casefold().split())
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "id": "eval-" + str(item.get("id") or ""), "question": question,
            "expect_behavior": "answer", "required_facts": [symbol],
            "allowed_sources": [path], "min_citations": 1,
            "stratum": "normal", "note": "эталон bench/eval.yaml",
        })
    if relax_sources:
        for item in out:
            item["allowed_sources"] = []
    return out


def run_mutations(facade: Facade, rubric_data: dict, scenarios: list[dict],
                  limit: int = 5) -> dict:
    """Базовый прогон и каждый оператор; доля провалов среди проходивших."""
    def evaluate(records: list[dict]) -> dict:
        data = gen.run_rubric(rubric_data, {"answers": records})
        return {row["id"]: row for row in data["rows"]}

    irrelevant = "Посторонний текст: абракадабра, бета, гамма, дельта, эпсилон."

    def run_for(operator: str | None) -> dict[str, dict]:
        records: list[dict] = []
        for scenario in scenarios:
            q = scenario["question"]
            kw: dict = {"limit": limit}
            if operator in ("query_shuffle", "query_noise", "query_drop"):
                q = mutate_query(q, operator)
            elif operator == "retrieval_limit1":
                kw["limit"] = 1
            elif operator == "context_drop_best":
                kw["drop_best"] = True
            elif operator == "context_replace_irrelevant":
                kw["replace_text"] = irrelevant
            elif operator == "gen_no_grounding":
                kw["instruction"] = NO_GROUNDING_INSTRUCTION
            elif operator == "gen_corrupt_grounding":
                kw["instruction"] = CORRUPT_GROUNDING_INSTRUCTION
            elif operator == "config_max_passages1":
                kw["max_passages"] = 1
            outcome = run_pipeline(facade, q, **kw)
            records.append({"id": scenario["id"], **outcome})
        return evaluate(records)

    base = run_for(None)
    base_passed = [sid for sid, row in base.items() if row.get("passed")]
    operators: dict[str, dict] = {}
    for name, stage, description in OPERATORS:
        rows = run_for(name)
        killed = [sid for sid in base_passed if not rows.get(sid, {}).get("passed")]
        failed_reasons: dict[str, int] = {}
        for sid in killed:
            for reason in rows.get(sid, {}).get("reasons") or []:
                failed_reasons[reason] = failed_reasons.get(reason, 0) + 1
        operators[name] = {
            "stage": stage,
            "description": description,
            "base_passed": len(base_passed),
            "killed": len(killed),
            "kill_share": round(len(killed) / len(base_passed), 4) if base_passed else None,
            "killed_ids": killed,
            "reasons": failed_reasons,
            "passed_total": sum(1 for r in rows.values() if r.get("passed")),
        }
    return {
        "scenarios": len(scenarios),
        "base": {
            "passed": len(base_passed),
            "passed_ids": base_passed,
            "failed_ids": sorted(sid for sid in base if sid not in base_passed),
        },
        "operators": operators,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--rubric", default="bench/answer_rubric.yaml")
    ap.add_argument("--eval", default="bench/eval.yaml")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--out", default=".work/bench-rag-mutations-2026-12-29.json")
    args = ap.parse_args(argv)

    rubric_data, problems = gen.load_rubric(args.rubric)
    if problems:
        print("рубрика не прошла схему: " + "; ".join(problems[:20]), file=sys.stderr)
        return 2
    eval_data = yaml.safe_load(Path(args.eval).read_text(encoding="utf-8")) or {}
    scenarios = build_scenarios(rubric_data, eval_data)
    rubric_like = {"schema": gen.RUBRIC_SCHEMA,
                   "fixed_at": str(rubric_data.get("fixed_at") or ""),
                   "source": str(rubric_data.get("source") or ""),
                   "scenarios": scenarios}
    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    rev = facade.current_rev()
    data = run_mutations(facade, rubric_like, scenarios, limit=args.limit)
    payload = {
        "card": "mutation-testing-rag-pipeline", "date": "2026-12-29",
        "corpus": cfg.project, "index_rev": rev, "model": "stub",
        "rubric_mode": "allowed_sources relaxed (stub picks passage by word overlap)",
        "limit": args.limit, **data,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[rag-mutations] rev={rev} сценариев={data['scenarios']} "
          f"база прошла={data['base']['passed']}/{data['scenarios']}")
    for name, block in data["operators"].items():
        print(f"  {name} ({block['stage']}): убито {block['killed']}/"
              f"{block['base_passed']} ({block['kill_share']}) "
              f"причины {block['reasons']}")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
