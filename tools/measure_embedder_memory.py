#!/usr/bin/env python
"""Замер памяти и простоя локального эмбеддера RAGRAF.

Карточка local-embedder-runtime-memory: RSS до/после загрузки модели, пик при
кодировании, VRAM CUDA (если доступна), холодный и повторный старт в отдельных
процессах, размер партии 8/32/128 (время и память), простой 3 с и проверка
наличия выгрузки модели, детерминизм между партиями. Настройки не меняются.

Запуск:
    python tools/measure_embedder_memory.py -p config/ragraf.yaml \
        --out .work/bench-local-embedder-memory-2026-12-28.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf import embeddermemory as em  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402

TEXTS = [
    "как считается контрольная сумма корпуса",
    "где определена функция stable_id",
    "активная ревизия индекса — последняя завершённая",
    "как выбирается главная копия при схлопывании дублей",
    "поиск по коду и документам одним запросом",
    "настройки вычислителя эмбеддингов",
    "порог доказательства на пассаж",
    "журнал расхождений append-only",
]


def _worker(project: str) -> int:
    from ragraf.embeddings import Embedder

    cfg = load_config(project)
    before = em.rss_mb()
    emb = Embedder(cfg, allow_download=False)
    created = em.rss_mb()
    t0 = time.perf_counter()
    status = emb.status()
    load_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    loaded = em.rss_mb()
    encoded = None
    if status.available:
        t1 = time.perf_counter()
        vectors = emb.embed(TEXTS)
        enc_ms = round((time.perf_counter() - t1) * 1000.0, 1)
        encoded = len(vectors)
    else:
        enc_ms = None
    print(json.dumps({
        "rss_before_mb": before, "rss_created_mb": created,
        "rss_loaded_mb": loaded, "rss_peak_mb": em.peak_rss_mb(),
        "load_ms": load_ms, "encode_ms": enc_ms, "encoded": encoded,
        "available": bool(status.available), "reason": status.reason,
    }, ensure_ascii=False))
    return 0


def _run_worker(project: str) -> dict:
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--worker", "-p", project],
        capture_output=True, text=True, encoding="utf-8", timeout=300)
    lines = [x for x in proc.stdout.splitlines() if x.strip().startswith("{")]
    if not lines:
        return {"available": False, "error": (proc.stderr or proc.stdout)[-300:]}
    try:
        return json.loads(lines[-1])
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {exc}"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--out", default=".work/bench-local-embedder-memory-2026-12-28.json")
    ap.add_argument("--worker", action="store_true")
    ap.add_argument("--idle-sec", type=float, default=3.0)
    ap.add_argument("--batches", default="8,32,128")
    args = ap.parse_args(argv)
    if args.worker:
        return _worker(args.project)

    from ragraf.embeddings import Embedder

    cfg = load_config(args.project)
    batches = [int(x) for x in str(args.batches).split(",") if x.strip()]
    data: dict = {
        "card": "local-embedder-runtime-memory", "date": "2026-12-28",
        "corpus": cfg.project, "model": cfg.embedding.model,
        "dim": int(cfg.embedding.dim),
        "config": {
            "batch_size": int(cfg.embedding.batch_size),
            "use_gpu": bool(getattr(cfg.embedding, "use_gpu", False)),
            "gpu_min_texts": int(getattr(cfg.embedding, "gpu_min_texts", 0)),
        },
        "idle_unload_supported": bool(em.idle_unload_supported()),
    }

    before = em.rss_mb()
    emb = Embedder(cfg, allow_download=False)
    created = em.rss_mb()
    t0 = time.perf_counter()
    status = emb.status()
    load_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    loaded = em.rss_mb()
    data["single_process"] = {
        "rss_before_mb": before, "rss_created_mb": created,
        "rss_loaded_mb": loaded, "rss_after_load_delta_mb": (
            round(loaded - before, 1) if before is not None and loaded is not None else None),
        "load_ms": load_ms, "available": bool(status.available),
        "reason": status.reason,
        "compute_status": emb.compute_status().to_dict(),
    }

    data["starts"] = {"cold": _run_worker(args.project),
                      "repeat": _run_worker(args.project)}

    if status.available:
        batch_blocks: dict[str, dict] = {}
        refs: dict[int, list[list[float]]] = {}
        for size in batches:
            texts = (TEXTS * ((size // len(TEXTS)) + 1))[:size]
            rss0 = em.rss_mb()
            peak0 = em.peak_rss_mb()
            t1 = time.perf_counter()
            vecs = emb.embed(texts)
            ms = (time.perf_counter() - t1) * 1000.0
            rss1 = em.rss_mb()
            refs[size] = vecs
            batch_blocks[str(size)] = {
                "texts": len(texts), "elapsed_ms": round(ms, 1),
                "ms_per_text": round(ms / max(1, len(texts)), 3),
                "rss_before_mb": rss0, "rss_after_mb": rss1,
                "rss_peak_mb": em.peak_rss_mb(),
                "peak_before_mb": peak0,
                "backend": emb.last_backend_fingerprint,
            }
        data["batches"] = batch_blocks
        min_size, max_size = min(batches), max(batches)
        if min_size in refs and max_size in refs:
            data["determinism_min_vs_max_batch"] = em.batch_determinism(
                refs[min_size], refs[max_size])
        idle_before = em.rss_mb()
        time.sleep(max(0.0, float(args.idle_sec)))
        idle_after = em.rss_mb()
        data["idle"] = {
            "seconds": float(args.idle_sec),
            "rss_before_mb": idle_before, "rss_after_mb": idle_after,
            "delta_mb": (round(idle_after - idle_before, 1)
                         if idle_before is not None and idle_after is not None else None),
            "model_still_loaded": emb.shared_with_process(),
            "unload_supported": bool(em.idle_unload_supported()),
        }
        try:
            import torch  # type: ignore

            if torch.cuda.is_available():
                data["vram"] = {
                    "available": True,
                    "allocated_mb": round(torch.cuda.memory_allocated() / 1048576.0, 1),
                    "reserved_mb": round(torch.cuda.memory_reserved() / 1048576.0, 1),
                    "max_allocated_mb": round(torch.cuda.max_memory_allocated() / 1048576.0, 1),
                }
            else:
                data["vram"] = {"available": False, "reason": "torch.cuda.is_available() = False"}
        except Exception as exc:  # noqa: BLE001
            data["vram"] = {"available": False, "reason": f"{type(exc).__name__}: {exc}"[:200]}
    else:
        data["batches"] = {"available": False, "reason": status.reason}

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[embedder-memory] загрузка {load_ms} мс, RSS {before}→{loaded} МБ, "
          f"пик {em.peak_rss_mb()} МБ")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
