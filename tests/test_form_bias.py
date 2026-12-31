# -*- coding: utf-8 -*-
"""form-bias-ranking: замер связи скора/ранга с длиной, позицией, лексикой, стилем.

Запуск: python tests/test_form_bias.py

Проверяется (песочница: FakeFacade/FakeLexvec, без индекса и модели):
  1. `spearman` — идеальная прямая/обратная связь, связи, n<3, нулевая дисперсия.
  2. `word_share`/`term_position`/`hit_features`/`text_style` — доля слов
     вопроса, позиция первого термина (начало против конца), стили fence/table/
     heading/list/prose, пустой текст.
  3. `summarize` — на сконструированных выдачах: короткие выше → Spearman
     rank~len = +1, score~len = −1; точное лексическое и ранний термин — +1.
  4. `apply_control('length_norm')` — длинный с чуть большим скором уходит
     вниз, короткий наверх; `apply_control('truncate')` — свидетельство за
     префиксом теряет форму; tie-break исходным рангом.
  5. `_gold_of`/`gold_summary` — recall@5/@10, MRR до/после контроля.
  6. Загрузчики JSON (query/expect) и YAML (expect.path).
  7. E2E `run` на FakeFacade: структура отчёта, золотые до/после, no_text.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools"))

import measure_form_bias as M  # noqa: E402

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


def hit(rank: int, score: float, chars: int, *, cid: str = "", path: str = "",
        lex: float | None = 1.0, term: float | None = 0.5,
        pref: float | None = 1.0, style: str = "prose",
        material: str = "code") -> dict:
    return {"rank": rank, "chunk_id": cid or f"c{rank}", "path": path or f"p{rank}.py",
            "score": score, "chars": chars, "lex_share": lex, "term_pos": term,
            "prefix_share": pref, "style": style, "material": material,
            "start_line": 1, "source_kind": "file"}


def main() -> int:
    print("=== 1. spearman ===")
    check(M.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == 1.0,
          "прямая связь = +1")
    check(M.spearman([1, 2, 3, 4], [40, 30, 20, 10]) == -1.0,
          "обратная связь = −1")
    check(M.spearman([1, 2], [1, 2]) is None, "n<3 → None")
    check(M.spearman([1, 1, 1], [1, 2, 3]) is None, "нулевая дисперсия → None")
    tie = M.spearman([1, 2, 3, 4], [1, 1, 2, 3])
    check(tie is not None and 0.8 < tie < 1.0, "связи считаются средними рангами",
          str(tie))

    print("\n=== 2. Признаки формы ===")
    q = "контрольная сумма корпуса"
    short = "Контрольная сумма корпуса считается по файлам."
    long_tail = ("наполнитель прочих слов " * 60) + "контрольная сумма корпуса"
    f_short = M.hit_features(q, short)
    f_long = M.hit_features(q, long_tail)
    check(f_short["chars"] == len(short) and f_short["term_pos"] == 0.0,
          "термин в начале → term_pos 0.0", str(f_short))
    check(f_long["term_pos"] is not None and f_long["term_pos"] > 0.7,
          "термин в конце длинного → term_pos > 0.7", str(f_long["term_pos"]))
    check(f_short["lex_share"] == 1.0 and f_long["lex_share"] == 1.0,
          "доля слов вопроса 1.0 в обоих")
    check((f_short["prefix_share"] or 0) == 1.0
          and (f_long["prefix_share"] or 0) == 0.0,
          "свидетельство в префиксе 400 — только у первого",
          f"{f_short['prefix_share']} / {f_long['prefix_share']}")
    empty = M.hit_features(q, "")
    check(empty["chars"] == 0 and empty["term_pos"] is None and empty["style"] == "prose",
          "пустой текст: chars 0, term_pos None, prose", str(empty))
    check(M.word_share("", short) is None, "вопрос без значимых слов → None")
    check(M.text_style("```py\nx = 1\n```")["style"] == "fence", "fence")
    check(M.text_style("| a | b |\n|---|---|\n| 1 | 2 |")["style"] == "table", "table")
    check(M.text_style("# Заголовок\nтекст")["style"] == "heading", "heading")
    check(M.text_style("- раз\n- два")["style"] == "list", "list")
    check(M.text_style("обычный абзац без разметки")["style"] == "prose", "prose")

    print("\n=== 3. summarize: короткие и точные выше ===")
    hits = [hit(1, 10.0, 50, lex=1.0, term=0.0, pref=1.0),
            hit(2, 8.0, 100, lex=0.75, term=0.2, pref=0.75),
            hit(3, 6.0, 200, lex=0.5, term=0.4, pref=0.5),
            hit(4, 4.0, 400, lex=0.25, term=0.6, pref=0.25)]
    rows = [{"id": "q1", "hits": hits, "no_text": 0, "no_words": 0}]
    met = M.summarize(rows)["spearman_means"]
    check(met["rank_len"] == 1.0 and met["score_len"] == -1.0,
          "короткие выше и длинные ниже → rank~len +1, score~len −1", str(met))
    check(met["score_lex"] == 1.0, "точное совпадение слов → score~lex +1", str(met))
    check(met["rank_term"] == 1.0, "ранний термин лучше → rank~term +1", str(met))
    check(met["score_prefix"] == 1.0, "свидетельство в префиксе → score~prefix +1",
          str(met))
    summ = M.summarize(rows)
    check(summ["rank1_len_vs_mean_ratio"] == round(50 / 187.5, 4)
          or abs((summ["rank1_len_vs_mean_ratio"] or 0) - 50 / 187.5) < 0.001,
          "длина ранга-1 против средней", str(summ["rank1_len_vs_mean_ratio"]))
    check(summ["by_material"].get("code", {}).get("hits") == 4,
          "material-бакеты считаются", str(summ["by_material"]))

    print("\n=== 4. Контроли формы переворачивают порядок ===")
    raw = [hit(1, 1.4, 4000), hit(2, 1.0, 50)]
    norm = M.apply_control(raw, "length_norm", alpha=0.5)
    check(raw[0]["chars"] == 4000 and norm[0]["chars"] == 50,
          "length_norm: длинный с большим скором уходит вниз", str([h["chars"] for h in norm]))
    tie = [hit(1, 5.0, 100), hit(2, 5.0, 100)]
    kept = M.apply_control(tie, "length_norm", alpha=0.5)
    check([h["rank"] for h in kept] == [1, 2], "tie-break — исходным рангом")
    raw_t = [hit(1, 11.0, 1000, lex=1.0, pref=0.0, term=0.9),
             hit(2, 10.0, 1000, lex=1.0, pref=1.0, term=0.0)]
    trunc = M.apply_control(raw_t, "truncate", prefix=400)
    check(trunc[0]["rank"] == 2, "truncate: свидетельство за префиксом теряет форму",
          str([h["rank"] for h in trunc]))
    try:
        M.apply_control(raw, "bogus")
        check(False, "неизвестный контроль — ValueError")
    except ValueError:
        check(True, "неизвестный контроль — ValueError")

    print("\n=== 5. Золотые метрики ===")
    order = [hit(1, 1.0, 10, path="src/other.py"), hit(2, 1.0, 10, path="src/a.py"),
             hit(3, 1.0, 10, path="b.py")]
    g = M._gold_of(order, ["src/a.py"])
    check(g["rank"] == 2 and g["hit"] is True and g["rr"] == 0.5,
          "золото: ранг 2, rr 0.5", str(g))
    g0 = M._gold_of(order, ["нет-такого"])
    check(g0["rank"] == 0 and g0["hit"] is False and g0["rr"] == 0.0,
          "не найдено: rank 0, rr 0")
    gs = M.gold_summary([{"rank": 2, "hit": True, "rr": 0.5},
                         {"rank": 7, "hit": True, "rr": round(1 / 7, 4)},
                         {"rank": 0, "hit": False, "rr": 0.0}])
    check(gs["recall_at_5"] == 1 and gs["recall_at_10"] == 2 and gs["questions"] == 3,
          "сводка: recall@5 1, @10 2 из 3", str(gs))
    check(abs(gs["mrr"] - (0.5 + 1 / 7) / 3) < 0.001, "MRR среднее", str(gs["mrr"]))

    print("\n=== 6. Загрузчики наборов ===")
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-form-bias-"))
    (tmp / "q.json").write_text(json.dumps({"questions": [
        {"id": "R1", "ask": "вопрос", "query": "запрос", "expect": ["src\\a.py"]}
    ]}, ensure_ascii=False), encoding="utf-8")
    items = M.load_json_questions(str(tmp / "q.json"))
    check(items == [{"id": "R1", "query": "запрос", "expect": ["src/a.py"]}],
          "JSON-набор: query и expect", str(items))
    (tmp / "ev.yaml").write_text(
        "questions:\n  - id: e1\n    question: где a\n    expect:\n"
        "      path: src/a.py\n      paths: [src/b.py]\n", encoding="utf-8")
    ev = M.load_eval(str(tmp / "ev.yaml"))
    check(ev == [{"id": "e1", "query": "где a",
                  "expect": ["src/a.py", "src/b.py"]}],
          "eval.yaml: expect.path первым, потом paths", str(ev))

    print("\n=== 7. E2E run на FakeFacade ===")

    class FakeLexvec:
        def __init__(self, texts: dict[str, str]):
            self._texts = texts

        def chunk_texts(self, rev: str, ids: list[str]) -> dict[str, str]:
            return {i: self._texts.get(i, "") for i in ids}

    class FakeFacade:
        def __init__(self):
            self.cfg = None
            self.lexvec = FakeLexvec({
                "c1": "контрольная сумма корпуса считается тут",
                "c2": ("наполнитель " * 80) + "контрольная сумма корпуса",
            })

        def current_rev(self) -> str:
            return "rev-test"

        def op_search(self, query: str, limit: int = 10, mode: str = "auto") -> dict:
            return {"result": [
                {"chunk_id": "c2", "path": "src/b.py", "start_line": 1,
                 "score": 11.0, "source_kind": "file", "material": "code"},
                {"chunk_id": "c1", "path": "src/a.py", "start_line": 1,
                 "score": 10.0, "source_kind": "file", "material": "code"},
                {"chunk_id": "c-missing", "path": "src/c.py", "start_line": 1,
                 "score": 5.0, "source_kind": "doc", "material": "data"},
            ][:limit]}

    data = M.run(FakeFacade(), [
        {"id": "q1", "query": "контрольная сумма корпуса", "expect": ["src/a.py"]},
        {"id": "q2", "query": "вопрос без expect", "expect": []},
    ], top=3, mode="auto")
    check(data["questions_count"] == 2 and data["index_rev"] == "rev-test",
          "run: два вопроса, rev назван")
    check(set(data) >= {"metrics", "controls", "questions"}, "ключи отчёта")
    check(data["questions"][0]["no_text"] == 1, "хит без текста посчитан no_text",
          str(data["questions"][0]["no_text"]))
    ctl = data["controls"]["truncate"]
    check(ctl["gold_before"]["questions"] == 1 and ctl["gold_after"]["questions"] == 1,
          "золотые до/после только по вопросам с expect (1)", str(ctl))
    check(ctl["gold_before"]["mrr"] == 0.5 and ctl["gold_after"]["mrr"] == 1.0,
          "truncate: свидетельство в начале поднимает золото 2→1",
          f"{ctl['gold_before']} -> {ctl['gold_after']}")
    check(data["controls"]["length_norm"]["rank1_changed"] >= 1,
          "length_norm сменил ранг-1 хотя бы на одном вопросе",
          str(data["controls"]["length_norm"]["rank1_changed"]))
    check(data["metrics"]["by_style"].get("prose", {}).get("hits", 0) >= 2,
          "стиль prose посчитан", str(data["metrics"]["by_style"]))

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
