"""Порог доказательства на пассаж: ранг не говорит, релевантен ли хит.

Зачем
    Гибридная выдача упорядочена слиянием RRF: оно сравнивает хиты МЕЖДУ
    собой, поэтому первое место достаётся любому запросу — даже такому, ответа
    на который в корпусе нет. Агент читает такой ответ как факт. Здесь
    появляется абсолютная проверка: пассаж остаётся, если он ДОКАЗЫВАЕТ
    причастность к вопросу, а не просто оказался первым в списке.

Что измерено (09.12.2026, rev-1785, 6 реальных и 4 пустых запроса)
    Косинус НЕ разделяет: пустой запрос «рецепт борща со сметаной» даёт 0.627,
    а реальный «как устроено схлопывание дублей» — 0.658. Порог по близости
    либо резал бы настоящие вопросы, либо пропускал бессмыслицу. Поэтому
    близость — только дополнительная улика с порогом по умолчанию 0 (выкл.).
    Доля слов запроса в тексте пассажа разделяет чисто: у пустых запросов
    0.00–0.33, у реальных 0.50–1.00. Отсюда порог 0.5.

Три улики, любой достаточно
    1. доля слов вопроса в тексте пассажа не ниже `share` (по умолчанию 0.5);
    2. точный код-идентификатор из вопроса (`stable_id`, `record_index_run`)
       встречается в тексте или в пути;
    3. имя файла из вопроса встречается в пути пассажа.

Границы
    Слова сравниваются по основе (первые пять символов для длинных слов):
    русская морфология иначе не даёт совпадения. Это эвристика, и она названа
    эвристикой. Модуль ничего не пишет и не знает про индекс: он отвечает
    «доказательство есть / нет» по тексту, пути и косинусу.
"""

from __future__ import annotations

import re

#: Порог доли слов вопроса в пассаже. Замер: пустые 0.00–0.33, реальные 0.50+.
MIN_WORD_SHARE = 0.5

#: Служебные слова, которые не являются доказательством причастности.
STOP = {
    "где", "как", "что", "кто", "чем", "этот", "этом", "этого", "есть", "для",
    "при", "или", "если", "уже", "все", "весь", "если", "чтобы", "также",
    "какой", "какие", "какая", "каких", "почему", "зачем", "можно", "нужно",
    "there", "where", "which", "what", "does", "this", "that", "with", "from",
    "have", "when", "how", "why",
}

TOKEN = re.compile(r"[0-9a-zа-яё_]+", re.IGNORECASE)
#: Код-идентификатор: латиница/цифры/подчёркивания, есть подчёркивание или
#: цифра — то есть это не обычное английское слово.
IDENT = re.compile(r"[a-z][a-z0-9_]{4,}", re.IGNORECASE)


def words(text: str) -> list[str]:
    """Значимые слова вопроса: строчные, от четырёх знаков, без служебных."""
    out: list[str] = []
    for token in TOKEN.findall(str(text or "")):
        low = token.lower()
        if len(low) >= 4 and low not in STOP:
            out.append(low)
    return out


def _present(word: str, text: str) -> bool:
    """Слово есть в тексте: точно либо по основе (для длинных слов)."""
    if not word:
        return False
    if word in text:
        return True
    if len(word) >= 6:
        return word[:5] in text
    return False


def coverage(question: str, text: str) -> float | None:
    """Доля значимых слов вопроса, найденных в тексте. Нет слов — None."""
    wanted = words(question)
    if not wanted:
        return None
    found = sum(1 for word in wanted if _present(word, str(text or "").lower()))
    return round(found / len(wanted), 2)


def identifiers(question: str) -> list[str]:
    """Код-имена из вопроса: `stable_id`, `record_index_run`, `rev-1785`."""
    out: list[str] = []
    for token in IDENT.findall(str(question or "")):
        low = token.lower()
        if "_" in low or any(ch.isdigit() for ch in low):
            out.append(low)
    return out


def filename_hint(question: str, path: str) -> bool:
    """Имя файла из вопроса встречается в пути пассажа (без расширения)."""
    stem = str(path or "").rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
    if len(stem) < 4:
        return False
    return stem in str(question or "").lower()


def judge(question: str, text: str, path: str, cosine: float | None,
          *, share: float = MIN_WORD_SHARE, floor: float = 0.0) -> tuple[bool, str]:
    """Оставить ли пассаж: (да/нет, чем доказано).

    Порядок улик — от самой сильной: точный идентификатор, имя файла, доля
    слов, косинус. Косинус последний намеренно: замер показал, что он не
    разделяет релевантное и пустое.
    """
    body = str(text or "").lower()
    for ident in identifiers(question):
        if ident in body or ident in str(path or "").lower():
            return True, f"идентификатор {ident}"
    if filename_hint(question, path):
        return True, "имя файла из вопроса"
    cov = coverage(question, text)
    if cov is not None and cov >= float(share):
        return True, f"слова вопроса: {int(round(cov * 100))} %"
    if floor and cosine is not None and float(cosine) >= float(floor):
        return True, f"косинус {round(float(cosine), 3)}"
    if cov is None:
        return False, "в вопросе нет значимых слов"
    return False, f"слова вопроса: {int(round(cov * 100))} %"

# ---------------------------------------------------------------------------
# ГРАФОВЫЙ СЛОЙ — реэкспорт. `label`, `is_call_kind`, `is_derived`, `how_of`,
# `classify`, `summarize` жили в этом модуле и зовутся из фасада и отчётов.
# Теперь они в `evidence_graph.py` (вид ребра — не то же, что «доказательство
# есть»), но имена оставлены: без реэкспорта ломается весь графовый слой, а
# переименование задело бы десятки адресов в документах.
from .evidence_graph import (  # noqa: E402,F401
    classify,
    describe_counts,
    how_of,
    is_call_kind,
    is_derived,
    label,
    summarize,
)
