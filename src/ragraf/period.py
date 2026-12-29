# -*- coding: utf-8 -*-
"""Разбор периода из вопроса и пересечение с интервалом действия документа.

Зачем. «Письма за прошлый месяц», «отчёты за Q3 2025», «последняя версия» —
период назван в самом вопросе, но поиск ищет по смыслу и возвращает всё
похожее. У документного слоя RAGRAF есть интервалы действия
(`valid_from` / `valid_to`), не хватает разбора вопроса и применения
интервала к выбору.

Границы. Разбираются только явные выражения периода (русские и `Qn YYYY`);
слово «версия» без «последняя» периодом не считается. Интервал возвращается
полуоткрытым `[from, to)` в ISO-датах; `valid_to` документа в провенансе
включителен, это учтено в `overlaps`. Документ без дат не выбрасывается —
он помечается `unknown`.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4}
_RU_MONTHS = {
    "январ": 1, "феврал": 2, "март": 3, "апрел": 4, "ма": 5, "июн": 6,
    "июл": 7, "август": 8, "сентябр": 9, "октябр": 10, "ноябр": 11, "декабр": 12,
}


def _empty(reason: str = "") -> dict[str, Any]:
    return {"found": False, "kind": "", "label": "", "from": None, "to": None,
            "latest": False, "reason": reason}


def _result(kind: str, label: str, start: date | None = None,
            end: date | None = None, *, latest: bool = False) -> dict[str, Any]:
    return {
        "found": True, "kind": kind, "label": label,
        "from": start.isoformat() if start else None,
        "to": end.isoformat() if end else None,
        "latest": latest, "reason": "",
    }


def _month_range(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return start, end


def _quarter_range(year: int, quarter: int) -> tuple[date, date]:
    start_month = 3 * (quarter - 1) + 1
    start = date(year, start_month, 1)
    end_month = start_month + 3
    end = date(year + 1, 1, 1) if end_month > 12 else date(year, end_month, 1)
    return start, end


def parse_period(text: str, now: date | str | None = None) -> dict[str, Any]:
    """Разобрать период из текста вопроса; `found=False`, если явного нет."""
    if isinstance(now, str):
        base = date.fromisoformat(now)
    elif isinstance(now, date):
        base = now
    else:
        base = date.today()
    raw = str(text or "")
    s = raw.casefold().replace("ё", "е")
    if not s.strip():
        return _empty("пустой вопрос")

    # «последняя версия / latest» — не интервал, а сортировка по дате.
    if re.search(r"(?:последн\w*|latest)\s+(?:верси\w*|редакц\w*|документ\w*|"
                 r"письм\w*|отчет\w*|отчёт\w*|файл\w*)", s) or re.search(r"\blatest\b", s):
        return _result("latest", "последняя версия", latest=True)

    # Явный квартал: Q3 2025 / Q3 / 3 квартал 2024 / III квартал 2024.
    match = re.search(r"(?<![a-z0-9])q\s*([1-4])\s*(\d{4})?(?![0-9])", s)
    if not match:
        match = re.search(
            r"\b([1-4]|iii|ii|iv|i)\s*-?\s*квартал\w*(?:\s*(\d{4}))?", s)
    if match:
        token = match.group(1).lower()
        quarter = int(token) if token.isdigit() else _ROMAN.get(token, 0)
        year_token = match.group(2) if match.lastindex and match.lastindex >= 2 else None
        year = int(year_token) if year_token else base.year
        if 1 <= quarter <= 4:
            start, end = _quarter_range(year, quarter)
            return _result("quarter", f"Q{quarter} {year}", start, end)

    # Прошлый / этот квартал (год вычисляется от now).
    if re.search(r"(?:прошл\w*|предыдущ\w*)\s+квартал\w*", s):
        q = (base.month - 1) // 3  # 0..3; предыдущий квартал
        year, prev_q = base.year, q
        if prev_q == 0:
            year, prev_q = base.year - 1, 4
        start, end = _quarter_range(year, prev_q)
        return _result("quarter", f"прошлый квартал (Q{prev_q} {year})", start, end)
    if re.search(r"(?:эт\w+|текущ\w+|нынешн\w+)\s+квартал\w*", s):
        q = (base.month - 1) // 3 + 1
        start, end = _quarter_range(base.year, q)
        return _result("quarter", f"этот квартал (Q{q} {base.year})", start, end)

    # Год: «в 2024», «за 2024 год», «2024 году».
    match = re.search(r"(?:в|во|за|по|на)\s+(\d{4})(?:\s*год\w*)?", s)
    if not match:
        match = re.search(r"\b(\d{4})\s*год\w*", s)
    if match:
        year = int(match.group(1))
        if 1900 <= year <= 2200:
            return _result("year", f"{year} год", date(year, 1, 1), date(year + 1, 1, 1))

    # Месяц: прошлый / этот.
    if re.search(r"(?:прошл\w*|предыдущ\w*)\s+месяц\w*", s):
        year, month = base.year, base.month - 1
        if month == 0:
            year, month = base.year - 1, 12
        start, end = _month_range(year, month)
        return _result("month", f"прошлый месяц ({year}-{month:02d})", start, end)
    if re.search(r"(?:эт\w+|текущ\w+|нынешн\w+)\s+месяц\w*", s):
        start, end = _month_range(base.year, base.month)
        return _result("month", f"этот месяц ({base.year}-{base.month:02d})",
                       start, end)

    # Месяц с названием и годом: «за март 2025».
    match = re.search(r"(?:в|во|за)\s+([а-я]+)\s+(\d{4})", s)
    if match:
        stem = match.group(1)[:6]
        for key, month in _RU_MONTHS.items():
            if stem.startswith(key[:4]) and len(key) >= 3:
                start, end = _month_range(int(match.group(2)), month)
                return _result("month", f"{match.group(1)} {match.group(2)}",
                               start, end)

    # Дни: «за 7 дней», «последние 30 дней», «недавно», «сегодня», «вчера».
    match = re.search(r"(?:последн\w*\s+|за\s+)?(\d{1,3})\s*(?:дн\w*|день)", s)
    if match:
        days = max(1, int(match.group(1)))
        start = base - timedelta(days=days)
        return _result("days", f"последние {days} дн.", start,
                       base + timedelta(days=1))
    if re.search(r"\bнедавно\b", s):
        return _result("days", "недавно (30 дней)",
                       base - timedelta(days=30), base + timedelta(days=1))
    if re.search(r"\bсегодня\b", s):
        return _result("day", "сегодня", base, base + timedelta(days=1))
    if re.search(r"\bвчера\b", s):
        return _result("day", "вчера", base - timedelta(days=1), base)

    return _empty("явного периода в вопросе нет")


def overlaps(version: dict[str, Any] | None, start: str, end: str) -> str:
    """Пересечение интервала версии документа с полуоткрытым `[start, end)`.

    Возвращает `in` | `out` | `unknown`. `valid_to` документа в провенансе
    ВКЛЮЧИТЕЛЕН (`contains`: `day > end` — вне), поэтому конец версии
    сравнивается как `valid_to >= start`; у периода конец исключительный.
    Документ без дат — `unknown`, его не выбрасываем.
    """
    if not isinstance(version, dict):
        return "unknown"
    v_from = str(version.get("valid_from") or "").strip() or None
    v_to = str(version.get("valid_to") or "").strip() or None
    if not v_from and not v_to:
        return "unknown"
    # полуоткрытый период [start, end): версия кончается раньше start → вне
    if v_to and v_to < start:
        return "out"
    if v_from and v_from >= end:
        return "out"
    if v_from and v_to and v_from > v_to:
        return "unknown"
    return "in"
