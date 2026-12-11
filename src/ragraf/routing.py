"""Маршрутизация вопроса: режим поиска, два уровня ключей и план операций.

Зачем
    У `search` есть режимы (auto/code/docs/themes), у документного слоя —
    уровни (local/global/both). Агент выбирает их сам, и выбор виден только по
    результату: вопрос «где определён X» тащит документы, а вопрос «как
    устроена фича» отвечается пятёркой чанков без графа. Здесь выбор
    называется ДО вызова: режим, ключи двух уровней и план операций.

Почему правила, а не модель
    Маршрут должен быть воспроизводим и объясним: один и тот же вопрос — один
    и тот же режим, и в ответе видно, какое слово его решило. Модель здесь
    дала бы несравнимые прогоны и стоила бы вызова на каждый вопрос.

Четыре режима (по мотивам LightRAG, перенесено на код)
    local   — точечный вопрос: код-идентификатор или «где определён», «кто
              вызывает». Дешёвый путь: symbol → search(code) → callers.
    naive   — литерал: строка в кавычках, hex, ALL_CAPS с цифрами. Путь:
              grep (все совпадения) → search.
    global  — устройство: «как устроено», «архитектура», «подсистема»,
              «сквозь репозиторий». Путь: repo_map → communities → search.
    hybrid  — остальное: search, при наличии идентификатора — symbol.

Границы
    Модуль не читает индекс и не вызывает операции: он отвечает планом.
    Существование каждой операции плана проверяет фасад — план, называющий
    несуществующую операцию, был бы обещанием.
"""

from __future__ import annotations

import re

MODES = ("local", "global", "hybrid", "naive")

#: Служебные слова: в ключи не идут, режим не решают.
STOP = {
    "где", "как", "что", "кто", "чем", "этот", "этом", "этого", "есть", "для",
    "при", "или", "если", "уже", "все", "весь", "чтобы", "также", "какой",
    "какие", "какая", "каких", "почему", "зачем", "можно", "нужно", "него",
    "нее", "них", "там", "тут", "очень", "просто", "именно",
    "the", "and", "for", "with", "from", "what", "where", "which", "when",
    "how", "why", "does", "this", "that", "there", "have",
}

WORD = re.compile(r"[0-9a-zа-яё_]+", re.IGNORECASE)
QUOTED = re.compile(r"\"[^\"]{2,}\"|'[^']{2,}'|`[^`]{2,}`")
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")

LOCAL_HINTS = ("где определ", "где объявл", "кто вызывает", "кто зовёт",
               "какие вызовы", "callers", "определение функции", "сигнатура")
GLOBAL_HINTS = ("как устроен", "как устроена", "как устроено", "архитектур",
                "из чего состоит", "подсистем", "компонент", "сквозь",
                "в целом", "обзор", "как связан", "как работает фича",
                "устройство", "структура проекта", "как реализован")
LITERAL_HINTS = ("литерал", "literal", "точное совпадение", "все вхождения",
                 "все совпадения")
DOC_HINTS = ("документ", "тз", "статья", "инструкц", "правил", "readme",
             "спецификац", "описан")


def _words(text: str) -> list[str]:
    return [token.lower() for token in WORD.findall(str(text or ""))
            if len(token) >= 3 and token.lower() not in STOP]


def keys(question: str) -> dict:
    """Ключи двух уровней: низкоуровневые (идентификаторы, литералы) и понятия."""
    text = str(question or "")
    low: list[str] = []
    for match in QUOTED.finditer(text):
        token = match.group(0)[1:-1].strip()
        if token and token not in low:
            low.append(token)
    for match in IDENT.finditer(text):
        token = match.group(0)
        looks_code = ("_" in token or any(ch.isdigit() for ch in token)
                      or sum(1 for ch in token[1:] if ch.isupper()) >= 2)
        if looks_code and token.lower() not in STOP and token not in low:
            low.append(token)
    for match in re.finditer(r"\b0x[0-9a-fA-F]+\b|\b\d{3,}\b", text):
        if match.group(0) not in low:
            low.append(match.group(0))
    high = [word for word in _words(text) if word not in {item.lower() for item in low}]
    return {"low": low, "high": high}


def classify(question: str) -> dict:
    """Режим, ключи, план операций, причины и уверенность. Без модели."""
    text = str(question or "").strip()
    if not text:
        return {"ok": False, "code": "empty_question", "mode": "",
                "keys": {"low": [], "high": []}, "plan": [], "reasons": [],
                "confidence": 0.0}
    lowered = text.lower()
    split = keys(text)
    reasons: list[str] = []
    quoted = [match.group(0) for match in QUOTED.finditer(text)]
    literal_hint = any(hint in lowered for hint in LITERAL_HINTS)
    local_hint = any(hint in lowered for hint in LOCAL_HINTS)
    global_hint = any(hint in lowered for hint in GLOBAL_HINTS)

    # Порядок решает спор: литерал в кавычках — это naive даже когда рядом
    # стоит «где определён»: искать надо точное вхождение, а не смысл.
    if quoted or literal_hint:
        mode = "naive"
        reasons.append("литерал в кавычках" if quoted else "просьба о точном совпадении")
    elif split["low"]:
        mode = "local"
        reasons.append(f"код-идентификатор: {split['low'][0]}")
        if local_hint:
            reasons.append("вопрос о месте определения или вызовах")
    elif lowered.startswith(("где ", "где,", "в каком файле", "where ")):
        # «Где» спрашивает МЕСТО в коде, а не устройство: длинный вопрос с
        # четырьмя понятиями уходил в global только из-за длины, и маршрут терял
        # дешёвый путь. Замер 11.12.2026: на наборе RAGRAF auto 7/10 и средний
        # ранг 7,43, режим code — 8/10 и ранг 2,88 (BENCH-HISTORY §3).
        mode = "local"
        reasons.append("вопрос о месте в коде (где/в каком файле)")
    elif global_hint:
        mode = "global"
        reasons.append("вопрос об устройстве, а идентификатора нет")
    elif len(split["high"]) >= 4:
        mode = "global"
        reasons.append("длинный вопрос без идентификатора: спрашивают о целом")
    else:
        mode = "hybrid"
        reasons.append("явного признака нет: слияние каналов")

    if any(hint in lowered for hint in DOC_HINTS):
        reasons.append("в вопросе есть документная тема")
    confidence = 0.9 if mode in ("naive",) else (0.8 if mode == "local" else (0.7 if mode == "global" else 0.5))
    return {"ok": True, "code": "", "mode": mode, "keys": split,
            "plan": plan_for(mode, bool(split["low"])),
            "reasons": reasons, "confidence": confidence,
            "docs": any(hint in lowered for hint in DOC_HINTS)}


def plan_for(mode: str, has_identifier: bool = False) -> list[str]:
    """Операции под режим; имена — реальные операции фасада."""
    if mode == "naive":
        return ["grep", "search"]
    if mode == "local":
        return (["symbol", "callers", "search"] if has_identifier
                else ["search", "symbol"])
    if mode == "global":
        return ["repo_map", "communities", "search"]
    return (["search", "symbol"] if has_identifier else ["search"])


def search_mode(mode: str) -> str:
    """Режим `search`, соответствующий маршруту (аргумент существующей операции)."""
    return {"local": "code", "naive": "auto", "global": "auto",
            "hybrid": "auto"}.get(mode, "auto")
