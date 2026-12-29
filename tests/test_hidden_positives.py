"""Скрытые позитивы в code-QA бенчмарках (hidden-positives-code-bench).

Запуск: python tests/test_hidden_positives.py

Что проверяется:
  1. `judge_candidate`: совпадение символа вопроса в тексте — релевантен;
     тот же файл эталона — релевантен; совпадение идентификатора вопроса —
     релевантен; два общих слова в файле кода — релевантен; документ `.md`
     с двумя общими словами без символа — НЕ релевантен.
  2. `is_expected` — подстрока пути эталона.
  3. `run_corpus` на песочном фасаде: строгий и рыхлый recall, скрытый
     позитив в top-10 не входит в эталон, но засчитывается в пересчёте;
     эталонные пути не меняются.
  4. Загрузка вопросов: eval.yaml (symbol/path/paths) и JSON (query/expect).
"""

from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools"))

import measure_hidden_positives as M  # noqa: E402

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


class FakeLexvec:
    def __init__(self, texts: dict[str, str]):
        self._texts = texts

    def chunk_texts(self, rev: str, ids: list[str]) -> dict[str, str]:
        return {i: self._texts.get(i, "") for i in ids}


class FakeFacade:
    def __init__(self, hits: list[dict], texts: dict[str, str]):
        self._hits = hits
        self.lexvec = FakeLexvec(texts)

    def current_rev(self) -> str:
        return "rev-test"

    def op_search(self, question: str, limit: int = 10, mode: str = "auto") -> dict:
        return {"found": bool(self._hits), "result": list(self._hits)[:limit]}


def main() -> int:
    print("\n=== 1. Эвристика релевантности кандидата ===")
    item = {"id": "d1", "question": "где определён метод corpus_hash",
            "symbol": "corpus_hash", "paths": ["src/ragraf/corpus.py"]}
    sym = M.judge_candidate(item, "docs/guide.md",
                            "corpus_hash считается в src/ragraf/corpus.py.")
    check(sym["relevant"] and sym["symbol_hit"], "символ вопроса в тексте — релевантен")
    same = M.judge_candidate(item, "src/ragraf/corpus.py", "def corpus_hash(): ...")
    check(same["relevant"] and same["path_hit"], "тот же файл эталона — релевантен")
    ident = M.judge_candidate(
        {"question": "как работает stable_id и merge_calls", "symbol": "",
         "paths": ["src/ragraf/util.py"]},
        "src/ragraf/other.py", "stable_id зовётся merge_calls")
    check(ident["relevant"] and ident["ident_hits"], "идентификатор вопроса — релевантен")
    overlap = M.judge_candidate(
        {"question": "где выбор главной копии дубля", "symbol": "", "paths": ["x.py"]},
        "src/ragraf/analysis.py", "выбор главной копии дубля — по пути")
    check(overlap["relevant"] and overlap["overlap"] >= 2,
          "два общих слова в коде — релевантен", str(overlap))
    doc = M.judge_candidate(
        {"question": "где выбор главной копии дубля", "symbol": "", "paths": ["x.py"]},
        "docs/guide.md", "выбор главной копии дубля — в старой заметке")
    check(not doc["relevant"] and doc["doc"],
          "документ .md без символа — не релевантен", str(doc))
    no = M.judge_candidate(item, "src/ragraf/other.py", "совсем другой текст")
    check(not no["relevant"], "нет совпадений — не релевантен")

    print("\n=== 2. is_expected и загрузка наборов ===")
    check(M.is_expected("src/ragraf/corpus.py", item), "подстрока пути — эталон")
    check(not M.is_expected("src/ragraf/catalog.py", item), "чужой путь — не эталон")
    eval_items = M.load_eval(str(REPO / "bench" / "eval.yaml"))
    check(len(eval_items) == 16, "eval.yaml: 16 вопросов", str(len(eval_items)))
    check(all(i["paths"] for i in eval_items), "у каждого вопроса есть эталонные пути")
    defs = [i for i in eval_items if i["kind"] == "definition"]
    check(len(defs) == 7 and all(i["symbol"] for i in defs),
          "definition-вопросы несут символ", str([i["id"] for i in defs]))
    json_items = M.load_json_questions(
        str(REPO / ".work" / "bench-questions-ragraf.json"))
    check(len(json_items) == 10 and json_items[0]["paths"],
          "JSON-набор: 10 вопросов с expect-путями")

    print("\n=== 3. Рыхлый recall и скрытые позитивы ===")
    hits = [
        {"chunk_id": "c1", "path": "docs/guide.md", "start_line": 1},
        {"chunk_id": "c2", "path": "src/ragraf/corpus.py", "start_line": 75},
        {"chunk_id": "c3", "path": "src/ragraf/other.py", "start_line": 10},
    ]
    texts = {
        "c1": "corpus_hash считается по corpus.scan",
        "c2": "def corpus_hash(): return scan()",
        "c3": "совсем другой модуль без связи",
    }
    facade = FakeFacade(hits, texts)
    block = M.run_corpus(facade, [item], top=10)
    row = block["rows"][0]
    check(row["strict_recall"] == 1 and row["strict_rank"] == 2,
          "строгая оценка: эталон найден на ранге 2", str(row["strict_rank"]))
    check(row["loose_recall"] == 1, "рыхлый recall учитывает скрытый позитив")
    check(row["hidden_count"] == 1 and row["hidden_ranks"] == [1],
          "скрытый позитив: docs/guide.md ранг 1", str(row["hidden_ranks"]))
    check(row["expect_paths"] == ["src/ragraf/corpus.py"],
          "эталон не изменён пересчётом")

    no_expect = [
        {"chunk_id": "c1", "path": "docs/guide.md", "start_line": 1},
        {"chunk_id": "c3", "path": "src/ragraf/other.py", "start_line": 10},
    ]
    facade2 = FakeFacade(no_expect, texts)
    block2 = M.run_corpus(facade2, [item], top=10)
    row2 = block2["rows"][0]
    check(row2["strict_recall"] == 0 and row2["loose_recall"] == 1,
          "без эталона строго 0, с переаннотацией 1", str((row2["strict_recall"], row2["loose_recall"])))
    check(block2["strict_hits"] == 0 and block2["loose_hits"] == 1,
          "сводка различает строгую и рыхлую меры")
    check(block2["hidden_total"] >= 1, "скрытый позитив посчитан")

    print("\n=== 4. Пустой набор ===")
    empty = M.run_corpus(facade, [], top=10)
    check(empty["questions"] == 0 and empty["strict_recall"] == 0.0,
          "пустой набор — нули без деления на ноль")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
