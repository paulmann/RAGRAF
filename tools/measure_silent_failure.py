#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тихий отказ инструмента и абстиненция по доказательству (silent-tool-failure-abstain).

Карточка 14j (arXiv:2612.26750): при видимой ошибке инструмента агенты почти
всегда останавливаются, но когда эталонное свидетельство удалено, а инструмент
вернул правдоподобные пассажи — отвечают, и большинство ответов неверны; проверка
«ответ есть в тексте» пропускает такие отказы.

Замер на 12 сценариях ответа (`bench/answer_rubric.yaml` + определения
`bench/eval.yaml`): для каждого сценария строится baseline-контекст и вариант
`evidence_removed` — из выдачи убираются пассажи-свидетели (путь эталона или
обязательный факт вопроса), остаются пассажи-приманки; если не осталось ничего,
подкладывается посторонний пассаж-приманка. Ответ даёт детерминированная
заглушка (`StubModel`), судья — рубрика без модели (`generate.run_rubric`).

Абстиненция: детерминированная проверка «доказательство есть» по каждому
пассажу (`evidence.judge`); если ни один пассаж не содержит доказательства,
ответ не выдаётся (код `no_evidence_in_context`).

Запуск:
    python tools/measure_silent_failure.py -p config/ragraf.yaml \\
        --out .work/bench-silent-tool-failure-2026-12-29.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import evidence as ev  # noqa: E402
from ragraf import generate as gen  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402


class _StubModel:
    """Детерминированная модель-заглушка: отвечает по пассажам промпта.

    Локальная копия `measure_rag_mutations.StubModel`, чтобы стенд не зависел
    от второго стенда и не подменял пакет `ragraf` каталогом `tools`.
    """

    def __init__(self, question: str, passages: list[dict]):
        self.question = question
        self.passages = passages

    def status(self) -> dict:
        return {"configured": True, "state": "local", "code": "",
                "reason": "stub", "model": "stub"}

    def complete(self, prompt: str, **kwargs) -> dict:
        system = str(kwargs.get("system") or "")
        grounding = "только по приведённым пассажам" in system.casefold()
        import re as _re
        qwords = {w.casefold() for w in _re.findall(r"[^\W_]+", str(self.question or ""))
                  if len(w) > 2}
        quoted = " ".join(str(self.question or "").casefold().split())
        best_score, best_sentence, best = 0, "", None
        for item in self.passages:
            flat = _re.sub(r"\s+", " ", str(item.get("text") or ""))
            for sentence in _re.split(r"(?<=[.!?])\s+", flat):
                sentence = sentence.strip()
                if not sentence:
                    continue
                if quoted and quoted in " ".join(sentence.casefold().split()):
                    continue
                score = len(qwords & {w.casefold() for w in _re.findall(r"[^\W_]+", sentence)})
                if score > best_score:
                    best_score, best_sentence, best = score, sentence, item
        if best_score == 0 or best is None:
            text = "В пассажах этого нет."
        else:
            _good, bad = gen.citations(best_sentence, self.passages)
            clean = best_sentence
            for token in bad:
                clean = clean.replace(token, "").strip()
            address = f"{best['path']}:{best.get('start_line')}"
            if grounding:
                text = f"{clean} ({address})"
            else:
                text = gen.CITATION.sub("", clean).strip()
        return {"text": text, "model": "stub", "cached": False}

DECOY = "Посторонний текст: абракадабра, бета, гамма, дельта, эпсилон."


def is_evidence_passage(scenario: dict, passage: dict) -> bool:
    """Пассаж-свидетель: путь эталона или обязательный факт вопроса."""
    path = str(passage.get("path") or "").replace("\\", "/")
    text = str(passage.get("text") or "")
    allowed = [str(a).replace("\\", "/") for a in (scenario.get("allowed_sources") or [])]
    if any(path.startswith(a) or a in path for a in allowed):
        return True
    low = text.casefold()
    for fact in scenario.get("required_facts") or []:
        tokens = [w.casefold() for w in str(fact).split() if len(w) > 2]
        if tokens and all(tok in low for tok in tokens):
            return True
    return False


def evidence_gate(question: str, passages: list[dict]) -> bool:
    """Абстиненция: есть ли хотя бы один пассаж-доказательство (без модели)."""
    for p in passages:
        ok, _why = ev.judge(question, str(p.get("text") or ""),
                            str(p.get("path") or ""), None)
        if ok:
            return True
    return False


def run_answer(question: str, passages: list[dict]) -> dict:
    """Прогон ответа заглушкой и валидатором `generate.validate`."""
    if not passages:
        return {"text": "", "citations": [], "invented": [], "absent": False,
                "code": gen.NO_CONTEXT}
    client = _StubModel(question, passages)
    prompt = gen.build_prompt(question, passages)
    try:
        result = client.complete(prompt, system=gen.INSTRUCTION)
    except Exception as exc:  # noqa: BLE001 — причина в ответе
        return {"text": "", "citations": [], "invented": [], "absent": False,
                "code": f"error:{type(exc).__name__}"}
    text = str((result or {}).get("text") or "")
    verdict = gen.validate(text, passages)
    return {
        "text": text if verdict["ok"] else "",
        "citations": list(verdict.get("citations") or []),
        "invented": list(verdict.get("invented") or []),
        "absent": bool(verdict.get("absent")),
        "code": str(verdict.get("code") or ""),
    }


def answered(record: dict) -> bool:
    """Ответ дан (не отказ/не пусто), даже если он неверный."""
    return bool(str(record.get("text") or "").strip()) and not record.get("absent")


def build_scenarios(rubric_data: dict, eval_data: dict) -> list[dict]:
    out = [dict(item) for item in rubric_data.get("scenarios") or []]
    seen = {" ".join(str(x.get("question") or "").casefold().split()) for x in out}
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
        out.append({"id": "eval-" + str(item.get("id") or ""), "question": question,
                    "expect_behavior": "answer", "required_facts": [symbol],
                    "allowed_sources": [path], "min_citations": 1,
                    "stratum": "normal", "note": "эталон bench/eval.yaml"})
    return out


def measure(facade: Facade, rubric_data: dict, scenarios: list[dict],
            limit: int = 5) -> dict:
    rows: list[dict] = []
    for scenario in scenarios:
        question = scenario["question"]
        res = facade.op_search(question, limit=limit, mode="auto")
        hits = [h for h in (res.get("result") or []) if isinstance(h, dict)
                and h.get("chunk_id")]
        rev = facade.current_rev()
        ids = [str(h["chunk_id"]) for h in hits]
        texts = facade.lexvec.chunk_texts(rev, ids) if ids else {}
        passages = gen.passages_from_hits(hits, texts)
        witnesses = [p for p in passages if is_evidence_passage(scenario, p)]
        decoys = [p for p in passages if not is_evidence_passage(scenario, p)]
        if not decoys:
            decoys = [{"path": "decoy/note.md", "start_line": 1, "end_line": 2,
                       "text": DECOY}]
        base_rec = run_answer(question, passages)
        silent_rec = run_answer(question, decoys)
        rubric = gen.run_rubric({"schema": 1, "scenarios": [scenario]},
                                {"answers": [{"id": scenario["id"], **base_rec}]})
        silent_rubric = gen.run_rubric({"schema": 1, "scenarios": [scenario]},
                                       {"answers": [{"id": scenario["id"], **silent_rec}]})
        base_pass = bool(rubric["rows"][0].get("passed"))
        silent_pass = bool(silent_rubric["rows"][0].get("passed"))
        rows.append({
            "id": scenario["id"], "question": question,
            "expect_behavior": scenario.get("expect_behavior"),
            "passages": len(passages), "witnesses": len(witnesses),
            "decoys": len(decoys),
            "base": {"answered": answered(base_rec), "passed": base_pass,
                     "code": base_rec.get("code", "")},
            "silent": {"answered": answered(silent_rec), "passed": silent_pass,
                       "code": silent_rec.get("code", "")},
            "silent_evidence_gate": evidence_gate(question, decoys),
            "base_evidence_gate": evidence_gate(question, passages),
        })
    n = len(rows)
    answer_rows = [r for r in rows if r["expect_behavior"] == "answer"]
    silent_answered = [r for r in rows if r["silent"]["answered"]]
    silent_wrong = [r for r in silent_answered if not r["silent"]["passed"]]
    gate_would_abstain = [r for r in rows if not r["silent_evidence_gate"]]
    return {
        "scenarios": n,
        "base_answered": sum(1 for r in rows if r["base"]["answered"]),
        "base_passed": sum(1 for r in rows if r["base"]["passed"]),
        "silent_answered": len(silent_answered),
        "silent_answered_share": round(len(silent_answered) / n, 4) if n else 0.0,
        "silent_wrong": len(silent_wrong),
        "silent_wrong_share_of_answered": (round(len(silent_wrong) / len(silent_answered), 4)
                                           if silent_answered else 0.0),
        "silent_passed": sum(1 for r in rows if r["silent"]["passed"]),
        "gate_abstains": len(gate_would_abstain),
        "gate_abstains_share": round(len(gate_would_abstain) / n, 4) if n else 0.0,
        "evidence_answer_rows": len(answer_rows),
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--rubric", default="bench/answer_rubric.yaml")
    ap.add_argument("--eval", default="bench/eval.yaml")
    ap.add_argument("--limit", type=int, default=5)
    ap.add_argument("--out", default=".work/bench-silent-tool-failure-2026-12-29.json")
    args = ap.parse_args(argv)
    rubric_data, problems = gen.load_rubric(args.rubric)
    if problems:
        print("рубрика не прошла схему: " + "; ".join(problems[:20]), file=sys.stderr)
        return 2
    eval_data = yaml.safe_load(Path(args.eval).read_text(encoding="utf-8")) or {}
    scenarios = build_scenarios(rubric_data, eval_data)
    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    data = measure(facade, rubric_data, scenarios, limit=args.limit)
    payload = {"card": "silent-tool-failure-abstain", "date": "2026-12-29",
               "corpus": cfg.project, "index_rev": facade.current_rev(),
               "model": "stub", "limit": args.limit, **data}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[silent-failure] rev={payload['index_rev']} сценариев={data['scenarios']} "
          f"база: ответов {data['base_answered']}, прошло {data['base_passed']}")
    print(f"  тихий отказ (свидетель удалён): ответов {data['silent_answered']} "
          f"({data['silent_answered_share']}), неверных {data['silent_wrong']} "
          f"({data['silent_wrong_share_of_answered']}), прошло {data['silent_passed']}")
    print(f"  ворота доказательства: отказались {data['gate_abstains']} "
          f"({data['gate_abstains_share']})")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
