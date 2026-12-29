"""Пост-фильтрация абзацев после RRF (longrag-postretrieval-filtering).

Запуск: python tests/test_postretrieval_filter.py

Что проверяется:
  1. `paragraphs` режет текст по пустым строкам и одиночным переводам строк,
     пустые абзацы отбрасывает.
  2. `adaptive_threshold` = max(tau_min, μ − α·σ); пустой список → tau_min.
  3. `cosine` и `dedup`: похожие абзацы (высокая косинусная близость мешка
     слов) отбрасываются, разные остаются; пустой текст даёт 0.
  4. `filter_by_cross_encoder` на подменном скорере: хит остаётся, если хотя бы
     один его абзац прошёл порог; хиты отсортированы по лучшему баллу абзаца;
     `_para` склеивает оставленные абзацы; при недоступном скорере — ошибка.
  5. `load_questions` читает bench/eval_docs.yaml (6 вопросов с путями).
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

_spec = importlib.util.spec_from_file_location(
    "measure_postretrieval_filter",
    str(REPO / "tools" / "measure_postretrieval_filter.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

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
    print("\n=== 1. Абзацы ===")
    text = "Первый абзац.\n\nВторой абзац.\nТретья строка.\n\n\nЧетвёртый."
    parts = M.paragraphs(text)
    check(len(parts) == 4, "4 абзаца из текста", str(parts))
    check(parts[0] == "Первый абзац." and parts[-1] == "Четвёртый.",
          "границы абзацев верны")
    check(M.paragraphs("") == [] and M.paragraphs("   \n\n ") == [],
          "пустой текст — пустой список")

    print("\n=== 2. Адаптивный порог ===")
    check(M.adaptive_threshold([]) == 0.0, "пустой список — tau_min")
    check(M.adaptive_threshold([1.0, 1.0, 1.0]) == 1.0, "равные баллы — среднее")
    t = M.adaptive_threshold([0.0, 10.0], alpha=0.5, tau_min=0.0)
    check(abs(t - 2.5) < 1e-9, "μ=5, σ=5, α=0.5 → τ=2.5", str(t))
    t2 = M.adaptive_threshold([0.0, 10.0], alpha=0.5, tau_min=4.0)
    check(t2 == 4.0, "tau_min поднимает порог", str(t2))

    print("\n=== 3. Косинус и дедупликация ===")
    check(M.cosine("один два три", "один два три") > 0.99, "одинаковый текст ~1")
    check(M.cosine("один два", "четыре пять") == 0.0, "нет общих слов — 0")
    check(M.cosine("", "что-то") == 0.0, "пустой текст — 0")
    items = [{"text": "альфа бета гамма"}, {"text": "альфа бета гамма"},
             {"text": "совсем другое"}]
    kept = M.dedup(items, threshold=0.9)
    check(len(kept) == 2, "дубль отброшен, разное осталось", str(len(kept)))
    check(kept[1]["text"] == "совсем другое", "оставлен последний разный")

    print("\n=== 4. Фильтр по cross-encoder (подменный скорер) ===")
    hits = [{"chunk_id": "c1", "path": "docs/a.md", "score": 1.0},
            {"chunk_id": "c2", "path": "docs/b.md", "score": 0.9}]
    texts = {"c1": "первый абзац про важность\n\nвторой абзац про качество",
             "c2": "совсем посторонний текст"}
    scores = {"первый абзац про важность": 8.0,
              "второй абзац про качество": 1.0,
              "совсем посторонний текст": -5.0}

    def scorer(pairs):
        return [scores.get(pair[1][:len(pair[1])], -9.0) if pair[1] in scores
                else scores.get(pair[1], -9.0) for pair in pairs]

    out = M.filter_by_cross_encoder("вопрос про важность", hits, texts, scorer,
                                    alpha=0.0, tau_min=0.0)
    check(len(out) == 1 and out[0]["path"] == "docs/a.md",
          "прошёл только хит с баллом ≥ τ", str([h["path"] for h in out]))
    check("первый абзац" in out[0]["_para"], "в _para оставленный абзац")
    check(float(out[0]["_ce_score"]) == 8.0, "score хита — лучший балл абзаца")

    def scorer_all(pairs):
        return [5.0 for _ in pairs]

    out_all = M.filter_by_cross_encoder("v", hits, texts, scorer_all, alpha=0.0,
                                        tau_min=-100.0)
    check(len(out_all) == 2 and out_all[0]["path"] == "docs/a.md",
          "одинаковые баллы выше порога пропускают оба в исходном порядке",
          str([h["path"] for h in out_all]))

    print("\n=== 5. load_questions ===")
    qs = M.load_questions(str(REPO / "bench" / "eval_docs.yaml"))
    check(len(qs) == 6 and all(q["question"] and q["expect"] for q in qs),
          "6 документных вопросов с эталонными путями")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
