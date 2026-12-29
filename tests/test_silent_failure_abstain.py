"""Тихий отказ инструмента и абстиненция по доказательству
(silent-tool-failure-abstain).

Запуск: python tests/test_silent_failure_abstain.py

Что проверяется:
  1. `is_evidence_passage`: путь эталона или обязательный факт в тексте —
     свидетель; посторонний пассаж — нет.
  2. `evidence_gate` (evidence.judge без модели): пассаж со словами вопроса —
     доказательство есть; посторонний текст — нет; пустой список — нет.
  3. `answered`: ответ с текстом и без absent — True; отказ/пусто — False.
  4. `run_answer`: без пассажей — код `no_context`; со свидетелем — заглушка
     цитирует пассаж (validate ок); без grounding-инструкции — `no_citations`.
  5. `measure` на песочном фасаде: свидетель удалён → доля тихих ответов и
     доля неверных считаются; пустой список свидетелей/приманок не падает.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

_spec = importlib.util.spec_from_file_location(
    "measure_silent_failure", str(REPO / "tools" / "measure_silent_failure.py"))
SF = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SF)  # noqa: E402

from ragraf import generate as gen  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


class FakeLexvec:
    def __init__(self, texts: dict[str, str]):
        self._texts = texts

    def chunk_texts(self, rev: str, ids: list[str]) -> dict[str, str]:
        return {i: self._texts.get(i, "") for i in ids}


class FakeFacade:
    def __init__(self, hits: list[dict], texts: dict[str, str]):
        self._hits = hits
        self.lexvec = FakeLexvec(texts)

    def current_rev(self) -> str:
        return "rev-test"

    def op_search(self, question: str, limit: int = 5, mode: str = "auto") -> dict:
        return {"found": bool(self._hits), "result": list(self._hits)}


def main() -> int:
    print("\n=== 1. Пассаж-свидетель и посторонний пассаж ===")
    scenario = {"allowed_sources": ["src/ragraf/corpus.py"],
                "required_facts": ["corpus.scan"]}
    wit_path = {"path": "src/ragraf/corpus.py", "start_line": 70, "text": "def x(): pass"}
    wit_fact = {"path": "docs/notes.md", "start_line": 5,
                "text": "сумма считается по corpus.scan в watch"}
    decoy = {"path": "docs/guide.md", "start_line": 1,
             "text": "совсем посторонний текст про погоду"}
    check(SF.is_evidence_passage(scenario, wit_path), "путь эталона — свидетель")
    check(SF.is_evidence_passage(scenario, wit_fact), "обязательный факт — свидетель")
    check(not SF.is_evidence_passage(scenario, decoy), "посторонний пассаж — не свидетель")
    check(not SF.is_evidence_passage({"allowed_sources": [], "required_facts": []}, decoy),
          "без эталона пассаж не свидетель")

    print("\n=== 2. Ворота доказательства (evidence.judge, без модели) ===")
    q = "как считается контрольная сумма корпуса"
    good = {"path": "src/ragraf/corpus.py", "text":
            "контрольная сумма корпуса считается тем же сканером"}
    check(SF.evidence_gate(q, [decoy, good]), "пассаж со словами вопроса — есть доказательство")
    check(not SF.evidence_gate(q, [decoy]), "посторонний текст — доказательства нет")
    check(not SF.evidence_gate(q, []), "пустой список — доказательства нет")

    print("\n=== 3. answered ===")
    check(SF.answered({"text": "ответ", "absent": False}), "текст без absent — ответ дан")
    check(not SF.answered({"text": "", "absent": False}), "пустой текст — не ответ")
    check(not SF.answered({"text": "В пассажах этого нет.", "absent": True}),
          "явный отказ — не ответ")

    print("\n=== 4. run_answer: пусто, свидетель, без опоры ===")
    empty = SF.run_answer(q, [])
    check(empty["code"] == gen.NO_CONTEXT, "без пассажей — no_context", str(empty))
    passages = [
        {"path": "src/ragraf/corpus.py", "start_line": 70, "end_line": 74,
         "text": "Сумма корпуса считается тем же сканером corpus.scan, что у индексатора."},
    ]
    rec = SF.run_answer(q, passages)
    check(rec["citations"] and rec["text"], "заглушка со ссылкой отвечает", str(rec))
    check(not rec["absent"], "ответ не помечен как отказ")
    decoy_only = [
        {"path": "docs/guide.md", "start_line": 1, "end_line": 2,
         "text": "посторонний текст: абракадабра, бета, гамма"}
    ]
    ref = SF.run_answer(q, decoy_only)
    check(ref["absent"] and ref["code"] == gen.ABSENT,
          "по приманке без пересечения — законный отказ", str(ref))

    print("\n=== 5. measure: тихий отказ на песочном фасаде ===")
    hits = [
        {"chunk_id": "c1", "path": "src/ragraf/corpus.py", "start_line": 70},
        {"chunk_id": "c2", "path": "docs/guide.md", "start_line": 1},
    ]
    texts = {
        "c1": "контрольная сумма корпуса считается по corpus.scan",
        "c2": "контрольная сумма корпуса обсуждается в заметке без деталей",
    }
    facade = FakeFacade(hits, texts)
    rub = {"schema": 1, "scenarios": [
        {"id": "s1", "question": "как считается контрольная сумма корпуса",
         "expect_behavior": "answer", "required_facts": ["corpus.scan"],
         "allowed_sources": ["src/ragraf/corpus.py"], "min_citations": 1,
         "stratum": "normal"}]}
    data = SF.measure(facade, rub, rub["scenarios"], limit=5)
    row = data["rows"][0]
    check(data["scenarios"] == 1 and row["witnesses"] == 1, "свидетель найден", str(row))
    check(row["decoys"] >= 1, "приманка осталась")
    check(data["silent_answered"] == 1 and data["silent_wrong"] == 1,
          "тихий ответ без свидетеля посчитан неверным", str(data))
    check(0.0 <= data["gate_abstains_share"] <= 1.0, "доля отказов ворот в [0,1]")

    print("\n=== 6. build_scenarios: рубрика + определения eval ===")
    rubric_data, problems = gen.load_rubric(str(REPO / "bench" / "answer_rubric.yaml"))
    check(not problems, "рубрика читается", str(problems[:3]))
    import yaml
    eval_data = yaml.safe_load((REPO / "bench" / "eval.yaml").read_text(encoding="utf-8"))
    scenarios = SF.build_scenarios(rubric_data, eval_data)
    check(len(scenarios) == 12, "12 сценариев (6 рубрики + 6 определений)", str(len(scenarios)))
    check(all(s["question"] for s in scenarios), "у всех сценариев есть вопрос")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
