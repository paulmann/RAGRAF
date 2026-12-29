"""Контекстные слои эмбеддинга: префиксы и метрики.

Проверяется: late-префикс включает путь и заголовки и не теряет текст;
ConTra-префиксы добавляются к запросу/документу; ранжирование по косинусу
воспроизводимо; Document@k/Answer@k/Evidence@k/MRR считаются по эталону
(приманка: чужой путь не даёт Document@k, а без свидетельства Answer@k=0).
Модель в тесте не нужна — проверяются чистые функции.

Запуск: python tests/test_contextual_embedding_eval.py
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import contextualeval as ce  # noqa: E402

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
    print("1. Контекстные префиксы")
    chunk = {"path": "docs/a.md", "text": "тело чанка",
             "structure": {"heading_chain": ["Раздел", "Подраздел"]}}
    late = ce.late_text(chunk)
    check("docs/a.md" in late and "Раздел" in late and "тело чанка" in late,
          "late-префикс содержит путь, заголовок и текст")
    check(ce.late_text({"path": "", "text": "x"}) == "x",
          "без пути и заголовков текст не меняется")
    check(ce.contra_query("вопрос").endswith("вопрос")
          and ce.contra_query("вопрос") != "вопрос", "ConTra-префикс запроса добавлен")
    cd = ce.contra_doc_text(chunk)
    check(cd.endswith("тело чанка") and "документа" in cd, "ConTra-префикс документа добавлен")

    print("2. Ранжирование и метрики")
    m = ce.normalize_vectors([[1, 0], [0.8, 0.6], [0, 1]])
    idx = ce.rank_scores(m, [1, 0], top_k=3)
    check(idx == [0, 1, 2], "косинусный порядок совпадает с эталоном")
    docs = [
        {"path": "docs/right.md", "text": "журнал completeness и поле RAGRAF_QUERY_ID"},
        {"path": "docs/other.md", "text": "другой текст"},
    ]
    good = ce.evaluate_one(docs, [0, 1], ["docs/right.md"],
                           ["journal_completeness", "RAGRAF_QUERY_ID"], 2)
    check(good["document_at_k"] == 1 and good["answer_at_k"] == 1,
          "верный путь и свидетельство в top-k дают Answer@k=1")
    bad_path = ce.evaluate_one(docs, [1, 0], ["docs/right.md"],
                               ["journal_completeness"], 1)
    check(bad_path["document_at_k"] == 0 and bad_path["answer_at_k"] == 0,
          "чужой top-1 не засчитывается (приманка)")
    rows = [good, bad_path]
    s = ce.summarize(rows, 2)
    check(s["questions"] == 2 and 0 < s["mrr"] < 1.0, "сводка считает MRR по рангам")
    check(ce.rank_scores(np.asarray([[1.0, 0.0], [-1.0, 0.0]], dtype=np.float32),
                         np.asarray([1.0, 0.0], dtype=np.float32), 1) == [0],
          "отрицательный вектор не попадает в top-1")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
