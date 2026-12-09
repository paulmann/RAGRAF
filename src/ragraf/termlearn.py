"""Выученные пары «русское слово → слово идентификатора» из doc-комментариев.

ЗАЧЕМ УЧИТЬСЯ, А НЕ ТОЛЬКО ЧИТАТЬ СЛОВАРЬ
    Рукописный глоссарий (`glossary.py`) знает общие термины, но не знает
    предметной лексики конкретного проекта: что «транспозиция» здесь — это
    `Transposition`, а «политика разряда» — `DischargePolicy`. Писать это руками
    для каждого корпуса нельзя: словарь не появится.

    Зато в самом коде есть готовая связь: у сущности бывает **описание**, и оно
    написано на языке вопроса. Замер 09.12.2026: в корпусе CONBAT 1 537
    doc-блоков, и над `DischargePolicy` написано «Политика разряда». Это и есть
    пара, которую остаётся только прочитать.

ЧТО СЧИТАЕТСЯ ПАРОЙ
    Для сущности с описанием:
      * русская сторона — стебли слов описания (`glossary.stem_ru`);
      * английская — СЛОВА ИМЕНИ (`util.split_words`: `DischargePolicy` →
        discharge, policy), а не всё описание целиком.
    Вес пары — сколько разных сущностей её подтвердили. Одна сущность — вес 1;
    «ток» → current у десяти методов расчёта — вес 10.

ГРАНИЦЫ
    * Пары живут в индексе корпуса (`term_map` в лексическом хранилище) и
      пересчитываются вместе с ним: это факт о коде, а не о языке.
    * Слово описания короче 3 букв не участвует: «и», «в», «на» дали бы шум.
    * Связь «описание → имя» — это ВЫВОД, а не утверждение автора кода: поэтому
      она только ДОБАВЛЯЕТ слова к запросу и никогда не заменяет исходные, а её
      вклад в ответ называется (`terms_applied` с `source=learned`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import glossary, util

#: Описание в заголовке чанка: `вид имя (путь:строка) — описание`.
_HEAD_RE = re.compile(r"^[^\n]*?\([^)\n]*\)\s+—\s+(?P<doc>[^\n]{1,240})")


@dataclass(frozen=True)
class Pair:
    """Пара «русский стебель → слово идентификатора» с весом."""

    ru: str
    en: str
    weight: int


#: Структурные слова идентификаторов: они есть в любом корпусе и ничему не
#: учат. Замер 09.12.2026: без этого списка выучились пары «прибор → tests»
#: (вес 38!), «таблица → model/channel», «порт → memory/async/budget» — вес
#: большой, смысла нет. Это слова-КОНТЕЙНЕРЫ (тесты, формы, фабрики), а не
#: понятия предметной области.
STRUCT_WORDS = frozenset(
    """test tests spec specs mock mocks fake stubs stub sample samples example
    helper helpers util utils utility utilities manager factory builder service
    provider repository repo extensions extension form forms program assembly app
    main core common shared base abstract interface impl impls
    info metadata data item items value values result results args arg params
    param options option config cfg settings setting defaults default temp tmp
    mockup fixture fixtures golden assets testdata""".split()
)


def _meaningful(word: str) -> bool:
    """Годится ли слово идентификатора в пару: не структурное и не слишком короткое."""
    low = word.lower()
    return len(low) >= 3 and low not in STRUCT_WORDS


def doc_of_chunk(text: str) -> str:
    """Описание из заголовка чанка (пустая строка, если описания нет)."""
    first = (text or "").split("\n", 1)[0]
    found = _HEAD_RE.match(first)
    return found.group("doc").strip() if found else ""


def learn(chunks) -> list[Pair]:
    """Пары из чанков: описание ↔ слова имени символа.

    `chunks` — `ChunkRec` из извлекателя: у символьного чанка в заголовке уже
    лежит описание (его положил `chunks_for_language`), а в `text` — имя.
    """
    counts: dict[tuple[str, str], set[str]] = {}
    for chunk in chunks:
        if getattr(chunk, "source_kind", "") != "symbol":
            continue
        doc = doc_of_chunk(getattr(chunk, "text", ""))
        if not doc:
            continue
        # Имя символа — первое слово заголовка после вида: `method Current (…)`.
        head = (chunk.text or "").split("\n", 1)[0]
        name = ""
        parts = head.split()
        if len(parts) >= 2:
            name = parts[1]
        words = {w for w in util.split_words(name) if _meaningful(w)}
        if not words:
            continue
        for ru in glossary.ru_words(doc):
            if len(ru) < 3:
                continue
            stem = glossary.stem_ru(ru)
            if len(stem) < 3:
                continue
            for en in words:
                counts.setdefault((stem, en), set()).add(str(getattr(chunk, "node_id", "") or ""))
    pairs = [Pair(ru=ru, en=en, weight=len(owners))
             for (ru, en), owners in counts.items()]
    pairs.sort(key=lambda p: (-p.weight, p.ru, p.en))
    return pairs


def expand(pairs: list[Pair], query: str, vocab: set[str] | None = None,
           limit: int = 4, min_weight: int = 2) -> tuple[list[str], list[dict]]:
    """Слова-добавки из выученных пар и сработавшие пары.

    Ограничения — часть точности:
      * `min_weight` — пара должна быть подтверждена хотя бы двумя сущностями;
        одна может быть случайным совпадением слова в описании;
      * `limit` — не больше четырёх слов на запрос: десять терминов размывают
        вопрос, и он перестаёт быть про то, о чём спросили;
      * `vocab` — слово обязано встречаться в идентификаторах этого корпуса.
    """
    stems = {glossary.stem_ru(w) for w in glossary.ru_words(query)}
    if not stems:
        return [], []
    ranked: list[tuple[int, Pair]] = []
    for pair in pairs:
        if pair.ru not in stems or pair.weight < min_weight:
            continue
        if not _meaningful(pair.en):
            continue
        if vocab is not None and pair.en not in vocab:
            continue
        ranked.append((pair.weight, pair))
    ranked.sort(key=lambda item: (-item[0], item[1].en))
    added: list[str] = []
    hits: list[dict] = []
    for weight, pair in ranked:
        if len(added) >= limit:
            break
        if pair.en in added:
            continue
        added.append(pair.en)
        hits.append({"match": [pair.ru], "add": [pair.en],
                     "source": "learned", "weight": weight})
    return added, hits
