"""Бюджет ответа: объявленный потолок токенов и видимый расход.

Идея `answer-budget` (7/10, очередь идей 14j, 03.12.2026): у операций чтения
объявлен потолок контекста в токенах (`tiktoken`, `o200k_base`) и поле ответа
`budget {limit, used, truncated, reason}`. При превышении потолка выдача
сокращается детерминированно — по рангу (хвостовые элементы списка), а не
обрезкой середины элемента; при сокращении в ответе названо, сколько
отброшено и как добрать остальное (`--full` снимает потолок, `--limit`,
`--start/--end`, `symbol`).

Числа потолков — ИЗ ЗАМЕРА, а не на глаз: `tools/measure_answer_budget.py`
на фиксированном наборе `tools/data/answer_budget_ragraf.json` (10 вопросов,
корпус RAGRAF; штатные параметры каждой операции) считает токены JSON
результата. Потолок = замеренный максимум штатного ответа на наборе,
округлённый вверх до `ROUND_TO` (500). Штатный вызов остаётся под потолком;
режется ненормально большой ответ (многие совпадения одним списком, тело
огромной функции, чтение без окна строк, вызовы хаба).

`used` — токены JSON-представления `result` (то, что получает агент), а не
всего конверта: `limits`, `features` и служебные поля в цену ответа не входят.
Способ счёта назван всегда (`budget.method`): `tiktoken:o200k_base`, без
установленного tiktoken — `approx:chars/4`.
"""
from __future__ import annotations

from typing import Any

from . import measure as _measure
from . import util

# Кодировщик и способ счёта — те же, что в замере токен-экономии
# (tools/measure_token_economy.py, docs/03_implementation/TOKEN-ECONOMY.md).
BUDGET_UNIT = "tokens"
BUDGET_ENCODING = "o200k_base"
ROUND_TO = 500

# Операции чтения, на которые распространяется бюджет. Порядок — порядок
# маршрута чтения: сначала «где», потом «что».
BUDGET_OPS: tuple[str, ...] = ("search", "symbol", "code", "callers", "live_read")

# Потолки по операциям. `measured_max`/`measured_mean` — числа замера
# tools/measure_answer_budget.py (26.12.2026; наборы корпусов RAGRAF, rev-2139,
# 10 вопросов и CONBAT_BSL_WIZARD_1_91, rev-0024, 7 вопросов; всего 17 строк).
# Штатный вызов: search и symbol — limit 10, code — limit 5, callers — limit 200,
# live_read — окно по умолчанию 400 строк. Потолок = round_up_500(max по всем
# наборам). Для `code` максимум даёт класс COM на CONBAT (19 550 токенов):
# один элемент больше потолка всё равно показывается целиком, но потолок
# честно объявляет цену самого дорогого штатного ответа.
BUDGETS: dict[str, dict[str, Any]] = {
    "search": {
        "limit": 5500,
        "measured_max": 5011,
        "measured_mean": 2408,
        "measured": "17 вопросов (RAGRAF 10 + CONBAT 7), op_search(query, limit=10)",
        "rest": ('добрать остальное: `query search "<запрос>" --full` (снять '
                 'потолок) или `--limit N`; за точным фактом — `symbol`'),
        "shape": "list",
    },
    "symbol": {
        "limit": 3000,
        "measured_max": 2955,
        "measured_mean": 1326,
        "measured": "17 имён (RAGRAF 10 + CONBAT 7), op_symbol(name, limit=10)",
        "rest": ('добрать остальное: `query symbol --name <имя> --full` (снять '
                 'потолок) или `--limit N`; тело — `code`'),
        "shape": "list",
    },
    "code": {
        "limit": 20000,
        "measured_max": 19550,
        "measured_mean": 2033,
        "measured": "17 имён (RAGRAF 10 + CONBAT 7), op_code(name) — limit 5",
        "rest": ('добрать остальное: `query code --name <имя> --full` (снять '
                 'потолок) или окно строк `--start/--end`, `--limit N`'),
        "shape": "list",
    },
    "callers": {
        "limit": 3500,
        "measured_max": 3435,
        "measured_mean": 897,
        "measured": "17 имён (RAGRAF 10 + CONBAT 7), op_callers(fqn) — limit 200",
        "rest": ('добрать остальное: `query callers --name <имя> --full` (снять '
                 'потолок) или `--depth 1`, `--limit N`'),
        "shape": "items",
    },
    "live_read": {
        "limit": 6000,
        "measured_max": 5592,
        "measured_mean": 4121,
        "measured": "17 файлов (RAGRAF 10 + CONBAT 7), op_live_read(path) — окно 400 строк",
        "rest": ('добрать остальное: `query live_read --path <файл> --full` '
                 '(снять потолок) или окно строк `--start/--end`'),
        "shape": "text",
    },
}


def want_full(value: Any) -> bool:
    """Флаг `full` операции: снять потолок бюджета ответа (answer-budget).

    Обёртка фасада (`_wrap_budget`) читает `full` из вызова и применяет
    правило; сами операции зовут эту нормализацию, чтобы параметр был не
    объявлением, а значением: ложь — потолок действует, истина — снят.
    """
    return bool(value)


def warm() -> None:
    """Прогреть кодировщик токенов при импорте модуля.

    Загрузка `tiktoken` (o200k_base) стоит ~190 мс в свежем процессе. Если
    грузить её на первом ответе операции, первый же быстрый вызов платит за
    неё (замер: параллельный symbol 410 мс при пороге 300 мс, тест
    test_mcp_concurrent). Прогрев при импорте переносит цену в старт процесса,
    до замера latencies; отсутствие tiktoken — не ошибка (approx-счёт).
    """
    try:
        _measure.count_tokens("")
    except Exception:  # noqa: BLE001 — прогрев не имеет права ломать импорт
        pass


warm()


def derive_limit(measured_max: int) -> int:
    """Потолок из замера: максимум штатного ответа, округлённый вверх до 500.

    Одна формула для всех операций: потолок не «на глаз» и не среднее —
    среднее резало бы половину нормальных ответов; максимум штатного набора
    оставляет штатный путь нетронутым, а режет только ненормальный выброс.
    """
    value = max(1, int(measured_max))
    return ((value + ROUND_TO - 1) // ROUND_TO) * ROUND_TO


def tokens_of(value: Any) -> tuple[int, str]:
    """(токены, способ) JSON-представления значения — той же формой, что в замере."""
    return _measure.count_tokens(util.dumps(value))


def declared(op: str) -> dict[str, Any]:
    """Объявление потолка операции без служебных ключей формы."""
    spec = BUDGETS.get(op) or {}
    return {k: spec.get(k) for k in ("limit", "measured_max", "measured_mean", "measured")}


def _budget(limit: int, used: int, method: str, truncated: bool, reason: str,
            **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "limit": int(limit),
        "used": int(used),
        "truncated": bool(truncated),
        "reason": reason,
        "method": method,
        "unit": BUDGET_UNIT,
    }
    out.update(extra)
    return out


def _fit_prefix(items: list, limit: int, build) -> tuple[int, int, str]:
    """Наибольший префикс списка, чьи токены ≤ limit; хотя бы один элемент.

    Монотонность: JSON префикса растёт с длиной, поэтому граница ищется
    двоичным поиском — детерминированно и без перебора длинного списка.
    `build(k)` возвращает значение результата с первыми k элементами.
    """
    n = len(items)
    tok1, method = tokens_of(build(1))
    if tok1 > limit:
        return 1, tok1, method
    lo, hi = 1, n
    best_tok, best_method = tok1, method
    while lo < hi:
        mid = (lo + hi + 1) // 2
        tok, method_mid = tokens_of(build(mid))
        if tok <= limit:
            lo, best_tok, best_method = mid, tok, method_mid
        else:
            hi = mid - 1
    return lo, best_tok, best_method


def _apply_items(op: str, env: dict, spec: dict, limit: int, used: int,
                 method: str) -> dict:
    """Сократить список `result` (search/symbol/code) или его `items` (callers)."""
    result = env.get("result")
    shape = spec.get("shape")
    if shape == "list" and isinstance(result, list) and len(result) >= 1:
        items = result
        build = lambda k: items[:k]  # noqa: E731
        wrap = lambda k_val: k_val  # noqa: E731
    elif shape == "items" and isinstance(result, dict) and isinstance(result.get("items"), list) \
            and len(result["items"]) > 1:
        items = result["items"]
        build = lambda k: {**result, "items": items[:k]}  # noqa: E731
        wrap = lambda k_val: k_val  # noqa: E731
    else:
        env["budget"] = _budget(limit, used, method, False, "")
        return env
    kept, used_new, method_new = _fit_prefix(items, limit, build)
    omitted = len(items) - kept
    new_value = wrap(build(kept))
    env["result"] = new_value
    if used_new > limit:
        reason = (f"результат {used} токенов при потолке {limit}: первый элемент сам "
                  f"больше потолка ({used_new} токенов) — показан целиком, "
                  f"отброшено {omitted} из {len(items)} (середина элемента не режется)")
    else:
        reason = (f"результат {used} токенов при потолке {limit}: отброшено "
                  f"{omitted} из {len(items)} хвостовых элементов по рангу, "
                  f"оставлено {kept} лучших")
    env["budget"] = _budget(limit, used_new, method_new, True, reason,
                            kept=kept, omitted=omitted, omitted_unit="items",
                            rest=str(spec.get("rest") or ""))
    return env


def _apply_text(env: dict, spec: dict, limit: int, used: int, method: str) -> dict:
    """Сократить `result.text` (live_read) по строкам с конца, минимум одна."""
    result = env.get("result")
    if not isinstance(result, dict) or not isinstance(result.get("text"), str):
        env["budget"] = _budget(limit, used, method, False, "")
        return env
    lines = result["text"].splitlines()
    if len(lines) <= 1:
        if used > limit:
            reason = (f"результат {used} токенов при потолке {limit}: одна строка "
                      f"больше потолка — показана целиком, строк не отброшено")
            env["budget"] = _budget(limit, used, method, True, reason, kept=len(lines),
                                    omitted=0, omitted_unit="lines",
                                    rest=str(spec.get("rest") or ""))
        else:
            env["budget"] = _budget(limit, used, method, False, "")
        return env
    build = lambda k: {**result, "text": "\n".join(lines[:k])}  # noqa: E731
    kept, used_new, method_new = _fit_prefix(lines, limit, build)
    omitted = len(lines) - kept
    env["result"] = build(kept)
    if used_new > limit:
        reason = (f"результат {used} токенов при потолке {limit}: первая строка сама "
                  f"больше потолка ({used_new} токенов) — показана целиком, "
                  f"отброшено {omitted} из {len(lines)} строк")
    else:
        reason = (f"результат {used} токенов при потолке {limit}: оставлено {kept} "
                  f"строк с начала, отброшено {omitted} строк с конца")
    env["budget"] = _budget(limit, used_new, method_new, True, reason,
                            kept=kept, omitted=omitted, omitted_unit="lines",
                            rest=str(spec.get("rest") or ""))
    return env


def apply(op: str, env: Any, *, full: bool = False) -> Any:
    """Добавить `budget` к ответу операции чтения и сократить его при превышении.

    Никогда не бросает: ошибка учёта токенов не должна отнимать ответ —
    наоборот, причина пишется в `limits`, а ответ остаётся целым.
    """
    spec = BUDGETS.get(op)
    if spec is None or not isinstance(env, dict):
        return env
    limit = int(spec["limit"])
    try:
        if not env.get("found") or env.get("error"):
            env["budget"] = _budget(limit, 0, "", False, "",
                                    note="ответа нет (отказ или пусто): бюджет не расходуется")
            return env
        result = env.get("result")
        used, method = tokens_of(result)
        if env.get("answer_mode"):
            env["budget"] = _budget(
                limit, used, method, False,
                "answer_mode: текст ответа модели бюджетом чтения не сокращается")
            return env
        if full:
            env["budget"] = _budget(
                limit, used, method, False,
                "потолок снят флагом full (--full): ответ показан целиком")
            return env
        if used <= limit:
            env["budget"] = _budget(limit, used, method, False, "")
            return env
        if spec.get("shape") == "text":
            return _apply_text(env, spec, limit, used, method)
        return _apply_items(op, env, spec, limit, used, method)
    except Exception as exc:  # noqa: BLE001 — учёт токенов не должен отнимать ответ
        try:
            limits = env.setdefault("limits", [])
            if isinstance(limits, list):
                limits.append(f"бюджет ответа не посчитан: {type(exc).__name__}: {exc}")
        except Exception:  # noqa: BLE001
            pass
        return env
