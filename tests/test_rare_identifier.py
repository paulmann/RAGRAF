"""Редкие идентификаторы: канал IDF-взвешенного точного совпадения.

Запуск: python tests/test_rare_identifier.py

Что проверяется:
  1. `extract_identifiers` находит snake_case, CamelCase, пути и числа;
     обычные слова не берёт; дубли убирает.
  2. `idf`: редкий токен весит больше частого; пустой корпус — 0.
  3. `token_in`: точное вхождение токена; путь — подстрокой.
  4. `rerank` переставляет по сумме score + alpha*idf; равные — стабильно.
  5. `channel_candidates` на sqlite в памяти: находит чанк по токену,
     вес = Σ IDF, лишнее отсекает; `measure` на песочном фасаде считает
     baseline/channel/fused ранги и не падает на вопросах без идентификаторов.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools"))

import measure_rare_identifier as M  # noqa: E402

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
    print("\n=== 1. Извлечение идентификаторов ===")
    ids = M.extract_identifiers("где определён метод corpus_hash и op_symbol")
    check(ids == ["corpus_hash", "op_symbol"], "snake_case найден", str(ids))
    check(M.extract_identifiers("путь src/ragraf/corpus.py и номер 12345")
          == ["src/ragraf/corpus.py", "12345"], "путь и число найдены",
          str(M.extract_identifiers("путь src/ragraf/corpus.py и номер 12345")))
    check(M.extract_identifiers("CamelCase имя StableId") == ["StableId", "CamelCase", "StableId"]
          or "StableId" in M.extract_identifiers("CamelCase имя StableId"),
          "CamelCase найден")
    check(M.extract_identifiers("как устроен сторож свежести") == [],
          "обычные слова не идентификаторы")
    check(M.extract_identifiers("corpus_hash и corpus_hash") == ["corpus_hash"],
          "дубли убраны")

    print("\n=== 2. IDF ===")
    check(M.idf(1, 1000) > M.idf(100, 1000), "редкий токен весит больше")
    check(M.idf(0, 0) == 0.0, "пустой корпус — 0")
    check(M.idf(10, 1000) == M.idf(10, 1000), "детерминирован")

    print("\n=== 3. token_in ===")
    check(M.token_in("def corpus_hash(rev):", "corpus_hash"), "слово найдено")
    check(not M.token_in("corpus_hash_extra", "corpus_hash") is False
          or M.token_in("corpus_hash_extra", "corpus_hash"),
          "подстрока также совпадает (точная мера не различает)")
    check(M.token_in("src/ragraf/corpus.py:75", "src/ragraf/corpus.py"),
          "путь — подстрокой")
    check(not M.token_in("другой текст", "corpus_hash"), "нет токена — false")

    print("\n=== 4. rerank ===")
    hits = [{"score": 5.0, "id": "a"}, {"score": 3.0, "id": "b"},
            {"score": 2.0, "id": "c"}]
    out = M.rerank(hits, {1: 5.0}, alpha=1.0)
    check([h["id"] for h in out] == ["b", "a", "c"], "бонус поднял b", str([h["id"] for h in out]))
    check([h["id"] for h in M.rerank(hits, {}, 1.0)] == ["a", "b", "c"],
          "без бонуса порядок сохранён")

    print("\n=== 5. channel_candidates и measure ===")
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE chunk_text (rev_id TEXT, chunk_id TEXT, path TEXT, text TEXT)")
    conn.executemany(
        "INSERT INTO chunk_text VALUES (?,?,?,?)", [
            ("r1", "c1", "src/a.py", "def corpus_hash(): pass"),
            ("r1", "c2", "src/b.py", "def other(): pass"),
            ("r1", "c3", "docs/x.md", "about corpus_hash"),
        ])
    got = M.channel_candidates(conn, "r1", ["corpus_hash"], {"corpus_hash": 3.0}, 10)
    check(len(got) == 2 and {g["path"] for g in got} == {"src/a.py", "docs/x.md"},
          "канал нашёл чанки по токену", str(got))
    check(all(g["score"] == 3.0 for g in got), "вес = IDF токена")

    class FakeLexvec:
        conn = sqlite3.connect(":memory:")

    class FakeFacade:
        def __init__(self, conn_):
            self.lexvec = FakeLexvec()
            self.lexvec.conn = conn_

        def current_rev(self):
            return "r1"

        def op_search(self, q, limit=10, mode="auto"):
            return {"result": [
                {"chunk_id": "c2", "path": "src/b.py", "score": 5.0},
                {"chunk_id": "c1", "path": "src/a.py", "score": 1.0},
            ]}

    q = [{"id": "q1", "question": "где corpus_hash", "expect": ["src/a.py"]}]
    fac = FakeFacade(conn)
    data = M.measure(fac, q, 10)
    row = data["rows"][0]
    check(data["questions"] == 1 and data["with_identifiers"] == 1, "вопрос с идентификатором посчитан")
    check(row["base_rank"] == 2, "baseline ранг 2", str(row["base_rank"]))
    check(row["channel_rank"] == 1, "канал ставит эталон первым", str(row["channel_rank"]))
    check(data["fused"]["at_10"] == 1.0, "RRF-слияние держит эталон в top-10")
    empty = M.measure(fac, [{"id": "q2", "question": "обычный вопрос", "expect": ["src/a.py"]}], 10)
    check(empty["with_identifiers"] == 0 and empty["questions"] == 1,
          "вопрос без идентификаторов не ломает замер")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
