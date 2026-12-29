"""Память и время локального эмбеддера: чистые помощники.

Замер (local-embedder-runtime-memory) не меняет настройки: здесь только
измерение RSS/пика, косинус между партиями и признак выгрузки по простою.
"""

from __future__ import annotations

import math


def rss_mb() -> float | None:
    try:
        import psutil

        return round(psutil.Process().memory_info().rss / 1048576.0, 1)
    except Exception:  # noqa: BLE001
        return None


def peak_rss_mb() -> float | None:
    """Пиковый рабочий набор процесса (Windows: peak_wset; иначе rss)."""
    try:
        import psutil

        info = psutil.Process().memory_info()
        value = getattr(info, "peak_wset", None)
        if value is None:
            value = info.rss
        return round(float(value) / 1048576.0, 1)
    except Exception:  # noqa: BLE001
        return None


def cosine(a, b) -> float:
    va = [float(x) for x in a]
    vb = [float(x) for x in b]
    num = sum(x * y for x, y in zip(va, vb, strict=False))
    da = math.sqrt(sum(x * x for x in va))
    db = math.sqrt(sum(y * y for y in vb))
    return num / (da * db) if da and db else 0.0


def batch_determinism(reference: list[list[float]],
                      candidate: list[list[float]]) -> dict:
    """Минимальный косинус и максимальное расхождение координат между партиями."""
    if not reference or not candidate:
        return {"pairs": 0, "min_cosine": None, "max_abs_diff": None}
    n = min(len(reference), len(candidate))
    coss = [cosine(reference[i], candidate[i]) for i in range(n)]
    diffs = []
    for i in range(n):
        a = [float(x) for x in reference[i]]
        b = [float(x) for x in candidate[i]]
        diffs.append(max((abs(x - y) for x, y in zip(a, b, strict=False)), default=0.0))
    return {
        "pairs": n,
        "min_cosine": round(min(coss), 6),
        "max_abs_diff": round(max(diffs), 6),
    }


def idle_unload_supported() -> bool:
    """Есть ли в текущем эмбеддере выгрузка модели по простою.

    Модель живёт в модульном словаре `_MODELS` до конца процесса; метода
    выгрузки/таймера простоя в `ragraf.embeddings` нет. Это проверяемое
    свойство источника, а не предположение о поведении библиотеки.
    """
    from . import embeddings

    return any(name in ("unload", "release_idle") for name in dir(embeddings.Embedder)) or hasattr(
        embeddings, "unload_idle")
