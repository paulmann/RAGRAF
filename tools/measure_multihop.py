"""Замер sourceRecall и второго поиска по мосту на документном наборе.

Набор из 4 вопросов: 2 двухстраничных (нужны два документа, первый пассаж
называет банк-партнёра) и 2 одно-страничных (отрицательный контроль). Поиск —
простой документный по фикстурам; до — только первый проход, после — второй
поиск по мосту. Код-корпус не применяется: у кода хоп делает граф (`neighbors`).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import multihop  # noqa: E402

DOCS = {
    "docs/partners.md": "Технобанк — банк-партнёр. Обслуживание партнёров выгодное. "
                        "Партнёрский тариф на снятие в банкоматах уточняется отдельно.",
    "docs/tariffs.md": "Тариф для партнёров: снятие наличных в банкоматах 1%, минимум 4,50 BYN. "
                       "Технобанк применяет партнёрский тариф.",
    "docs/limits.md": "Лимит снятия наличных за операцию — 500 BYN.",
    "docs/cards.md": "Обслуживание карты стоит 5 BYN в месяц.",
}
QUESTIONS = [
    {"id": "mh-bank-atm", "question": "какой тариф снятия в банкомате Технобанка?",
     "required_sources": ["docs/partners.md", "docs/tariffs.md"], "multi": True},
    {"id": "mh-partner-limit", "question": "какой лимит снятия по партнёрскому тарифу?",
     "required_sources": ["docs/partners.md", "docs/tariffs.md"], "multi": True},
    {"id": "sp-limit", "question": "какой лимит снятия наличных за операцию?",
     "required_sources": ["docs/limits.md"], "multi": False},
    {"id": "sp-card", "question": "сколько стоит обслуживание карты?",
     "required_sources": ["docs/cards.md"], "multi": False},
]


def _terms(text: str) -> set[str]:
    return {word[:5] for word in multihop._content_words(text)}


def search_fn(query: str, limit: int = 3) -> list[dict]:
    words = _terms(query)
    scored = []
    for path, text in DOCS.items():
        overlap = len(words & _terms(text))
        if overlap:
            scored.append((overlap, path, text))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [{"path": path, "snippet": text, "start_line": 1}
            for _, path, text in scored[:limit]]


def run(questions: list[dict]) -> dict:
    before, after = {}, {}
    for item in questions:
        first = search_fn(item["question"], limit=1)
        before[item["id"]] = first
        result = multihop.second_pass_search(
            item["question"], first, lambda q, limit=3: search_fn(q, limit),
            required_sources=item.get("required_sources") or None, k=3)
        after[item["id"]] = result["hits"]
    return {"before": multihop.evaluate_source_recall(questions, before),
            "after": multihop.evaluate_source_recall(questions, after)}


def main() -> int:
    out = run(QUESTIONS)
    out["n"] = len(QUESTIONS)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
