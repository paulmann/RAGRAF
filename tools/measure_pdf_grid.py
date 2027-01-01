"""Замер PDF-сетки: hit@1 и evidence recall до/после на табличном PDF.

До — плоский текст pypdf (порядок потока сохраняет разрыв строки таблицы);
после — `documents.extract` с восстановлением строк по линиям сетки. Набор —
4 вопроса к строкам таблицы одной страницы; метрика без модели: top-1 строка по
пересечению слов вопроса и доля слов свидетельства в ней.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import bench, documents  # noqa: E402
from pypdf import PdfReader  # noqa: E402


def make_pdf(path: pathlib.Path) -> None:
    try:
        import pymupdf as fitz  # type: ignore
    except Exception:
        import fitz  # type: ignore
    doc = fitz.open()
    page = doc.new_page(width=520, height=340)
    shape = page.new_shape()
    ys = [40, 62, 84, 106, 128, 150]
    xs = [20, 90, 320, 500]
    for y in ys:
        shape.draw_line((xs[0], y), (xs[-1], y))
    for x in xs:
        shape.draw_line((x, ys[0]), (x, ys[-1]))
    shape.finish(color=(0, 0, 0), width=1)
    shape.commit()
    font_file = r"C:\Windows\Fonts\arial.ttf"

    def put(x, y, text, size=10):
        page.insert_text((x, y), text, fontsize=size,
                         fontname="F0", fontfile=font_file)

    # Поток PDF нарочно колоночный: плоский extract_text получает столбцы
    # подряд, а не строки таблицы (как в реальных прайсах).
    header = ["Пункт", "Услуга", "RUB"]
    rows = [
        ["8.20.2", "Снятие в банкоматах банков-партнеров", "1% (минимум 4,50 BYN)"],
        ["8.20.3", "Перевод со счета", "2% (минимум 5,00 BYN)"],
        ["8.20.4", "Обслуживание карты", "—"],
        ["8.20.5", "Снятие наличных", "3%"],
    ]
    for col in range(3):
        put(xs[col] + 5, ys[0] + 15, header[col])
        for row_index, row in enumerate(rows):
            put(xs[col] + 5, ys[row_index + 1] + 15, row[col])
    doc.save(str(path))
    doc.close()


QUESTIONS = [
    {"q": "комиссия снятие банкоматы банки партнеры 8.20.2", "row": "8.20.2",
     "evidence": "1% 4,50 BYN"},
    {"q": "комиссия перевод со счета 8.20.3", "row": "8.20.3",
     "evidence": "2% 5,00 BYN"},
    {"q": "обслуживание карты тариф 8.20.4", "row": "8.20.4",
     "evidence": "RUB —"},
    {"q": "снятие наличных комиссия 8.20.5", "row": "8.20.5",
     "evidence": "RUB 3%"},
]


def rank_hits(text: str, questions: list[dict]) -> dict:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    hits = 0
    recalls: list[float] = []
    details = []
    for item in questions:
        scored = []
        for index, line in enumerate(lines):
            recall = bench.token_recall_normalized(item["q"], line) or 0.0
            scored.append((recall, -index, line))
        scored.sort(reverse=True)
        top = scored[0][2] if scored else ""
        ev = bench.token_recall_normalized(item["evidence"], top)
        ok = bool(ev is not None and ev >= 0.8)
        hits += 1 if ok else 0
        recalls.append(ev or 0.0)
        details.append({"id": item["row"], "top1": top[:140],
                        "evidence_recall": ev, "hit": ok})
    return {"n": len(questions), "hit_at_1": round(hits / len(questions), 4),
            "evidence_recall": round(sum(recalls) / len(recalls), 4),
            "details": details}


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="ragraf-pdfgrid-") as tmp:
        path = pathlib.Path(tmp) / "tariffs.pdf"
        make_pdf(path)
        before_text = "\n".join(
            page.extract_text() or "" for page in PdfReader(str(path)).pages)
        after = documents.extract(path)
        before = rank_hits(before_text, QUESTIONS)
        after_metrics = rank_hits(after.text, QUESTIONS)
    out = {"before": before, "after": after_metrics,
           "reason": after.reason}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
