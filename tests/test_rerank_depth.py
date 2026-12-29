"""Дешёвый feature-реранк и метрики глубины (rerank-depth-and-cost).

Карточка `rerank-depth-and-cost` (14j, 2026-12-26). Проверяется:
  1. query_terms: стоп-слова отброшены, snake_case и camelCase разбиты.
  2. feature_score: совпадение в имени/пути весит больше, чем в теле; пустые
     термы дают нулевую оценку; поля состава присутствуют.
  3. feature_rerank: переупорядочивает по оценке, при ничьей сохраняет
     исходный ранг, исходные словари не мутирует.
  4. metrics: recall@k, MRR, top-6, средний ранг; промах даёт 0 в MRR, но не
     исключение; пустой список — нули.
  5. rank_of_paths: подстрока пути, слэш-нормализация, промах = 0.

Запуск: python tests/test_rerank_depth.py
"""
from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import rerank  # noqa: E402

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
    print("1. Термы запроса")
    terms = rerank.query_terms("где выбирается corpus_hash для DischargePolicy")
    check("где" not in terms and "для" not in terms, "стоп-слова отброшены", str(terms))
    check("corpus" in terms and "hash" in terms and "discharge" in terms
          and "policy" in terms, "snake_case и camelCase разбиты", str(terms))

    print("2. Оценка кандидата")
    hit_name = rerank.feature_score(["corpus", "hash"], "corpus_hash_value\nbody", "src/corpus_hash.py")
    hit_body = rerank.feature_score(["corpus", "hash"], "other_function\nbody", "src/other.py")
    check(hit_name["score"] > hit_body["score"], "совпадение в имени/пути выше",
          f"{hit_name} vs {hit_body}")
    check(set(hit_name) == {"score", "name_hits", "density", "proximity"},
          "состав оценки назван полями")
    empty = rerank.feature_score([], "text", "path")
    check(empty["score"] == 0.0, "пустые термы — нулевая оценка")

    print("3. Переранжирование")
    hits = [{"chunk_id": "a", "path": "src/other.py", "score": 9.0},
            {"chunk_id": "b", "path": "src/corpus_hash.py", "score": 1.0}]
    texts = {"a": "other_function\nno match", "b": "corpus_hash\ncorpus hash"}
    before = [dict(h) for h in hits]
    ranked = rerank.feature_rerank(hits, texts, "corpus hash")
    check(ranked[0]["chunk_id"] == "b", "имя-совпадение поднято первым",
          str([(r["chunk_id"], r["feature_score"]) for r in ranked]))
    check(hits == before, "исходные словари не изменены")
    check(all("feature_score" in h for h in ranked), "оценка записана в копию")
    tie = rerank.feature_rerank(
        [{"chunk_id": "1", "path": "p1"}, {"chunk_id": "2", "path": "p2"}],
        {"1": "same text", "2": "same text"}, "zzunknownzz")
    check([h["chunk_id"] for h in tie] == ["1", "2"], "ничья сохраняет исходный ранг")

    print("4. Метрики")
    m = rerank.metrics([1, 2, 0, 5])
    check(m["questions"] == 4 and m["found"] == 3, "счётчики вопросов и попаданий")
    check(m["recall_at"]["1"] == 0.25 and m["recall_at"]["3"] == 0.5
          and m["recall_at"]["5"] == 0.75, "recall@1/@3/@5 верны", str(m))
    check(abs(m["mrr"] - round((1 + 0.5 + 0.2) / 4, 4)) < 1e-4, "MRR верен", str(m))
    check(abs(m["top6"] - 0.75) < 1e-6, "top-6 верен")
    check(m["mean_rank"] == 2.67, "средний ранг по найденным")
    zero = rerank.metrics([])
    check(zero["questions"] == 0 and zero["mrr"] == 0.0, "пустой список — нули")

    print("5. Ранг по пути")
    check(rerank.rank_of_paths(["src/a.py", "src/ragraf/vault.py"], ["src/ragraf/vault.py"]) == 2,
          "подстрока пути найдена")
    check(rerank.rank_of_paths(["src\\ragraf\\store.py"], ["src/ragraf/store.py"]) == 1,
          "обратные слэши нормализованы")
    check(rerank.rank_of_paths(["src/a.py"], ["src/ragraf/vault.py"]) == 0, "промах = 0")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
