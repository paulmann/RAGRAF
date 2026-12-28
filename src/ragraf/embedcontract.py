"""Контракт вывода эмбеддера: pooling, роль-метки, окно, нормализация, эталон.

Идея `embedding-pooling-contract` (важность 8/10, издание enterprise,
возможность `embedding-contract`).

Что проверяет. Документный слой и поиск кодируют текст одной моделью. Если
контракт вывода нарушен (другой pooling, `[Q]`/`[D]` как обычный текст,
обрезанное окно, потерянная нормализация), метрики поиска почти не меняются
(ориентир из статьи: ошибка pooling с `[D]` даёт cos 0.95 при Recall@10 0.26
против 0.255), а векторы уже чужие. Модуль на контрольном наборе снимает:

  * размерность (`dimension`);
  * норму (`normalization`: L2-норма в 0.99..1.01);
  * детерминизм (`determinism`: два вызова — cos >= 0.999999);
  * роль-метки (`role_labels`: `[Q]`/`[D]` как текст — косинус с исходным
    вектором ниже 1, значит модель их не игнорирует; контракт требует НЕ
    добавлять метки);
  * окно (`window`: длинный текст и он же, обрезанный до 4000 символов, дают
    один вектор).

Эталон (контракт, округлённые векторы контрольного набора, sha256) хранится в
`control.sqlite.meta` (`embedding_contract`); `compare()` сверяет текущие
векторы с эталоном косинусом: минимум ниже порога — `changed`, иначе `ok`.

Границы: альтернативные pooling (mean/none/CLS/landmark) требуют доступа к
скрытым состояниям токенов, которых fastembed не отдаёт; top-1/top-6 flips
меряются поисковым прогоном (bench), а не этим модулем.
"""

from __future__ import annotations

import hashlib
import json
import math

#: Контрольный набор: русская фраза с термином, английский запрос, код.
PROBES = (
    "проверка контракта эмбеддера: политика разряда",
    "retrieval contract check for pooling and prefixes",
    "DischargePolicy check_license() validates the warranty",
)

#: Окно входа эмбеддера в символах (`embeddings.truncate_for_embedding`).
WINDOW_CHARS = 4000

#: Норма векторов: fastembed нормирует выход; вне диапазона — нарушение.
NORM_MIN = 0.99
NORM_MAX = 1.01

#: Пороги проверок.
DETERMINISM_COS = 0.999999
PREFIX_COS = 0.9999
THRESHOLD = 0.999

#: Ключ control.sqlite.meta.
META_KEY = "embedding_contract"


def cosine(a, b) -> float:
    """Косинус двух векторов; разная длина и нули — 0.0, а не исключение."""
    if not a or not b or len(a) != len(b):
        return 0.0
    try:
        dot = sum(float(x) * float(y) for x, y in zip(a, b, strict=False))
        na = math.sqrt(sum(float(x) * float(x) for x in a))
        nb = math.sqrt(sum(float(y) * float(y) for y in b))
    except (TypeError, ValueError):
        return 0.0
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _norm(vec) -> float:
    try:
        return math.sqrt(sum(float(x) * float(x) for x in vec))
    except (TypeError, ValueError):
        return 0.0


def _round(vec) -> list[float]:
    return [round(float(x), 6) for x in vec]


def probe_hash(vectors) -> str:
    """sha256 канонической округлённой записи векторов контрольного набора."""
    payload = json.dumps([_round(v) for v in vectors], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_report(embedder, dim: int, model: str = "") -> dict:
    """Снять контракт вывода на контрольном наборе.

    Возвращает `contract` (объявленные свойства), `checks` (измеренные),
    `vectors` (эталонные векторы) и `probe_hash`.
    """
    first = embedder.embed(list(PROBES))
    second = embedder.embed(list(PROBES))
    if len(first) != len(PROBES) or len(second) != len(PROBES):
        raise ValueError("модель вернула не все векторы контрольного набора")
    dims = sorted({len(v) for v in first})
    norms = [_norm(v) for v in first]
    norm_ok = all(NORM_MIN <= n <= NORM_MAX for n in norms)
    det = min((cosine(a, b) for a, b in zip(first, second, strict=False)), default=0.0)
    pref = embedder.embed(["[Q] " + PROBES[0], "[D] " + PROBES[0]])
    cos_q = cosine(first[0], pref[0]) if len(pref) == 2 else 0.0
    cos_d = cosine(first[0], pref[1]) if len(pref) == 2 else 0.0
    long_text = " ".join(PROBES) * 40
    pairs = embedder.embed([long_text[:WINDOW_CHARS], long_text])
    window_cos = cosine(pairs[0], pairs[1]) if len(pairs) == 2 else 0.0
    checks = {
        "dimension": {"ok": dims == [int(dim)], "expected": int(dim), "got": dims},
        "normalization": {
            "ok": norm_ok,
            "min_norm": round(min(norms), 6),
            "max_norm": round(max(norms), 6),
        },
        "determinism": {"ok": det >= DETERMINISM_COS, "min_cos": round(det, 6)},
        "role_labels": {
            "prefixes_used": bool(cos_q >= PREFIX_COS and cos_d >= PREFIX_COS),
            "cos_query_prefix": round(cos_q, 6),
            "cos_doc_prefix": round(cos_d, 6),
        },
        "window": {
            "chars": WINDOW_CHARS,
            "long_chars": len(long_text),
            "cos_truncated_vs_full": round(window_cos, 6),
            "ok": window_cos >= 0.999999,
        },
    }
    contract = {
        "model": str(model or ""),
        "dim": int(dim),
        "pooling": "mean",
        "role_prefixes": False,
        "window_chars": WINDOW_CHARS,
        "normalized": bool(norm_ok),
    }
    return {
        "contract": contract,
        "checks": checks,
        "vectors": [_round(v) for v in first],
        "probe_hash": probe_hash(first),
    }


def baseline_record(report: dict) -> dict:
    """Что кладётся в эталон: контракт, векторы, отпечаток."""
    return {
        "contract": report.get("contract") or {},
        "vectors": report.get("vectors") or [],
        "probe_hash": report.get("probe_hash") or "",
    }


def compare(report: dict, baseline: dict, threshold: float | None = None) -> dict:
    """Сверить текущие векторы контрольного набора с сохранённым эталоном."""
    thr = float(THRESHOLD if threshold is None else threshold)
    if not baseline or not baseline.get("vectors"):
        return {"present": False, "verdict": "no_baseline", "threshold": thr}
    stored = baseline.get("vectors") or []
    current = report.get("vectors") or []
    if len(current) != len(stored) or not current:
        return {
            "present": True,
            "verdict": "changed",
            "threshold": thr,
            "min_cosine": None,
            "reason": "эталон другой длины — перезапишите эталон (action=record)",
            "items": [],
        }
    cosines = [round(cosine(a, b), 6) for a, b in zip(current, stored, strict=False)]
    min_cos = min(cosines)
    verdict = "ok" if min_cos >= thr else "changed"
    base_contract = baseline.get("contract") or {}
    return {
        "present": True,
        "verdict": verdict,
        "threshold": thr,
        "min_cosine": round(min_cos, 6),
        "mean_cosine": round(sum(cosines) / len(cosines), 6),
        "same_hash": str(report.get("probe_hash") or "") == str(baseline.get("probe_hash") or ""),
        "model_same": (
            str((report.get("contract") or {}).get("model") or "")
            == str(base_contract.get("model") or "")
        ),
        "items": cosines,
    }


def read_meta(conn, key: str = META_KEY) -> dict:
    """Сохранённый эталон из control.sqlite.meta; битая запись — {}."""
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    except Exception:  # noqa: BLE001
        return {}
    if row is None:
        return {}
    try:
        data = json.loads(row[0])
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_meta(conn, record: dict, key: str = META_KEY) -> None:
    """Записать эталон в control.sqlite.meta (JSON)."""
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)",
        (key, json.dumps(record, ensure_ascii=False, sort_keys=True)),
    )
    conn.commit()
