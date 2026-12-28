"""Дрейф индекса и сборки эмбеддера: проба векторов и паспорт сборки.

Идея `embedding-drift-probe` (важность 9/10, издание enterprise).

Что ловит. Индекс хранит векторы, посчитанные прошлой сборкой модели (другой
ONNX-артефакт, другой pooling, другой backend): размерность та же, поиск
«что-то находит», а ответы тихо хуже. Проба берёт случайные чанки активной
ревизии, пересчитывает их текст текущей моделью и сравнивает косинус с
сохранённым вектором: минимум ниже порога — векторный слой помечен
`degraded`, нужна переиндексация. Порог — данные, а не константа кода:
умолчание названо и его можно переопределить параметром.

Чего НЕ делает: не переиндексирует и не удаляет векторы — только измеряет,
пишет паспорт сборки в `control.sqlite` (`meta`) и вердикт прогона.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path

#: Сколько чанков пробовать по умолчанию и предел выборки.
SAMPLE_DEFAULT = 50
SAMPLE_MAX = 200

#: Порог «вектор тот же». Ориентир статьи: сборка llama.cpp сдвигает косинус
#: до ~0.9993, неверный pooling даёт 0.95-0.99, норма > 0.9998. У ONNX-модели
#: fastembed пересчёт того же текста даёт ~0.999997; порог 0.999 отделяет
#: дрейф сборки от шума float, но не прячет поломку pooling.
DRIFT_THRESHOLD = 0.999

#: Предел входа эмбеддера в символах (`embeddings.truncate_for_embedding`).
WINDOW_CHARS = 4000

#: Как устроен выход модели: fastembed (ONNX SentenceTransformer) сам делает
#: mean pooling по маске внимания и L2-нормировку; роль-меток [Q]/[D] нет.
POOLING = "mean"
NORMALIZED = True
ROLE_PREFIXES = False

#: Ключи control.sqlite.meta.
MANIFEST_KEY = "embedding_manifest"
PROBE_KEY = "embedding_probe"


def cosine(a: list[float] | None, b: list[float] | None) -> float:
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


def _model_root(cache_dir: Path, model_name: str) -> Path | None:
    """Каталог модели в кэше fastembed: то же правило совпадения, что в Embedder.cached."""
    slug = model_name.replace("/", "--")
    needle = slug.split("--")[-1].lower()
    try:
        for entry in sorted(Path(cache_dir).iterdir()):
            if entry.is_dir() and needle[:18] in entry.name.lower():
                return entry
    except OSError:
        return None
    return None


def artifact_sha256(cache_dir: Path | str | None, model_name: str) -> str:
    """SHA-256 артефакта модели: относительные пути и содержимое её файлов.

    Пустая строка — модели в кэше нет (причина, а не «0»): проба называет
    отсутствие артефакта, а не подставляет выдуманный хэш.
    """
    if not cache_dir:
        return ""
    root = _model_root(Path(cache_dir), model_name)
    if root is None:
        return ""
    files: list[Path] = []
    for base in (root / "snapshots", root):
        if base.is_dir():
            files.extend(p for p in base.rglob("*") if p.is_file())
    if not files:
        return ""
    digest = hashlib.sha256()
    for path in sorted(set(files)):
        rel = path.relative_to(root).as_posix()
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        try:
            with path.open("rb") as fh:
                for block in iter(lambda: fh.read(1 << 20), b""):
                    digest.update(block)
        except OSError:
            return ""
    return digest.hexdigest()


_ARTIFACT_CACHE: dict[tuple[str, str], str] = {}


def model_version(cache_dir: Path | str | None, model_name: str) -> str:
    """Короткая версия сборки модели для `vec_meta.model_version` (кэш на процесс)."""
    key = (str(cache_dir or ""), str(model_name or ""))
    if key not in _ARTIFACT_CACHE:
        sha = artifact_sha256(cache_dir, model_name)
        _ARTIFACT_CACHE[key] = sha[:16] if sha else ""
    return _ARTIFACT_CACHE[key]


def fingerprint(cfg, embedder=None) -> dict:
    """Паспорт сборки эмбеддера: модель, версия, SHA-256, pooling, окно, backend."""
    cache = None
    if embedder is not None:
        try:
            cache = embedder.cache_dir
        except Exception:  # noqa: BLE001 — паспорт не должен ронять вызов
            cache = None
    sha = artifact_sha256(cache, cfg.embedding.model) if cache else ""
    backend = ""
    if embedder is not None:
        try:
            backend = str(embedder.compute_status().backend or "")
        except Exception:  # noqa: BLE001
            backend = ""
    return {
        "model": str(cfg.embedding.model),
        "model_version": (sha[:16] if sha else ""),
        "artifact_sha256": sha,
        "artifact_found": bool(sha),
        "dim": int(cfg.embedding.dim),
        "pooling": POOLING,
        "normalized": NORMALIZED,
        "role_prefixes": ROLE_PREFIXES,
        "window_chars": WINDOW_CHARS,
        "backend": backend,
    }


def sample_chunks(conn, rev_id: str, model: str, sample: int, seed: int = 0) -> list[dict]:
    """Детерминированная выборка чанков активной ревизии с сохранённым вектором.

    Порядок задан сортировкой по chunk_id до выбора: тот же (rev, model, sample,
    seed) даёт ту же выборку на том же индексе.
    """
    rows = conn.execute(
        "SELECT vm.chunk_id AS chunk_id, vm.text_hash AS text_hash,"
        " ct.text AS text, ct.path AS path,"
        " COALESCE(cm.source_kind, '') AS source_kind,"
        " COALESCE(vm.model_version, '') AS model_version"
        " FROM vec_meta vm"
        " JOIN chunk_text ct ON ct.rev_id = vm.rev_id AND ct.chunk_id = vm.chunk_id"
        " LEFT JOIN chunk_map cm ON cm.rev_id = vm.rev_id AND cm.chunk_id = vm.chunk_id"
        " WHERE vm.rev_id = ? AND vm.model = ?"
        " ORDER BY vm.chunk_id",
        (rev_id, model),
    ).fetchall()
    candidates = [dict(r) for r in rows]
    if not candidates:
        return []
    count = max(1, min(int(sample or SAMPLE_DEFAULT), SAMPLE_MAX, len(candidates)))
    rng = random.Random(int(seed or 0))
    picked = rng.sample(candidates, count)
    picked.sort(key=lambda item: item["chunk_id"])
    return picked


def embedded_text(conn, chunk_id: str, fallback_text: str) -> tuple[str, str]:
    """Текст, который кодировался: из `vec_embed_text`, иначе текст чанка.

    В `vec_embed_text` лежит ровно `semkey.embedding_key(chunk)` — то, что
    уходило в модель (у символа это ключ, а не тело). У прежних индексов
    таблицы нет: тогда берётся текст чанка и это видно в `key_source`.
    """
    try:
        row = conn.execute(
            "SELECT text FROM vec_embed_text WHERE chunk_id = ?", (chunk_id,)
        ).fetchone()
    except Exception:  # noqa: BLE001 — прежний индекс без таблицы
        row = None
    if row is not None and row[0]:
        return str(row[0]), "vec_embed_text"
    return str(fallback_text or ""), "chunk_text"


def probe(
    conn,
    embedder,
    rev_id: str,
    model: str,
    sample: int = SAMPLE_DEFAULT,
    seed: int = 0,
    threshold: float | None = None,
) -> dict:
    """Проба дрейфа: пересчитать выборку и сравнить с сохранёнными векторами.

    Возвращает словарь-вердикт: `verdict` (`ok` | `drift` | `empty` |
    `unavailable`), `min_cosine`, `mean_cosine`, `sampled`, `threshold`,
    `items` (по одной строке на чанк) и причину, если проба не состоялась.
    """
    thr = float(DRIFT_THRESHOLD if threshold is None else threshold)
    picked = sample_chunks(conn, rev_id, model, sample, seed)
    base: dict = {
        "rev": rev_id,
        "model": model,
        "sample": int(sample),
        "seed": int(seed),
        "threshold": thr,
        "sampled": len(picked),
        "items": [],
        "min_cosine": None,
        "mean_cosine": None,
        "key_sources": {"vec_embed_text": 0, "chunk_text": 0},
    }
    if not picked:
        base.update(
            {"verdict": "empty", "reason": "в активной ревизии нет чанков с вектором этой модели"}
        )
        return base
    if embedder is None:
        base.update({"verdict": "unavailable", "reason": "эмбеддер недоступен"})
        return base
    texts: list[str] = []
    probed_items: list[dict] = []
    skipped_no_key = 0
    for item in picked:
        text, source = embedded_text(conn, item["chunk_id"], item.get("text") or "")
        # Приманка старого индекса: у чанка-символа в `chunk_text` лежит тело,
        # а кодировался смысловой ключ. Без `vec_embed_text` пересчитать символ
        # нечем — пропускаем, а не объявляем ложный дрейф.
        if source == "chunk_text" and str(item.get("source_kind") or "") == "symbol":
            skipped_no_key += 1
            continue
        base["key_sources"][source] = base["key_sources"].get(source, 0) + 1
        texts.append(text[:WINDOW_CHARS])
        probed_items.append(item)
    base["skipped_no_key"] = skipped_no_key
    base["probed"] = len(texts)
    if not texts:
        base.update(
            {
                "verdict": "empty",
                "reason": (
                    "у выборки нет сохранённого текста эмбеддинга "
                    "(vec_embed_text): индекс построен прежней сборкой — "
                    "нужна переиндексация, чтобы проба считала символы"
                ),
            }
        )
        return base
    try:
        vectors = embedder.embed(texts)
    except Exception as exc:  # noqa: BLE001 — недоступность модели это вердикт
        base.update(
            {
                "verdict": "unavailable",
                "reason": f"модель не отдала векторы: {type(exc).__name__}: {exc}",
            }
        )
        return base
    if len(vectors) != len(probed_items):
        base.update(
            {
                "verdict": "unavailable",
                "reason": f"модель вернула {len(vectors)} векторов на {len(probed_items)} текстов",
            }
        )
        return base
    cosines: list[float] = []
    for item, fresh in zip(probed_items, vectors, strict=False):
        row = conn.execute(
            "SELECT chunk_id, embedding FROM vec_chunk WHERE chunk_id = ?",
            (item["chunk_id"],),
        ).fetchone()
        if row is None:
            continue
        stored = _blob_to_vector(bytes(row[1]))
        cos = cosine(stored, list(fresh))
        cosines.append(cos)
        base["items"].append(
            {
                "chunk_id": item["chunk_id"],
                "path": item.get("path") or "",
                "cosine": round(cos, 6),
                "dim_stored": len(stored),
                "dim_fresh": len(fresh),
            }
        )
    if not cosines:
        base.update({"verdict": "empty", "reason": "сохранённых векторов для выборки не найдено"})
        return base
    base["min_cosine"] = round(min(cosines), 6)
    base["mean_cosine"] = round(sum(cosines) / len(cosines), 6)
    base["verdict"] = "ok" if min(cosines) >= thr else "drift"
    if base["verdict"] == "drift":
        base["reason"] = (
            f"минимальный косинус {base['min_cosine']:.6f} ниже порога {thr}: "
            "индекс и текущая сборка эмбеддера разошлись, нужна переиндексация"
        )
    return base


def _blob_to_vector(blob: bytes) -> list[float]:
    """Разобрать вектор из vec0: float32 little-endian; чужой размер — пусто."""
    import struct

    if not blob or len(blob) % 4 != 0:
        return []
    count = len(blob) // 4
    return list(struct.unpack(f"<{count}f", blob))


def save_manifest(conn, manifest: dict) -> None:
    """Записать паспорт сборки в control.sqlite.meta (JSON)."""
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)",
        (MANIFEST_KEY, json.dumps(manifest, ensure_ascii=False, sort_keys=True)),
    )
    conn.commit()


def save_probe(conn, result: dict, embedder=None) -> None:
    """Записать вердикт пробы в control.sqlite.meta (JSON)."""
    record = dict(result)
    if embedder is not None:
        try:
            record["backend"] = str(embedder.compute_status().backend or "")
        except Exception:  # noqa: BLE001 — паспорт важнее вычислителя
            record["backend"] = ""
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)",
        (PROBE_KEY, json.dumps(record, ensure_ascii=False, sort_keys=True)),
    )
    conn.commit()


def read_meta(conn, key: str) -> dict:
    """Прочитать JSON-запись meta; битая запись — пустой словарь, а не исключение."""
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
