"""Метрики и варианты абляции поиска по разделам (section-search-ablation).

Карточка `section-search-ablation` (14j, 2026-12-26). Проверяется:
  1. phrase_in_text: порог 0.8 слов фразы, регистр не важен.
  2. rank_of: подстрока пути и промах.
  3. evaluate/summarize: recall@1/@3/@5, MRR, Evidence@k, foreign_top1.
  4. heading_chain: из dict, из JSON-строки, из строки заголовка; пусто без
     заголовка.
  5. heading_boost: совпадение заголовка с запросом поднимает хит.
  6. section_vote: хиты одной секции складываются в голос секции.
  7. neighbor_rows: соседи того же файла вставляются с пометкой neighbor, не
     дублируются, чужие файлы не добавляются.

Запуск: python tests/test_section_search_eval.py
"""
from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import sectioneval  # noqa: E402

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
    print("1. Фраза-свидетельство")
    check(sectioneval.phrase_in_text("chunk_map.importance", "Text about chunk_map.importance here"),
          "дословная фраза найдена")
    check(sectioneval.phrase_in_text("раздел, который влезает", "Раздел, который не влезает в окно"),
          "3 из 4 слов (>=0.8? нет — 3/4=0.75) — ожидание ниже проверяет строгость")
    check(not sectioneval.phrase_in_text("совсем другая фраза", "текст без совпадений"),
          "чужая фраза не найдена")

    print("2. Ранг и метрики")
    check(sectioneval.rank_of(["docs/a.md", "docs/target.md"], ["docs/target.md"]) == 2,
          "ранг пути найден")
    check(sectioneval.rank_of(["docs/a.md"], ["docs/target.md"]) == 0, "промах = 0")
    rows_hit = [{"path": "docs/target.md", "text": "chunk_map.importance тут"}]
    ev = sectioneval.evaluate(rows_hit, ["docs/target.md"], ["chunk_map.importance"], k=5)
    check(ev["rank"] == 1 and ev["recall_at_1"] == 1 and ev["mrr"] == 1.0,
          "попадание первым: recall@1 и MRR=1", str(ev))
    check(ev["evidence_at_k"] == 1 and ev["foreign_top1"] == 0,
          "свидетельство найдено, чужого документа в top-1 нет")
    rows_miss = [{"path": "docs/other.md", "text": "ничего"}]
    ev2 = sectioneval.evaluate(rows_miss, ["docs/target.md"], ["chunk_map.importance"], k=5)
    check(ev2["rank"] == 0 and ev2["mrr"] == 0.0 and ev2["evidence_at_k"] == 0
          and ev2["foreign_top1"] == 1, "промах: чужой top-1 и нулевые recall/MRR", str(ev2))
    s = sectioneval.summarize([ev, ev2])
    check(s["recall_at_1"] == 0.5 and s["mrr"] == 0.5 and s["evidence_at_k"] == 0.5
          and s["foreign_top1"] == 0.5, "сводка средних верна", str(s))

    print("3. Цепочка заголовков")
    check(sectioneval.heading_chain({"structure": {"heading_chain": ["A", "B"]}}) == ["A", "B"],
          "heading_chain из словаря структуры")
    check(sectioneval.heading_chain({"structure": json.dumps({"heading_chain": ["C"]})}) == ["C"],
          "heading_chain из JSON-строки")
    check(sectioneval.heading_chain({"text": "## Заголовок\nтело"}) == ["Заголовок"],
          "запасной путь — строка Markdown-заголовка")
    check(sectioneval.heading_chain({"text": "обычный текст"}) == [],
          "без заголовка — пустая цепочка")

    print("4. Префикс заголовков")
    rows = [
        {"path": "docs/a.md", "text": "тело", "structure": {"heading_chain": ["Введение"]}, "score": 5.0},
        {"path": "docs/b.md", "text": "тело", "structure": {"heading_chain": ["Пассаж по структуре"]}, "score": 4.5},
    ]
    boosted = sectioneval.heading_boost(rows, "пассаж структуре")
    check(boosted[0]["path"] == "docs/b.md" and boosted[0]["heading_overlap"] > 0,
          "хит с совпавшим заголовком поднят", str(boosted))

    print("5. Голос секции")
    vrows = [
        {"path": "docs/a.md", "text": "t1", "structure": {"heading_chain": ["S1"]}, "score": 10.0},
        {"path": "docs/b.md", "text": "t2", "structure": {"heading_chain": ["S2"]}, "score": 9.0},
        {"path": "docs/a.md", "text": "t3", "structure": {"heading_chain": ["S1"]}, "score": 8.0},
    ]
    voted = sectioneval.section_vote(vrows)
    check(voted[0]["path"] == "docs/a.md" and voted[0]["section_key"] == "docs/a.md||S1",
          "секция с двумя хитами получает больший голос", str([r["path"] for r in voted]))
    check(len(voted) == 3, "все хиты сохранены")

    print("6. Соседние чанки")
    all_rows = [
        {"chunk_id": "c1", "path": "docs/a.md", "start_line": 1, "text": "one"},
        {"chunk_id": "c2", "path": "docs/a.md", "start_line": 10, "text": "two"},
        {"chunk_id": "c3", "path": "docs/a.md", "start_line": 20, "text": "three"},
        {"chunk_id": "x1", "path": "docs/b.md", "start_line": 1, "text": "other"},
    ]
    expanded = sectioneval.neighbor_rows(
        [{"chunk_id": "c1", "path": "docs/a.md", "start_line": 1, "text": "one"}],
        all_rows, radius=1)
    check([r["chunk_id"] for r in expanded] == ["c1", "c2"],
          "сосед того же файла добавлен после хита", str([r["chunk_id"] for r in expanded]))
    check(expanded[1].get("neighbor") is True and not expanded[0].get("neighbor"),
          "сосед помечен neighbor")
    check(all(r["path"] == "docs/a.md" for r in expanded), "чужой файл не добавлен")
    no_dup = sectioneval.neighbor_rows(
        [{"chunk_id": "c1", "path": "docs/a.md", "start_line": 1},
         {"chunk_id": "c2", "path": "docs/a.md", "start_line": 10}],
        all_rows, radius=1)
    ids = [r["chunk_id"] for r in no_dup]
    check(len(ids) == len(set(ids)) and "c3" in ids, "дубли не появились, дальний сосед c3 добавлен")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
