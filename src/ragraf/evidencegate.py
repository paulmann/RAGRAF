"""Абляция порога доказательства: чистые помощники (evidence-gate-ablation).

Здесь нет правки настроек по умолчанию: инструмент переопределяет атрибуты
фасада на время замера, а этот модуль считает попадания, отсечения и обходы
(имя символа, термин глоссария) по уже полученной выдаче.
"""

from __future__ import annotations

from . import evidence, sectioneval


def hit_path(hit: dict) -> str:
    return str(hit.get("path") or "")


def hit_text(hit: dict, texts: dict[str, str]) -> str:
    cid = str(hit.get("chunk_id") or "")
    return str(texts.get(cid) or hit.get("text") or hit.get("snippet") or "")


def correct_hit(hit: dict, texts: dict[str, str], expect_paths: list[str],
                expect_evidence: list[str]) -> bool:
    path = hit_path(hit)
    if sectioneval.rank_of([path], expect_paths):
        return True
    if expect_evidence:
        return sectioneval.evidence_found(expect_evidence, [hit_text(hit, texts)])
    return False


def classify(hit: dict, texts: dict[str, str], terms: list[str],
             expect_paths: list[str], expect_evidence: list[str]) -> dict:
    path = hit_path(hit)
    text = hit_text(hit, texts)
    why = str(hit.get("why") or "")
    low = (text + " " + path).lower()
    term_hit = next((t for t in terms if str(t).lower() in low), "")
    return {
        "correct": correct_hit(hit, texts, expect_paths, expect_evidence),
        "by_name": "имя символа" in why,
        "term_hit": term_hit,
    }


def judge_unfiltered(hit: dict, texts: dict[str, str], question: str,
                     share: float, floor: float = 0.0) -> bool:
    """Проверить, выдержал бы хит порог без обходов (для сверки отсечений)."""
    if not share or share <= 0:
        return True
    ok, _ = evidence.judge(
        question, hit_text(hit, texts), hit_path(hit),
        hit.get("cosine"), share=float(share), floor=float(floor or 0.0))
    return ok
