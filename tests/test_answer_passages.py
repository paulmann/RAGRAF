# -*- coding: utf-8 -*-
"""Замер пассажей ответа (evidence-averaging-second-passage): сборка набора и судья без сети.

Проверяется БЕЗ сети и без модели:
  1. набор замера = сценарии bench/answer_rubric.yaml + definition-вопросы
     bench/eval.yaml (эталон: символ и путь), дубль вопроса не удваивается;
  2. офлайн-оценка сохранённых генераций: доля прохождения по k, сравнение с k=1
     (улучшившиеся и ухудшившиеся вопросы);
  3. приманки: ответ без цитаты — провал по citations; придуманная цитата —
     провал по invented; лишний ответ в файле называется, но не ломает сводку;
  4. запись ответа op_answer: след контекста (отношение score второго пассажа к
     первому), код отказа из error, счётчик пассажей отдельно от списка адресов;
  5. строка отчёта содержит k и сравнение с k=1.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import generate as gen  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "measure_answer_passages", REPO / "tools" / "measure_answer_passages.py")
map_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(map_mod)  # type: ignore[union-attr]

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


def test_scenarios() -> None:
    rubric_data, problems = gen.load_rubric(REPO / "bench" / "answer_rubric.yaml")
    check(not problems, "поставленная рубрика читается без проблем", str(problems))
    eval_data = map_mod._read_yaml(REPO / "bench" / "eval.yaml")
    full, skipped = map_mod.build_scenarios(rubric_data, eval_data)
    scenarios = full["scenarios"]
    questions = [map_mod._norm_question(s["question"]) for s in scenarios]
    check(len(questions) == len(set(questions)), "в наборе замера нет дублей вопросов")
    check("eval-def-stable-id" in skipped,
          "дубль вопроса stable_id из eval пропущен, а не удвоен", str(skipped))
    by_id = {s["id"]: s for s in scenarios}
    check("checksum-source" in by_id and "no-borsch-recipe" in by_id,
          "сценарии рубрики (ответ и отказ) вошли целиком")
    sample = by_id.get("eval-def-corpus-hash") or {}
    check(sample.get("required_facts") == ["corpus_hash"]
          and sample.get("allowed_sources") == ["src/ragraf/corpus.py"]
          and sample.get("min_citations") == 1
          and sample.get("expect_behavior") == "answer"
          and sample.get("stratum") == "normal",
          "definition eval.yaml → сценарий ответа: символ, путь, 1 цитата",
          str(sample))
    defs = [s for s in scenarios if str(s["id"]).startswith("eval-")]
    check(len(defs) == 6, "определения eval.yaml дали 6 уникальных сценариев (7 минус дубль)",
          str([s["id"] for s in defs]))
    check(all(s.get("stratum") in gen.STRATA for s in scenarios),
          "все страты из закрытого списка STRATA")


def _rubric() -> dict:
    base = {"fixed_at": "2026-12-29", "source": "test", "schema": 1}
    scenarios = [
        {"id": "a", "question": "альфа", "expect_behavior": "answer",
         "required_facts": ["альфа"], "allowed_sources": ["src/a.py"],
         "min_citations": 1, "note": "", "stratum": "normal"},
        {"id": "b", "question": "бета", "expect_behavior": "answer",
         "required_facts": ["бета"], "allowed_sources": ["src/b.py"],
         "min_citations": 1, "note": "", "stratum": "normal"},
        {"id": "c", "question": "рецепт борща", "expect_behavior": "refuse",
         "required_facts": [], "allowed_sources": [], "min_citations": 0,
         "note": "", "stratum": "insufficient"},
    ]
    return {**base, "scenarios": scenarios}


def test_evaluate_and_compare() -> None:
    rubric = _rubric()
    saved = {"answers": {
        "1": [
            {"id": "a", "text": "ответ тут (src/a.py:1).", "citations": ["src/a.py:1"],
             "invented": [], "absent": False, "code": ""},
            {"id": "b", "text": "факт бета (src/b.py:2).", "citations": ["src/b.py:2"],
             "invented": [], "absent": False, "code": ""},
            {"id": "c", "text": "", "citations": [], "invented": [], "absent": True,
             "code": gen.ABSENT},
        ],
        "2": [
            {"id": "a", "text": "факт альфа (src/a.py:1).", "citations": ["src/a.py:1"],
             "invented": [], "absent": False, "code": ""},
            {"id": "b", "text": "факт бета (src/b.py:2).", "citations": ["src/b.py:2"],
             "invented": [], "absent": False, "code": ""},
            {"id": "c", "text": "", "citations": [], "invented": [], "absent": True,
             "code": gen.ABSENT},
        ],
        "5": [
            {"id": "a", "text": "факт альфа (src/a.py:1).", "citations": ["src/a.py:1"],
             "invented": [], "absent": False, "code": ""},
            {"id": "b", "text": "ответ без эталона (src/b.py:2).", "citations": ["src/b.py:2"],
             "invented": [], "absent": False, "code": ""},
            {"id": "c", "text": "Борщ варят так (src/a.py:1).", "citations": ["src/a.py:1"],
             "invented": [], "absent": False, "code": ""},
        ],
    }}
    summaries = map_mod.evaluate_saved(rubric, saved)
    sums = {k: v["summary"] for k, v in summaries.items()}
    check(sums["1"]["passed"] == 2 and sums["1"]["judged"] == 3,
          "k=1: прошло 2 из 3", str(sums["1"]["passed"]))
    check(sums["2"]["passed"] == 3, "k=2: прошло 3 из 3", str(sums["2"]["passed"]))
    check(sums["5"]["passed"] == 1 and sums["5"]["false_refusals"] == 0
          and sums["5"]["missed_refusals"] == 1,
          "k=5: ответ на «рецепт борща» провален как пропущенный отказ",
          str(sums["5"]))
    cmp = map_mod.compare(summaries)
    check(cmp["2"]["improved"] == ["a"] and cmp["2"]["regressed"] == [],
          "k=2 против k=1: вопрос a улучшился, ни один не ухудшился", str(cmp["2"]))
    check(cmp["5"]["improved"] == ["a"] and sorted(cmp["5"]["regressed"]) == ["b", "c"],
          "k=5 против k=1: a улучшился (как и при k=2), b и c ухудшились", str(cmp["5"]))
    report = map_mod.format_report(summaries, cmp, "rev-0001", (1, 2, 5, 8))
    check("k=1:" in report and "k=2:" in report and "лучше k=1" in report,
          "отчёт называет каждое k и сравнение с k=1", report)


def test_decoys() -> None:
    rubric = _rubric()
    saved = {"answers": {
        "1": [
            {"id": "a", "text": "ответ без ссылки", "citations": [], "invented": [],
             "absent": False, "code": ""},
            {"id": "b", "text": "факт бета (src/other.py:9).",
             "citations": ["src/b.py:2"], "invented": ["src/other.py:9"],
             "absent": False, "code": ""},
            {"id": "c", "text": "", "citations": [], "invented": [], "absent": True,
             "code": gen.ABSENT},
            {"id": "zzz", "text": "лишний ответ", "citations": [], "invented": [],
             "absent": False, "code": ""},
        ],
    }}
    summaries = map_mod.evaluate_saved(rubric, saved)
    rows = {row["id"]: row for row in summaries["1"]["rows"]}
    check(not rows["a"]["passed"] and "citations" in rows["a"]["reasons"],
          "приманка: ответ без цитаты — провал citations", str(rows["a"]["reasons"]))
    check(not rows["b"]["passed"] and "invented" in rows["b"]["reasons"],
          "приманка: придуманная цитата — провал invented", str(rows["b"]["reasons"]))
    check(rows["c"]["passed"], "отказ по insufficient засчитан")
    check(summaries["1"]["unused_answers"] == ["zzz"],
          "лишний ответ назван и не ломает сводку",
          str(summaries["1"]["unused_answers"]))


def test_record_of() -> None:
    response = {
        "found": True,
        "error": "",
        "result": {"text": "ответ", "citations": ["src/a.py:1"], "invented": [],
                   "absent": False, "code": "", "passages": ["src/a.py:1"],
                   "prompt_chars": 120},
        "passages": 2,
        "served_context": [{"score": 10.0}, {"score": 4.0}],
        "faithfulness": {"citations": 1, "invented": 0},
        "llm": {"state": "configured"},
    }
    rec = map_mod.record_of("a", response, 2)
    check(rec["id"] == "a" and rec["k"] == 2 and rec["text"] == "ответ",
          "запись ответа: id, k и текст")
    check(rec["second_score_ratio"] == 0.4,
          "отношение score второго пассажа к первому = 0.4", str(rec["second_score_ratio"]))
    check(rec["passages"] == ["src/a.py:1"] and rec["passage_count"] == 2,
          "список адресов пассажей и их счётчик не путаются",
          f"{rec['passages']} / {rec['passage_count']}")
    failed = {"found": False, "error": "no_citations: ответ без ссылки",
              "result": {"text": "x", "citations": [], "invented": [], "absent": False,
                         "code": ""}}
    rec2 = map_mod.record_of("b", failed, 1)
    check(rec2["code"] == "no_citations" and rec2["found"] is False,
          "код отказа берётся из error, когда result.code пуст", str(rec2["code"]))
    check(rec2["second_score_ratio"] is None, "нет трассы контекста — отношения нет")


def main() -> int:
    print(__doc__.splitlines()[0])
    test_scenarios()
    test_evaluate_and_compare()
    test_decoys()
    test_record_of()
    print()
    print("=" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    print("=" * 70)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
