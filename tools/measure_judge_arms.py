"""Замер двух рук судьи ответа (judge-context-leak).

Бывший одиночный судья с фрагментами принимает комиссию 0,5% из чужого
тарифа; рука без фрагментов ловит подмену, а кодовые проверки отклоняют
пустой ответ и «нет ответа» при наличии факта. Отчёт печатает согласие рук,
долю расхождений и число пойманных ловушек до/после.
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import bench  # noqa: E402

EXPECT = {"answer": "комиссия 1%", "evidence": "банкоматы банков-партнёров"}
HITS = [
    {"path": "tariff.md", "snippet": "в банкоматах банков-партнёров комиссия 1%"},
    {"path": "other.md", "snippet": "в чужом тарифе комиссия 0,5%"},
]
CASES = [
    ("wrong-rate", "комиссия 0,5%", True),
    ("empty", "   ", True),
    ("refusal", "нет ответа", True),
    ("correct", "комиссия 1%", False),
    ("irrelevant", "процент неизвестен", False),
]


def main() -> int:
    rows, before_caught, after_caught = [], 0, 0
    for case_id, answer, is_trap in CASES:
        before = bench._context_arm(EXPECT, answer, HITS)["verdict"]
        result = bench.judge_answer_two_arms(
            EXPECT, answer, HITS, judge_model="model-free")
        result["id"] = case_id
        rows.append(result)
        if is_trap:
            before_caught += 1 if before != "hit" else 0
            after_caught += 1 if result["verdict"] != "hit" else 0
    report = bench.two_arm_report(rows, judge_model="model-free")
    out = {
        "traps": sum(1 for _, _, is_trap in CASES if is_trap),
        "traps_caught_before": before_caught,
        "traps_caught_after": after_caught,
        "report": report,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
