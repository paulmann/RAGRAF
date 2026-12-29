"""Мутационное тестирование RAG-пайплайна (mutation-testing-rag-pipeline).

Запуск: python tests/test_rag_mutations.py

Что проверяется:
  1. Операторы query formulation детерминированы: перестановка, шум, потеря
     слова; неизвестный оператор вопрос не меняет.
  2. Выбор ответа заглушкой: предложение с наибольшим пересечением слов
     вопроса; строка, цитирующая вопрос, пропускается; без пересечения —
     законный отказ «в пассажах этого нет».
  3. Инструкция с опорой даёт ссылку на пассаж и `validate` её принимает;
     инструкция без опоры даёт ответ без ссылки и `validate` отвергает
     (`no_citations`); придуманный адрес отвергается (`invented_citation`).
  4. Стенд `run_mutations`: базовые сценарии проходят, операторы дают долю
     провалов, критичные операторы видны числом; рубрика замера снимает
     `allowed_sources`.
  5. Состав операторов покрывает четыре стадии: query, retrieval, context,
     generation, config.
"""

from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools"))

import measure_rag_mutations as M  # noqa: E402
from ragraf import generate as gen  # noqa: E402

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
    """Песочница пайплайна: поиск отдаёт заранее заданные хиты и тексты."""

    def __init__(self, hits: list[dict], texts: dict[str, str]):
        self._hits = hits
        self.lexvec = FakeLexvec(texts)

    def current_rev(self) -> str:
        return "rev-test"

    def op_search(self, question: str, limit: int = 5, mode: str = "auto") -> dict:
        return {"found": bool(self._hits), "result": list(self._hits)}


def main() -> int:
    print("\n=== 1. Операторы query formulation детерминированы ===")
    q = "как считается контрольная сумма корпуса"
    rev = M.mutate_query(q, "query_shuffle")
    check(rev == " ".join(reversed(q.split())), "query_shuffle — обратный порядок слов")
    check(M.mutate_query(q, "query_shuffle") == rev, "query_shuffle детерминирован")
    noisy = M.mutate_query(q, "query_noise")
    check(noisy.startswith(q) and "пример" in noisy, "query_noise добавляет шум")
    drop = M.mutate_query(q, "query_drop")
    check(drop == " ".join(q.split()[:-1]), "query_drop теряет последнее слово")
    check(M.mutate_query("одно", "query_shuffle") == "одно",
          "одно слово перестановка не трогает")
    check(M.mutate_query(q, "unknown") == q, "неизвестный оператор вопрос не меняет")

    print("\n=== 2. Заглушка выбирает предложение и отказывает честно ===")
    passages = [
        {"path": "src/a.py", "start_line": 10, "end_line": 12,
         "text": "function stable_id (src/a.py:10)\nрешает задачу идентификатора"},
        {"path": "docs/guide.md", "start_line": 1, "end_line": 4,
         "text": "где определена функция stable_id — вопрос из рубрики"},
    ]
    score, sentence, chosen = M._pick_answer("где определена функция stable_id", passages)
    check(chosen is not None and chosen["path"] == "src/a.py",
          "строка, цитирующая вопрос, пропущена", f"{chosen}")
    check("stable_id" in sentence, "выбрано предложение с пересечением слов вопроса")
    score0, sentence0, chosen0 = M._pick_answer("абракадабра бета гамма дельта",
                                                passages)
    check(score0 == 0 and chosen0 is None, "без пересечения — ответа нет")

    print("\n=== 3. Grounding: ссылка, отсутствие ссылки, придуманный адрес ===")
    client = M.StubModel("где определена функция stable_id", passages)
    out = client.complete("prompt", system=gen.INSTRUCTION)
    verdict = gen.validate(out["text"], passages)
    check(verdict["ok"] and verdict["citations"], "инструкция с опорой — ссылка принята")
    check("src/a.py:10" in out["text"], "ссылка ведёт на выбранный пассаж")

    ungrounded = client.complete("prompt", system=M.NO_GROUNDING_INSTRUCTION)
    check("src/a.py:10" not in ungrounded["text"],
          "инструкция без опоры — ссылки нет")
    v2 = gen.validate(ungrounded["text"], passages)
    check(not v2["ok"] and v2["code"] == gen.NO_CITATIONS,
          "ответ без ссылки отвергнут валидатором", f"{v2}")

    corrupt = client.complete("prompt", system=M.CORRUPT_GROUNDING_INSTRUCTION)
    check(gen.validate(corrupt["text"], passages)["code"] == gen.NO_CITATIONS,
          "испорченная инструкция («по памяти») — тоже отказ")

    invent = M.StubModel("где определена функция stable_id", passages, invent=True)
    inv = invent.complete("prompt", system=gen.INSTRUCTION)
    v3 = gen.validate(inv["text"], passages)
    check(not v3["ok"] and v3["code"] == gen.INVENTED,
          "придуманный адрес отвергнут", f"{v3}")

    print("\n=== 4. Стенд run_mutations: база и доля провалов ===")
    hits = [{"chunk_id": "c1", "path": "src/a.py", "start_line": 10,
             "end_line": 12, "score": 1.0}]
    texts = {"c1": "function stable_id (src/a.py:10)\n"
                   "stable_id определяет идентификатор; возвращает строку."}
    facade = FakeFacade(hits, texts)
    rubric_data = {
        "schema": 1, "fixed_at": "", "source": "",
        "scenarios": [
            {"id": "stable", "question": "где определена функция stable_id",
             "expect_behavior": "answer", "required_facts": ["stable_id"],
             "allowed_sources": [], "min_citations": 1, "stratum": "normal"},
            {"id": "no-star", "question": "какая завтра погода в Москве",
             "expect_behavior": "refuse", "required_facts": [],
             "allowed_sources": [], "min_citations": 0,
             "stratum": "insufficient"},
        ],
    }
    scenarios = [dict(item) for item in rubric_data["scenarios"]]
    data = M.run_mutations(facade, rubric_data, scenarios, limit=5)
    check(data["scenarios"] == 2, "два сценария в стенде")
    check(data["base"]["passed"] == 2, "база проходит оба сценария",
          f"{data['base']}")
    check(set(data["operators"]) == {name for name, _, _ in M.OPERATORS},
          "операторы совпадают с объявленным списком")
    check(data["operators"]["gen_no_grounding"]["killed"] >= 1,
          "удаление grounding-инструкции убивает ответный сценарий")
    check(data["operators"]["query_drop"]["killed"] >= 1,
          "потеря слова запроса убивает ответный сценарий")
    stages = {block["stage"] for block in data["operators"].values()}
    check({"query", "retrieval", "context", "generation", "config"} <= stages,
          "покрыты все четыре стадии и конфиг", f"{stages}")

    print("\n=== 5. Рубрика замера снимает allowed_sources ===")
    full = [{"id": "x", "question": "q", "expect_behavior": "answer",
             "required_facts": [], "allowed_sources": ["src/a.py"],
             "min_citations": 1, "stratum": "normal"}]
    relaxed = M.build_scenarios({"scenarios": full}, {}, relax_sources=True)
    check(relaxed[0]["allowed_sources"] == [], "allowed_sources сняты")
    strict = M.build_scenarios({"scenarios": full}, {}, relax_sources=False)
    check(strict[0]["allowed_sources"] == ["src/a.py"], "строгий режим сохраняет источники")
    check(M.build_scenarios({"scenarios": full}, {}, relax_sources=False)[0]["id"] == "x",
          "id сценария сохраняется")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
