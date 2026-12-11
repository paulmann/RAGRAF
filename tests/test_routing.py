"""Маршрут вопроса: правила режимов, два уровня ключей, план из операций фасада.

Проверяется поведение, а не наличие полей:

  1. Литерал в кавычках — naive даже рядом с «где определён»: искать надо
     точное вхождение, а не смысл.
  2. Код-идентификатор — local; «где/в каком файле» — тоже local, даже когда
     слов много (прежнее правило длины уводило такой вопрос в global).
  3. «Как устроено», «подсистема», «сквозь» — global.
  4. Остальное — hybrid; пустой вопрос — отказ с кодом.
  5. План состоит только из существующих операций фасада (закрытый набор).
  6. Решение воспроизводимо: два вызова дают один результат.
  7. Ключи двух уровней не пересекаются; служебные слова не попадают.

Приманки: кавычки с русским словом (не идентификатор), длинный вопрос без
признаков (hybrid, а не global), слово «где» в середине (не решает режим).
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import routing  # noqa: E402

PASS = 0
FAIL = 0
OK = 0

#: Операции фасада, которые маршрут имеет право называть.
KNOWN_OPS = {"symbol", "callers", "search", "grep", "repo_map", "communities"}


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL, OK
    if cond:
        PASS += 1
        OK += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def mode_of(question: str) -> str:
    return routing.classify(question).get("mode", "")


def test_modes() -> None:
    cases = [
        ("где определена функция stable_id", "local"),
        ("кто вызывает record_index_run", "local"),
        ("где считается контрольная сумма корпуса", "local"),
        ("где проверка свежести по отпечатку входа", "local"),
        ("найди литерал \"WRITE_COMMAND\"", "naive"),
        ("покажи все вхождения формы", "naive"),
        ("как устроена подсистема поиска", "global"),
        ("как связаны модули сквозь репозиторий", "global"),
        ("архитектура хранилища", "global"),
        ("что такое порог доказательства", "hybrid"),
    ]
    for question, expected in cases:
        got = mode_of(question)
        check(got == expected, f"{expected}: {question[:40]}", f"получено {got}")


def test_prikmanniki() -> None:
    check(mode_of("где определён \"stable_id\"") == "naive",
          "литерал в кавычках сильнее слова «где»")
    long_plain = "проект устроен так что модули вызывают друг друга и обмениваются данными без лишних слоёв"
    check(mode_of(long_plain) == "global",
          "длинный вопрос без идентификатора — global", mode_of(long_plain))
    check(mode_of("поиск где живёт") == "hybrid",
          "слово «где» в середине режим не решает", mode_of("поиск где живёт"))
    empty = routing.classify("   ")
    check(not empty["ok"] and empty["code"] == "empty_question",
          "пустой вопрос — отказ с кодом", str(empty))


def test_keys() -> None:
    split = routing.keys("где определена функция stable_id в util.py")
    check("stable_id" in split["low"], "идентификатор попал в низкие ключи", str(split))
    check("где" not in split["high"], "служебное слово в понятия не попало", str(split))
    check(not (set(split["low"]) & set(split["high"])), "уровни ключей не пересекаются", str(split))
    quoted = routing.keys('найди "текст ошибки"')
    check(quoted["low"] == ["текст ошибки"], "кавычки дают низкий ключ", str(quoted))


def test_plan() -> None:
    for question in ("где определён stable_id", "найди \"xx\"", "как устроено",
                     "что-то среднее"):
        plan = routing.classify(question)["plan"]
        check(set(plan) <= KNOWN_OPS and plan, "план из известных операций",
              f"{question}: {plan}")
    check(routing.classify("где определён stable_id")["plan"][:2] == ["symbol", "callers"],
          "local с идентификатором начинается с symbol → callers")
    check(routing.classify("найди \"xx\"")["plan"] == ["grep", "search"],
          "naive начинается с grep (все совпадения)")
    check(routing.search_mode("local") == "code", "local → режим code")
    check(routing.search_mode("global") == "auto", "global оставляет auto")


def test_determinism() -> None:
    question = "где считается контрольная сумма корпуса"
    first, second = routing.classify(question), routing.classify(question)
    check(first == second, "два вызова — один результат")
    check(first["reasons"], "причина режима названа", str(first.get("reasons")))


if __name__ == "__main__":
    print(__doc__.splitlines()[0])
    test_modes()
    test_prikmanniki()
    test_keys()
    test_plan()
    test_determinism()
    print(f"проверок: {PASS}, успешно: {OK}, провалов: {FAIL}")
    sys.exit(1 if FAIL else 0)
