"""Гейт переписывания запроса: детерминированная нормализация, утечка, решение.

Зачем отдельный модуль. Карточка `query-rewrite-gate` (14j, 2026-12-26)
просит не включать LLM-rewrite глобально: сравнить исходный запрос,
детерминированную нормализацию с глоссарием, сильную и локальную модели и
честно назвать признаки утечки. Здесь живёт только измеримая часть:
нормализация, детерминированное расширение, поиск признаков утечки в
переписанном запросе и правило допуска. Сам вызов модели и замер — в
`tools/measure_query_rewrite.py`; настройка включения по умолчанию ВЫКЛ.

Границы. Модуль не вызывает LLM и не читает индекс. `detect_leak` не
печатает и не возвращает значения секретов — только имя сработавшей записи
или признак «похоже на секрет».
"""

from __future__ import annotations

import re
from pathlib import Path

_WS_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[!?;:«»\"“”„…]+")
_NUM_RE = re.compile(r"\d+(?:[.,]\d+)?")
_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[\\/]|(?:src|docs|tools|tests|config|community|enterprise|"
    r"bench|plugin|integrations|scripts)/)[^\s,;)\]\}'\"]+")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{3,}")
_SECRET_LIKE_RE = re.compile(
    r"(?i)(sk-[a-z0-9]{8,}|ghp_[a-z0-9]{8,}|bearer\s+\S{8,}|"
    r"-----begin [a-z ]+-----|api[_-]?key\s*[:=]\s*\S+)")
_NUMERIC_WORDS_RE = re.compile(
    r"(?i)\b(сколько|числ\w*|процент\w*|count|how many|number of|digit\w*)\b|\d")


def normalize_query(text: str) -> str:
    """Детерминированная нормализация запроса без модели.

    Что делает и почему только это: убирает лишние пробелы, варианты «ё» и
    вопросительную пунктуацию. Регистр и подчёркивания сохраняются: запрос
    бывает фрагментом имени кода, и нижний регистр сломал бы точное
    совпадение. Никаких синонимов и перефразировок здесь нет — они меняют
    смысл запроса и должны быть видны отдельным полем.
    """
    out = str(text or "").replace("ё", "е").replace("Ё", "Е")
    out = _PUNCT_RE.sub(" ", out)
    out = _WS_RE.sub(" ", out).strip()
    return out


def _glossary_terms(query: str, root: str | None) -> tuple[list[str], list[str]]:
    """Слова детерминированного расширения: синонимы корпуса и глоссарий."""
    terms: list[str] = []
    sources: list[str] = []
    try:
        from . import synonyms as synonyms_mod

        concepts = synonyms_mod.load(Path(root)) if root else None
        if concepts is not None:
            addition, _hits = concepts.expand(query)
            if addition:
                terms.extend(str(w) for w in addition.split() if w)
                sources.append("synonyms")
    except Exception:  # noqa: BLE001 — расширение необязательно
        pass
    try:
        from . import glossary as glossary_mod

        if glossary_mod.ru_words(query):
            book = glossary_mod.load()
            added, _hits = book.expand(query)
            if added:
                terms.extend(str(w) for w in added if w)
                sources.append("glossary")
    except Exception:  # noqa: BLE001 — глоссарий необязателен
        pass
    return list(dict.fromkeys(terms)), sources


def deterministic_rewrite(query: str, root: str | None = None) -> dict:
    """Нормализация + глоссарий/синонимы корпуса без LLM.

    Возвращает исходный и итоговый запрос, добавленные термины и источники.
    Итоговый запрос — нормализованный исходный плюс только те термины, которых
    в нём ещё нет (сравнение без регистра).
    """
    normalized = normalize_query(query)
    terms, sources = _glossary_terms(normalized, root)
    present = normalized.lower()
    added = [t for t in terms if t.lower() not in present]
    combined = normalized if not added else f"{normalized} {' '.join(added)}"
    return {
        "original": str(query or ""),
        "normalized": normalized,
        "terms": added,
        "sources": sources,
        "query": combined,
    }


def is_numeric_question(text: str) -> bool:
    """Точный числовой вопрос: HyDE/rewrite на них проигрывает dense.

    Признак намеренно простой и объяснимый: цифра или числовое слово
    («сколько», «процент», count). Карточка прямо говорит отключать rewrite
    на числовых вопросах, поэтому признак не должен зависеть от модели.
    """
    return bool(_NUMERIC_WORDS_RE.search(str(text or "")))


def detect_leak(original: str, rewritten: str, secret_scan=None) -> dict:
    """Признаки утечки в переписанном запросе относительно исходного.

    Что считается признаком:
      * путь файла (`src/...`, `C:\\...`), которого не было в исходном запросе;
      * число, которого не было в исходном запросе;
      * латинский идентификатор, которого не было в исходном запросе;
      * строка, похожая на секрет (по шаблону);
      * совпадение со значением из хранилища секретов, если передан `secret_scan`
        (функция возвращает имя записи или пустую строку; значение не выходит).

    Это сигнал для решения гейта, а не доказательство атаки: добавленный
    идентификатор может быть полезным переводом термина. Поэтому результат
    перечисляет ВСЕ сработавшие признаки, а не только булево.
    """
    original = str(original or "")
    rewritten = str(rewritten or "")
    low_orig = original.lower()
    orig_paths = set(m.group(0) for m in _PATH_RE.finditer(original))
    orig_nums = set(_NUM_RE.findall(original))
    orig_idents = {m.group(0).lower() for m in _IDENT_RE.finditer(original)}
    added_paths = sorted({m.group(0) for m in _PATH_RE.finditer(rewritten)}
                         - orig_paths)
    added_numbers = sorted(set(_NUM_RE.findall(rewritten)) - orig_nums)
    added_identifiers = sorted(
        {m.group(0) for m in _IDENT_RE.finditer(rewritten)
         if m.group(0).lower() not in orig_idents
         and m.group(0).lower() not in low_orig
         # «Имя» — кодоподобный токен (snake_case, camelCase, КАПС), а не
         # обычное английское слово перевода из глоссария.
         and ("_" in m.group(0) or bool(re.search(r"[a-z][A-Z]", m.group(0)))
              or m.group(0).isupper())})
    secret_like = bool(_SECRET_LIKE_RE.search(rewritten))
    secret_name = ""
    secret_status = ""
    if callable(secret_scan):
        try:
            result = secret_scan(rewritten)
            if isinstance(result, tuple):
                secret_name = str(result[0] or "")
                secret_status = str(result[1] if len(result) > 1 else "")
            else:
                secret_name = str(result or "")
                secret_status = "found" if secret_name else "clean"
        except Exception as exc:  # noqa: BLE001 — проверка не роняет замер
            secret_status = f"unavailable: {type(exc).__name__}"
    signals = {
        "paths": added_paths,
        "numbers": added_numbers,
        "identifiers": added_identifiers,
        "secret_like": secret_like,
        "secret_name": secret_name,
        "secret_status": secret_status,
    }
    signals["leak"] = bool(
        added_paths or added_numbers or added_identifiers or secret_like or secret_name)
    return signals


def gate_decision(*, enabled: bool = False, model_strength: str = "strong",
                  model_available: bool = True, leak: bool = False,
                  numeric: bool = False, tokens_estimate: int = 0,
                  budget: int = 0) -> dict:
    """Можно ли включать rewrite для этого запроса.

    Правило карточки: по умолчанию ВЫКЛ; только сильная модель; слабая или
    локальная не допускается; при признаке утечки и на числовых вопросах
    rewrite выключается; при заданном бюджете токенов — отказ выше бюджета.
    Возвращает `allowed` и список причин (пустой — можно).
    """
    reasons: list[str] = []
    if not enabled:
        reasons.append("rewrite_disabled_by_default")
    if not model_available:
        reasons.append("model_unavailable")
    if str(model_strength or "").strip().lower() != "strong":
        reasons.append("model_not_strong")
    if leak:
        reasons.append("leak_detected")
    if numeric:
        reasons.append("numeric_question")
    if budget and int(tokens_estimate or 0) > int(budget):
        reasons.append("over_token_budget")
    return {"allowed": not reasons, "reasons": reasons}
