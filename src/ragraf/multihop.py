"""Вопрос на два источника: sourceRecall и второй поиск по мосту.

Идея `multi-hop-bridge-second-pass` (Habr 1127324, arXiv:2612.06892
Grounded-Bridge, arXiv:2502.12442 HopRAG, arXiv:2601.04531 Self-MedRAG).
Обычный hit@k засчитывает вопрос, если нашёлся хотя бы один источник; здесь
`source_recall` требует ВСЕ обязательные источники, а при неполном покрытии
второй проход ищет по сущности-мосту из первого пассажа и сохраняет мостовой
пассаж (его нельзя терять реранжированием).
"""
from __future__ import annotations

import re
from typing import Any

_CAP_RE = re.compile(r"\b[А-ЯЁA-Z][\w-]{2,}\b")
_PARTNER_RE = re.compile(r"\b[\w-]*партн[её]р\w*\b", re.IGNORECASE)
_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
_STOP = frozenset({
    "какой", "какая", "какое", "какие", "какого", "каком", "как", "где", "что",
    "для", "при", "или", "если", "это", "этот", "эта", "в", "во", "на", "по",
    "с", "со", "из", "и", "а", "но", "о", "об", "от", "до", "за", "у", "к",
})


def _path_of(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get("path") or item.get("source") or "").replace("\\", "/")
    return str(getattr(item, "path", item) or "").replace("\\", "/")


def _norm_source(source: str) -> str:
    return str(source or "").replace("\\", "/").strip().rstrip("/")


def source_recall(required_sources: list[str], delivered: list[Any] | dict) -> dict:
    """Доля обязательных источников, попавших в выданный контекст.

    Источник считается найденным, если он совпал с путём выданного элемента
    (или входит в путь / текст пассажа). `all=True` — только когда найдены
    ВСЕ обязательные источники, а не хотя бы один.
    """
    required = [_norm_source(s) for s in (required_sources or []) if str(s or "").strip()]
    items = list(delivered or []) if not isinstance(delivered, dict) else list(
        delivered.get("hits") or delivered.get("passages") or [])
    hay_paths: list[str] = []
    hay_texts: list[str] = []
    for item in items:
        hay_paths.append(_path_of(item))
        if isinstance(item, dict):
            hay_texts.append(str(item.get("snippet") or item.get("text") or ""))
    matched: list[str] = []
    missing: list[str] = []
    for source in required:
        found = any(source == path or source in path for path in hay_paths)
        if not found:
            found = any(source in text for text in hay_texts)
        (matched if found else missing).append(source)
    recall = round(len(matched) / len(required), 4) if required else 1.0
    return {"n": len(required), "matched": matched, "missing": missing,
            "recall": recall, "all": not missing}


def _content_words(text: str) -> list[str]:
    out: list[str] = []
    for token in _WORD_RE.findall(str(text or "").lower()):
        if len(token) < 3 or token in _STOP or token.isdigit() or token in out:
            continue
        out.append(token)
    return out


def bridge_queries(question: str, hits: list[Any], *, max_queries: int = 2) -> list[str]:
    """Запросы по мосту: сущность + отношение из первого пассажа + цель вопроса.

    Пример: вопрос «какой тариф снятия в банкомате Технобанка?», первый пассаж
    «Технобанк — банк-партнёр» → мост «Технобанк банк-партнёр тариф снятия
    банкомат». Сущности — имена с заглавной буквы; отношения — слова про
    партнёрство; цель — остальные значимые слова вопроса.
    """
    snippets = "\n".join(
        str(item.get("snippet") or item.get("text") or "")
        if isinstance(item, dict) else str(getattr(item, "snippet", "") or "")
        for item in (hits or []))
    full_text = snippets + "\n" + str(question or "")
    entities: list[str] = []
    for match in _CAP_RE.findall(full_text):
        word = match.strip("-")
        if len(word) < 3 or word.lower() in _STOP or word in entities:
            continue
        # Сущность вопроса полезна, только если она подтверждена первым пассажем.
        if word.lower() in snippets.lower() or word.lower().rstrip("аяоеыиу") in snippets.lower():
            entities.append(word)
    relations = sorted({m.lower() for m in _PARTNER_RE.findall(snippets)})
    if not relations and re.search(r"партн[её]р", snippets, re.IGNORECASE):
        relations = ["партнёр"]
    targets = [w for w in _content_words(question)
               if not any(w in e.lower() or e.lower() in w for e in entities)]
    if not relations:
        return []
    queries: list[str] = []
    for entity in entities[:max_queries or 1]:
        parts = [entity, *relations, *targets[:5]]
        query = " ".join(dict.fromkeys(parts)).strip()
        if query and query not in queries:
            queries.append(query)
    return queries[:max(1, int(max_queries or 1))]


def _result_hits(raw: Any) -> list[Any]:
    if isinstance(raw, list):
        return [h for h in raw if isinstance(h, (dict, object))]
    if isinstance(raw, dict):
        if isinstance(raw.get("hits"), list):
            return [h for h in raw["hits"] if isinstance(h, dict)]
        if isinstance(raw.get("result"), list):
            return [h for h in raw["result"] if isinstance(h, dict)]
        if isinstance(raw.get("result"), dict) and isinstance(raw["result"].get("hits"), list):
            return [h for h in raw["result"]["hits"] if isinstance(h, dict)]
    return []


def _key(hit: Any) -> str:
    if isinstance(hit, dict):
        if hit.get("chunk_id"):
            return "c:" + str(hit["chunk_id"])
        return f"p:{hit.get('path')}:{hit.get('start_line')}:{hit.get('locator')}"
    return str(getattr(hit, "chunk_id", None) or getattr(hit, "path", ""))


def second_pass_search(question: str, first_hits: list[Any], search_fn: Any, *,
                       required_sources: list[str] | None = None,
                       k: int = 3, max_bridges: int = 2) -> dict:
    """Второй поиск по мосту при неполном покрытии; мост не теряется.

    При заданных `required_sources` проход запускается только если покрыты не
    все источники; без них — только если в первом пассаже найден мост
    (сущность/отношение). Обычный одно-страничный вопрос без моста проход не
    запускает. Первые хиты сохраняются первыми (мостовой пассаж не теряется),
    новые добавляются в конец с дедупликацией.
    """
    first = list(first_hits or [])
    required = list(required_sources or [])
    cov_before = source_recall(required, first) if required else {
        "n": 0, "matched": [], "missing": [], "recall": 1.0, "all": bool(first)}
    queries = bridge_queries(question, first, max_queries=max_bridges)
    if required:
        should = not cov_before["all"]
    else:
        should = bool(queries)
    if not should or not queries:
        return {"triggered": False, "queries": [], "new_hits": [], "hits": first,
                "source_recall_before": cov_before,
                "source_recall_after": cov_before,
                "sufficient": bool(cov_before.get("all")),
                "bridge_preserved": True, "reason": "покрытие полное или моста нет"}
    seen = {_key(hit) for hit in first}
    added: list[Any] = []
    for query in queries:
        try:
            raw = search_fn(query, limit=int(k))
        except TypeError:
            raw = search_fn(query)
        except Exception:  # noqa: BLE001 — второй проход не роняет поиск
            continue
        for hit in _result_hits(raw):
            key = _key(hit)
            if key in seen:
                continue
            seen.add(key)
            added.append(hit)
            if isinstance(hit, dict):
                hit.setdefault("bridge_query", query)
                hit["from_second_pass"] = True
    merged = first + added
    cov_after = source_recall(required, merged) if required else {
        "n": 0, "matched": [], "missing": [], "recall": 1.0, "all": bool(merged)}
    sufficient = bool(cov_after.get("all")) if required else bool(merged)
    return {
        "triggered": True, "queries": queries, "new_hits": added, "hits": merged,
        "source_recall_before": cov_before, "source_recall_after": cov_after,
        "sufficient": sufficient, "bridge_preserved": bool(first),
        "reason": "второй поиск по мосту выполнен",
    }


def evaluate_source_recall(questions: list[dict], delivered: dict[str, list[Any]]) -> dict:
    """Метрика по набору: доля вопросов со ВСЕМИ источниками и средний recall."""
    rows: list[dict] = []
    for item in questions or []:
        qid = str(item.get("id") or "")
        required = list(item.get("required_sources") or item.get("sources") or [])
        cov = source_recall(required, delivered.get(qid) or [])
        rows.append({"id": qid, "required": required, **cov})
    n = len(rows)
    return {
        "n": n,
        "all_sources_questions": sum(1 for r in rows if r["all"]),
        "all_sources_share": round(sum(1 for r in rows if r["all"]) / n, 4) if n else None,
        "mean_recall": round(sum(float(r["recall"]) for r in rows) / n, 4) if n else None,
        "rows": rows,
    }
