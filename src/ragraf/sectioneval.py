"""Метрики и варианты абляции поиска по разделам (section-search-ablation).

Здесь только чистые функции над уже полученной выдачей и метаданными
документных чанков: метрики (recall@k, MRR, Evidence@k, доля чужих
документов в top-1) и три дешёвых варианта переупорядочивания/расширения.
Полная пересборка индекса с префиксом заголовков в замере не делается — это
названная граница; префикс моделируется бустом по `heading_chain` из
`structure` чанка.
"""

from __future__ import annotations

import json
import re

_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9_]+")


def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD_RE.findall(str(text or "")) if len(w) >= 3]


def phrase_in_text(phrase: str, text: str, threshold: float = 0.8) -> bool:
    """Фраза считается найденной, если в тексте есть >= threshold её слов.

    Порог 0.8 повторяет судью `bench.judge_passage` (token_recall_normalized):
    дословная фраза может отличаться падежом или переносом строки.
    """
    need = words(phrase)
    if not need:
        return False
    have = set(words(text))
    return sum(1 for w in need if w in have) / len(need) >= float(threshold)


def evidence_found(phrases: list[str], texts: list[str],
                   threshold: float = 0.8) -> bool:
    """Есть ли в текстах хотя бы одна ожидаемая фраза-свидетельство."""
    joined = "\n".join(str(t or "") for t in texts)
    return any(phrase_in_text(p, joined, threshold) for p in (phrases or []))


def rank_of(paths: list[str], expect_paths: list[str]) -> int:
    """Ранг первого пути, содержащего любую ожидаемую подстроку (0 — нет)."""
    expected = [str(e).replace("\\", "/") for e in (expect_paths or []) if str(e)]
    for pos, path in enumerate(paths or [], start=1):
        norm = str(path or "").replace("\\", "/")
        if any(e in norm for e in expected):
            return pos
    return 0


def evaluate(rows: list[dict], expect_paths: list[str],
             expect_evidence: list[str] | None = None, k: int = 5) -> dict:
    """Посчитать метрики одного варианта на одном вопросе.

    `rows` — упорядоченные хиты варианта (`path`, `text`); `expect_paths` —
    подстроки эталонных путей; `expect_evidence` — фразы-свидетельства.
    `foreign_top1` — 1, если top-1 не относится к эталону (чужой документ).
    """
    paths = [str(r.get("path") or "") for r in rows]
    texts = [str(r.get("text") or "") for r in rows[:k]]
    rank = rank_of(paths[: max(k, 10)], expect_paths)
    evidence_k = (evidence_found(expect_evidence, texts)
                  if expect_evidence else None)
    return {
        "rank": rank,
        "recall_at_1": 1 if 0 < rank <= 1 else 0,
        "recall_at_3": 1 if 0 < rank <= 3 else 0,
        "recall_at_5": 1 if 0 < rank <= 5 else 0,
        "mrr": round(1.0 / rank, 4) if rank else 0.0,
        "evidence_at_k": None if evidence_k is None else (1 if evidence_k else 0),
        "foreign_top1": 0 if rank == 1 else 1,
    }


def summarize(rows: list[dict]) -> dict:
    """Средние метрики по списку результатов `evaluate`."""
    total = max(1, len(rows))
    ev = [r["evidence_at_k"] for r in rows if r.get("evidence_at_k") is not None]
    return {
        "questions": len(rows),
        "recall_at_1": round(sum(r["recall_at_1"] for r in rows) / total, 4),
        "recall_at_3": round(sum(r["recall_at_3"] for r in rows) / total, 4),
        "recall_at_5": round(sum(r["recall_at_5"] for r in rows) / total, 4),
        "mrr": round(sum(float(r["mrr"]) for r in rows) / total, 4),
        "evidence_at_k": (round(sum(ev) / len(ev), 4) if ev else None),
        "foreign_top1": round(sum(int(r["foreign_top1"]) for r in rows) / total, 4),
    }


def heading_chain(item: dict) -> list[str]:
    """Цепочка заголовков чанка: из структуры, иначе из строки-заголовка."""
    structure = item.get("structure")
    if isinstance(structure, str):
        try:
            structure = json.loads(structure)
        except Exception:  # noqa: BLE001
            structure = {}
    if isinstance(structure, dict):
        chain = structure.get("heading_chain") or []
        if isinstance(chain, list) and chain:
            return [str(x) for x in chain if str(x).strip()]
    first = str(item.get("text") or "").splitlines()
    if first and first[0].lstrip().startswith("#"):
        return [first[0].lstrip("# ").strip()]
    return []


def heading_boost(rows: list[dict], query: str, weight: float = 0.25) -> list[dict]:
    """Префикс пути заголовков: поднять хиты, чьи заголовки совпали с запросом."""
    terms = words(query)
    if not terms:
        return [dict(r) for r in rows]
    out: list[dict] = []
    for index, row in enumerate(rows):
        item = dict(row)
        heading = " ".join(heading_chain(row)).lower()
        overlap = sum(1 for term in terms if term in heading) / len(terms)
        base = float(row.get("score") or 0.0)
        # score может быть 0 у варианта без числа: тогда опираемся на порядок.
        rank_score = 1.0 / (index + 1)
        item["score"] = base * (1.0 + weight * overlap) if base else rank_score * (1.0 + weight * overlap)
        item["heading_overlap"] = round(overlap, 4)
        out.append(item)
    out.sort(key=lambda r: (-float(r.get("score") or 0.0),
                            str(r.get("path") or "")))
    return out


def section_vote(rows: list[dict]) -> list[dict]:
    """Отдельный section-level голос: хиты одной секции складываются в один голос.

    Секция = путь файла + верхний заголовок `heading_chain` (или путь, если
    заголовка нет). Голос секции — сумма обратных рангов её хитов; затем хиты
    выстраиваются по голосу секции, внутри — по исходному порядку. Такой
    вариант проверяет, не удваивает ли раздел голос модели и не поднимает ли
    чужие документы.
    """
    keys: list[str] = []
    section_score: dict[str, float] = {}
    for index, row in enumerate(rows):
        chain = heading_chain(row)
        top = chain[0] if chain else ""
        key = f"{row.get('path') or ''}||{top}"
        keys.append(key)
        section_score[key] = section_score.get(key, 0.0) + 1.0 / (index + 60.0)
    order = sorted(range(len(rows)),
                   key=lambda i: (-section_score[keys[i]], i))
    return [dict(rows[i], section_key=keys[i]) for i in order]


def neighbor_rows(rows: list[dict], all_rows: list[dict], radius: int = 1) -> list[dict]:
    """Расширить выдачу соседними чанками той же секции/файла по locator.

    `all_rows` — все документные чанки корпуса с полями `path`, `start_line`,
    `text`, `chunk_id`. Сосед — чанк того же файла с ближайшим `start_line`
    выше/ниже в пределах `radius`. Исходный порядок сохраняется; соседи
    вставляются сразу после своего хита с пометкой `neighbor=True`. Здесь
    оценивается только Evidence@k: расширение не переставляет документы.
    """
    by_path: dict[str, list[dict]] = {}
    for row in all_rows or []:
        by_path.setdefault(str(row.get("path") or ""), []).append(row)
    for items in by_path.values():
        items.sort(key=lambda r: int(r.get("start_line") or 0))
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows or []:
        cid = str(row.get("chunk_id") or "")
        key = f"{row.get('path')}|{row.get('start_line')}"
        if key not in seen:
            out.append(dict(row))
            seen.add(key)
        siblings = by_path.get(str(row.get("path") or ""), [])
        start = int(row.get("start_line") or 0)
        idx = next((i for i, item in enumerate(siblings)
                    if int(item.get("start_line") or 0) == start
                    or str(item.get("chunk_id") or "") == cid), None)
        if idx is None:
            continue
        for step in range(1, max(0, int(radius)) + 1):
            for pos in (idx - step, idx + step):
                if 0 <= pos < len(siblings):
                    nb = siblings[pos]
                    nb_key = f"{nb.get('path')}|{nb.get('start_line')}"
                    if nb_key not in seen:
                        copy = dict(nb)
                        copy["neighbor"] = True
                        out.append(copy)
                        seen.add(nb_key)
    return out
