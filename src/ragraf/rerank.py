"""Дешёвый feature-реранкер и метрики глубины (карточка rerank-depth-and-cost).

Без модели: второй проход по тексту и имени кандидата после гибридного RRF.
Признаки объяснимы и считаются по уже полученной выдаче, без переиндексации:
  * попадание слов запроса в имя символа/файла (первая строка чанка и путь);
  * плотность вхождений в текст чанка;
  * близость первого вхождения к началу (позиция).

Модуль не меняет настройки поиска и не подключается к `op_search`: замер
вызывает его явно (настройка по умолчанию ВЫКЛ).
"""

from __future__ import annotations

import re

_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9_]+")
_CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")

#: Служебные слова русского и английского вопроса: без них «где» и «как»
#: попадают в каждый путь и делают признак имени шумом (замер 28.12.2026:
#: без фильтра feature-реранк ухудшил MRR с 0.20 до 0.04).
STOPWORDS = frozenset({
    "где", "как", "что", "для", "при", "или", "это", "его", "она", "они",
    "какой", "какая", "какие", "какое", "чем", "кто", "уже", "без", "под",
    "над", "про", "все", "всё", "есть", "был", "была", "были", "чтобы",
    "если", "когда", "только", "еще", "ещё", "между", "через", "после",
    "перед", "можно", "нужно", "почему", "зачем", "куда", "откуда", "такой",
    "такая", "такие", "этого", "этой", "этом", "тут", "там", "него", "нее",
    "the", "and", "for", "with", "from", "this", "that", "what", "where",
    "when", "how", "which", "into", "are", "was", "were", "but", "not",
    "you", "your", "has", "have", "had", "its", "our", "out", "all",
})


def query_terms(query: str) -> list[str]:
    """Термы запроса: слова и части идентификаторов длиной от 3.

    Идентификатор `corpus_hash` даёт `corpus` и `hash`, `DischargePolicy` —
    `discharge` и `policy`: без разбиения запрос по имени кода не совпадает
    с телом чанка, хотя означает то же самое.
    """
    out: list[str] = []
    for raw in _WORD_RE.findall(str(query or "")):
        parts = [raw]
        if "_" in raw:
            parts.extend(p for p in raw.split("_") if p)
        parts.extend(p for p in _CAMEL_RE.split(raw) if p and p != raw)
        for part in parts:
            low = part.lower()
            if len(low) >= 3 and low not in out and low not in STOPWORDS:
                out.append(low)
    return out


def feature_score(terms: list[str], text: str, path: str = "") -> dict:
    """Оценка кандидата без модели: имя, плотность, позиция.

    Возвращает состав оценки, а не только число: в замере видно, какой признак
    сработал, и можно объяснить, почему дешёвый реранк не помог.
    """
    if not terms:
        return {"score": 0.0, "name_hits": 0.0, "density": 0.0, "proximity": 0.0}
    raw = str(text or "")
    lines = raw.splitlines()
    head = " ".join([str(path or ""), lines[0] if lines else ""]).lower()
    name_hits = sum(1 for term in terms if term in head) / len(terms)
    low = raw.lower()
    words = _WORD_RE.findall(low) or []
    occurrences = sum(low.count(term) for term in terms)
    density = min(1.0, occurrences / max(30, len(words)) * 10.0)
    first = min((low.find(term) for term in terms if low.find(term) >= 0),
                default=-1)
    proximity = 0.0 if first < 0 else 1.0 / (1.0 + (first / max(1, len(low))) * 10.0)
    score = 0.55 * name_hits + 0.30 * density + 0.15 * proximity
    return {"score": round(score, 6), "name_hits": round(name_hits, 4),
            "density": round(density, 4), "proximity": round(proximity, 4)}


def feature_rerank(hits: list[dict], texts: dict[str, str], query: str) -> list[dict]:
    """Переупорядочить кандидатов по признакам; ничья — по исходному рангу.

    `hits` — список словарей выдачи (`chunk_id`, `path`, `score`); порядок
    входа считается рангом RRF. Возвращает новый список копий с полем
    `feature_score`; исходные объекты не меняются.
    """
    terms = query_terms(query)
    ranked: list[tuple[int, dict]] = []
    for index, hit in enumerate(hits or []):
        item = dict(hit)
        chunk_id = str(hit.get("chunk_id") or "")
        text = texts.get(chunk_id, "")
        info = feature_score(terms, text, str(hit.get("path") or ""))
        item["feature_score"] = info["score"]
        item["feature_parts"] = info
        ranked.append((index, item))
    ranked.sort(key=lambda pair: (-float(pair[1].get("feature_score") or 0.0),
                                  pair[0]))
    return [item for _index, item in ranked]


def metrics(ranks: list[int]) -> dict:
    """Метрики ранжирования по списку рангов попадания (0 — промах).

    recall@k — доля вопросов, где эталон в первых k; MRR — среднее 1/ранг по
    всем вопросам (промах даёт 0); top6 — доля попаданий в первые 6 (формат
    ориентира статьи); mean_rank — средний ранг только по найденным.
    """
    ranks = [int(r or 0) for r in (ranks or [])]
    total = len(ranks)
    matched = [r for r in ranks if r > 0]
    return {
        "questions": total,
        "found": len(matched),
        "recall_at": {str(k): (round(sum(1 for r in ranks if 0 < r <= k) / total, 4)
                               if total else 0.0) for k in (1, 3, 5, 10)},
        "mrr": round(sum(1.0 / r for r in matched) / total, 4) if total else 0.0,
        "top6": round(sum(1 for r in ranks if 0 < r <= 6) / total, 4) if total else 0.0,
        "mean_rank": round(sum(matched) / len(matched), 2) if matched else 0.0,
    }


def rank_of_paths(paths: list[str], expect: list[str]) -> int:
    """Ранг первого пути, содержащего любую ожидаемую подстроку (0 — нет)."""
    expected = [str(e).replace("\\", "/") for e in (expect or []) if str(e)]
    for position, path in enumerate(paths or [], start=1):
        norm = str(path or "").replace("\\", "/")
        if any(e in norm for e in expected):
            return position
    return 0
