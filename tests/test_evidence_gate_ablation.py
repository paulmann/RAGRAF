"""Абляция порога доказательства: чистые помощники.

Проверяется: хит с эталонным путём считается верным; свидетельство в тексте
тоже; классификация видит канал имён и термин глоссария; unfiltered-judge
возвращает True при share=0 и отсекает без улик при share=0.5 (приманка:
порог не должен пропускать пустой текст).

Запуск: python tests/test_evidence_gate_ablation.py
"""
from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import evidencegate as eg  # noqa: E402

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


def main() -> int:
    texts = {
        "c1": "physical erase with backup and audit fact_erase",
        "c2": "совершенно другой текст про погоду",
    }
    h_path = {"chunk_id": "c1", "path": "docs/03_implementation/HARNESS-MEMORY.md",
              "why": "совпало по: лексика", "score": 1.0}
    h_name = {"chunk_id": "c2", "path": "src/ragraf/backups.py",
              "why": "совпало по: имя символа", "score": 0.8}
    h_text = {"chunk_id": "c2", "path": "other.md", "why": "вектор", "score": 0.4}
    print("1. Верность и классификация")
    check(eg.correct_hit(h_path, texts, ["HARNESS-MEMORY.md"], []) is True,
          "эталонный путь — верный хит")
    check(eg.correct_hit(h_name, texts, ["HARNESS-MEMORY.md"], ["fact_erase"]) is False,
          "чужой путь без свидетельства — не верный (приманка)")
    check(eg.correct_hit(h_text, texts, ["HARNESS-MEMORY.md"], ["совершенно другой"]) is True,
          "свидетельство в тексте засчитывается")
    cls = eg.classify(h_name, texts, [], ["HARNESS-MEMORY.md"], [])
    check(cls["by_name"] is True and cls["correct"] is False,
          "канал имён распознан и не делает хит верным")
    cls2 = eg.classify(h_path, texts, ["fact_erase"], ["HARNESS-MEMORY.md"], [])
    check(cls2["term_hit"] == "fact_erase" and cls2["correct"] is True,
          "термин глоссария распознан в теле и путь верный")
    cls3 = eg.classify(h_name, texts, ["backups"], ["HARNESS-MEMORY.md"], [])
    check(cls3["term_hit"] == "backups", "термин ищется и в пути")

    print("2. Порог без обходов")
    check(eg.judge_unfiltered(h_text, texts, "вопрос без совпадений", 0.0, 0.0) is True,
          "share=0 пропускает всё")
    check(eg.judge_unfiltered(h_text, texts, "квантовая хромодинамика на грядке", 0.5, 0.0) is False,
          "share=0.5 отсекает хит без слов вопроса")
    check(eg.judge_unfiltered(
        h_path, texts, "physical erase backup audit fact_erase", 0.5, 0.0) is True,
        "хит с полной уликой проходит порог 0.5")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
