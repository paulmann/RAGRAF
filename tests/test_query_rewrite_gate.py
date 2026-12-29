"""Гейт переписывания запроса: нормализация, утечка, правило допуска.

Карточка `query-rewrite-gate` (14j, 2026-12-26). Проверяется поведение:
  1. normalize_query: ё→е, пунктуация вопроса, пробелы, регистр/подчёркивания
     сохраняются.
  2. deterministic_rewrite: возвращает нормализованный запрос и термины, не
     дублирует уже присутствующие слова.
  3. is_numeric_question: цифры и числовые слова — да, обычный вопрос — нет.
  4. detect_leak: пути/числа/кодоподобные идентификаторы/секреты; обычный
     перевод без них утечкой не считается; имя секрета приходит без значения.
  5. gate_decision: по умолчанию ВЫКЛ; сильная модель без утечки и не число
     допускается только при enabled=True; слабая/локальная, утечка, число и
     превышение бюджета — отказ с причиной.

Запуск: python tests/test_query_rewrite_gate.py
"""
from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import queryrewrite  # noqa: E402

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
    print("1. Нормализация")
    check(queryrewrite.normalize_query("  Где   ёлка?  ") == "Где елка",
          "пробелы, ё и вопросительный знак нормализованы")
    check(queryrewrite.normalize_query("corpus_hash !!!") == "corpus_hash",
          "подчёркивание и регистр идентификатора сохранены")
    check(queryrewrite.normalize_query("") == "", "пустой запрос — пустая строка")

    print("2. Детерминированное расширение")
    det = queryrewrite.deterministic_rewrite("контрольная сумма корпуса")
    check(det["original"] == "контрольная сумма корпуса"
          and det["normalized"] == "контрольная сумма корпуса",
          "исходный и нормализованный запрос сохранены")
    check(isinstance(det["query"], str) and det["query"].startswith(det["normalized"]),
          "итоговый запрос начинается с нормализованного")
    check(isinstance(det["terms"], list) and isinstance(det["sources"], list),
          "термины и источники — списки")
    for term in det["terms"]:
        check(term.lower() not in det["normalized"].lower(),
              f"термин «{term}» не дублирует исходные слова")

    print("3. Числовой вопрос")
    check(queryrewrite.is_numeric_question("сколько стоит лицензия") is True,
          "«сколько» — числовой вопрос")
    check(queryrewrite.is_numeric_question("Recall@5 на 50 кандидатах") is True,
          "цифра в вопросе — числовой вопрос")
    check(queryrewrite.is_numeric_question("где считается контрольная сумма") is False,
          "обычный вопрос — не числовой")

    print("4. Признаки утечки")
    clean = queryrewrite.detect_leak(
        "контрольная сумма корпуса", "контрольная сумма корпуса corpus checksum")
    check(clean["leak"] is False, "обычные слова перевода — не утечка", str(clean))
    path_leak = queryrewrite.detect_leak(
        "где считается сумма", "где считается сумма src/ragraf/corpus.py")
    check(path_leak["leak"] is True and path_leak["paths"] == ["src/ragraf/corpus.py"],
          "добавленный путь — утечка")
    num_leak = queryrewrite.detect_leak("порог доказательства", "порог 0.5 evidence")
    check(num_leak["leak"] is True and "0.5" in num_leak["numbers"],
          "добавленное число — утечка")
    ident_leak = queryrewrite.detect_leak("свежесть корпуса", "corpus_hash freshness")
    check(ident_leak["leak"] is True and "corpus_hash" in ident_leak["identifiers"],
          "кодоподобный идентификатор — утечка")
    secret_like = queryrewrite.detect_leak("ключ api", "Bearer abcdefgh12345678")
    check(secret_like["leak"] is True and secret_like["secret_like"] is True,
          "строка вида секрета — признак утечки")
    with_secret = queryrewrite.detect_leak(
        "вопрос", "вопрос", secret_scan=lambda _t: ("ragraf-llm-api-key", "found"))
    check(with_secret["leak"] is True
          and with_secret["secret_name"] == "ragraf-llm-api-key",
          "совпадение с хранилищем секретов: имя без значения")
    unavailable = queryrewrite.detect_leak(
        "вопрос", "вопрос", secret_scan=lambda _t: (_ for _ in ()).throw(RuntimeError()))
    check(unavailable["leak"] is False
          and str(unavailable["secret_status"]).startswith("unavailable:"),
          "недоступное хранилище названо и не роняет проверку")

    print("5. Правило допуска")
    default = queryrewrite.gate_decision()
    check(default["allowed"] is False
          and "rewrite_disabled_by_default" in default["reasons"],
          "по умолчанию rewrite выключен")
    ok = queryrewrite.gate_decision(enabled=True, model_strength="strong")
    check(ok["allowed"] is True and ok["reasons"] == [], "сильная модель допускается")
    weak = queryrewrite.gate_decision(enabled=True, model_strength="weak")
    check(weak["allowed"] is False and "model_not_strong" in weak["reasons"],
          "слабая модель не допускается (приманка: локальная 35B)")
    local = queryrewrite.gate_decision(enabled=True, model_strength="local")
    check(local["allowed"] is False and "model_not_strong" in local["reasons"],
          "локальная модель не допускается")
    leak = queryrewrite.gate_decision(enabled=True, model_strength="strong", leak=True)
    check(leak["allowed"] is False and "leak_detected" in leak["reasons"],
          "при утечке — отказ")
    numeric = queryrewrite.gate_decision(enabled=True, model_strength="strong", numeric=True)
    check(numeric["allowed"] is False and "numeric_question" in numeric["reasons"],
          "на числовом вопросе — отказ")
    over = queryrewrite.gate_decision(enabled=True, model_strength="strong",
                                      tokens_estimate=500, budget=100)
    check(over["allowed"] is False and "over_token_budget" in over["reasons"],
          "превышение бюджета токенов — отказ")
    no_model = queryrewrite.gate_decision(enabled=True, model_strength="strong",
                                          model_available=False)
    check(no_model["allowed"] is False and "model_unavailable" in no_model["reasons"],
          "недоступная модель — отказ")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
