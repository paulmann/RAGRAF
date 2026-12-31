#!/usr/bin/env python
"""Матрица паритета бэкендов эмбеддера (идея embedding-backend-parity).

ЗАЧЕМ. Одна модель и одни тексты на разных вычислителях (ONNX CPU, torch CPU,
CUDA) должны давать практически одинаковые векторы. Заявленная близость
0.999997 — не проверка при старте: если бэкенды разойдутся после смены
сборки, индекс и запросы окажутся в разных геометриях, и поиск тихо
ухудшится. Этот инструмент измеряет паритет фактически: минимальный косинус
по одним текстам, максимальную разницу координат, несовпадения ближайшего
соседа (top-1) и множества top-6, латентность и память; `--record` пишет
пары в таблицу `embedding_parity` control.sqlite — по ней гейт
`compute.parity_allows` разрешает или запрещает смешение бэкендов
индекса и запроса.

ЧТО БЕРЁТСЯ ЗА ТЕКСТЫ. Детерминированно — тексты `vec_embed_text` активной
ревизии корпуса (то, что реально уходило в модель); при отсутствии —
фиксированный набор. Для GGUF/llama.cpp запускается один backend за процесс
(второй `Llama` в том же процессе на Windows роняет native-код): по умолчанию
Vulkan, если сборка поддерживает GPU, иначе CPU; `--gguf-gpu-layers 0` даёт
CPU-замер отдельным запуском.

Запуск:
  python tools/bench_embedding_parity.py -p config/ragraf.yaml --texts 12 \\
      --out .work/bench-embedding-parity.json --record
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ragraf import compute, store  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.embeddings import Embedder  # noqa: E402

FALLBACK_TEXTS = [
    "как считается контрольная сумма корпуса",
    "где определена функция stable_id",
    "активная ревизия индекса — последняя завершённая",
    "как выбирается главная копия при схлопывании дублей",
    "поиск по коду и документам одним запросом",
    "настройки вычислителя эмбеддингов",
]


def rss_mb() -> float | None:
    """Рабочий набор процесса в МБ (Windows GetProcessMemoryInfo; иначе None)."""
    try:
        import ctypes
        from ctypes import wintypes

        class _PMC(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        pmc = _PMC()
        pmc.cb = ctypes.sizeof(pmc)
        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                               wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        handle = kernel32.GetCurrentProcess()
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
            return round(pmc.WorkingSetSize / 1048576.0, 1)
    except Exception:  # noqa: BLE001 — вне Windows/без psapi памяти не назвать
        return None
    return None


def sample_texts(cfg, count: int) -> list[str]:
    """Детерминированная выборка текстов, реально уходивших в модель."""
    try:
        conn = store.connect(cfg.lexvec_db, readonly=True)
        try:
            rows = conn.execute(
                "SELECT t.text FROM vec_embed_text t JOIN vec_meta m"
                " ON m.chunk_id = t.chunk_id WHERE m.rev_id ="
                " (SELECT rev_id FROM vec_meta ORDER BY rev_id DESC LIMIT 1)"
                " ORDER BY t.chunk_id LIMIT ?", (int(count),)).fetchall()
            texts = [str(r[0]) for r in rows if str(r[0] or "").strip()]
        finally:
            conn.close()
        if texts:
            return texts
    except Exception:  # noqa: BLE001 — нет индекса/таблицы: фиксированный набор
        pass
    out: list[str] = []
    while len(out) < max(1, int(count)):
        out.extend(FALLBACK_TEXTS)
    return out[: max(1, int(count))]


def run_backend(name: str, encode, texts: list[str], warm=None) -> dict:
    """Один бэкенд: отпечаток, латентность кодирования, загрузка, память.

    Загрузка модели измеряется отдельно (`load_ms`): у CUDA она занимает
    секунды один раз, и включать её в мс/текст значило бы сравнивать цену
    старта, а не кодирования.
    """
    before = rss_mb()
    load_ms = None
    error = ""
    vectors = None
    if warm is not None:
        started = time.perf_counter()
        try:
            warm()
            load_ms = round((time.perf_counter() - started) * 1000.0, 1)
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"[:300]
    started = time.perf_counter()
    if not error:
        try:
            vectors = encode(texts)
        except Exception as exc:  # noqa: BLE001 — недоступный бэкенд называется причиной
            error = f"{type(exc).__name__}: {exc}"[:300]
    elapsed = time.perf_counter() - started
    after = rss_mb()
    info = {
        "name": name,
        "available": bool(vectors),
        "error": error,
        "load_ms": load_ms,
        "latency_ms_per_text": (round(elapsed / max(1, len(texts)) * 1000.0, 2)
                                if vectors else None),
        "rss_before_mb": before, "rss_after_mb": after,
        "dim": len(vectors[0]) if vectors else None,
    }
    return {"info": info, "vectors": vectors}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-p", "--project", required=True, help="конфиг корпуса")
    parser.add_argument("--texts", type=int, default=12,
                        help="сколько текстов сравнивать (по умолчанию 12)")
    parser.add_argument("--out", default="", help="куда записать JSON")
    parser.add_argument("--record", action="store_true",
                        help="записать пары в embedding_parity control.sqlite")
    parser.add_argument("--gguf-gpu-layers", type=int, default=-1,
                        help="слоёв GGUF на GPU; -1 — авто (99 при GPU-сборке, иначе 0)")
    parser.add_argument("--no-gguf", action="store_true",
                        help="не измерять GGUF/llama.cpp backend")
    args = parser.parse_args(argv)

    cfg = load_config(args.project)
    texts = sample_texts(cfg, args.texts)
    model = cfg.embedding.model
    results: dict[str, dict] = {}

    # ONNX CPU: тот же Embedder, но с выключенной видеокартой — путь onnx-cpu.
    try:
        import copy as _copy

        onnx_cfg = _copy.deepcopy(cfg)
        onnx_cfg.embedding.use_gpu = False
        onnx_embedder = Embedder(onnx_cfg)

        def _onnx_encode(items, _emb=onnx_embedder):
            return _emb.embed(items)

        res = run_backend("onnx-cpu", _onnx_encode, texts,
                          warm=lambda: onnx_embedder.status())
        fp = onnx_embedder.backend_fingerprint()
        res["info"]["fingerprint"] = fp
        results[fp or "onnx-cpu"] = res
    except Exception as exc:  # noqa: BLE001
        results["onnx-cpu"] = {"info": {
            "name": "onnx-cpu", "available": False,
            "error": f"{type(exc).__name__}: {exc}"[:300],
            "fingerprint": compute.backend_fingerprint("onnx", "cpu")}}

    # torch CPU и CUDA: TorchBackend (нужен sentence-transformers).
    from ragraf.compute import GpuUnavailable, TorchBackend

    for device, name in (("cpu", "torch-cpu"), ("cuda:0", "torch-cuda")):
        fp = compute.backend_fingerprint("torch", device=device)
        if device.startswith("cuda"):
            try:
                import torch  # type: ignore

                if not torch.cuda.is_available():
                    results[fp] = {"info": {
                        "name": name, "available": False,
                        "error": "torch.cuda.is_available() = False",
                        "fingerprint": fp}}
                    continue
            except Exception as exc:  # noqa: BLE001
                results[fp] = {"info": {
                    "name": name, "available": False,
                    "error": f"torch недоступен: {type(exc).__name__}",
                    "fingerprint": fp}}
                continue
        try:
            backend = TorchBackend(model_name=model, device=device,
                                   batch_size=max(1, min(8, len(texts))))

            def _torch_encode(items, _b=backend):
                return _b.encode(items)

            def _warm(_b=backend, _t=texts[0]):
                # Загрузка + первый проход: инициализация ядер CUDA (~15 с)
                # платится один раз на процесс и в мс/текст не входит.
                _b.load()
                _b.encode([_t])

            res = run_backend(name, _torch_encode, texts, warm=_warm)
            res["info"]["fingerprint"] = fp
            if device.startswith("cuda"):
                try:
                    import torch  # type: ignore

                    torch.cuda.synchronize()
                    res["info"]["vram_mb"] = round(
                        torch.cuda.max_memory_allocated() / 1048576.0, 1)
                except Exception:  # noqa: BLE001
                    res["info"]["vram_mb"] = None
            results[fp] = res
        except GpuUnavailable as exc:
            results[fp] = {"info": {
                "name": name, "available": False, "error": str(exc)[:300],
                "fingerprint": fp}}
        except Exception as exc:  # noqa: BLE001
            results[fp] = {"info": {
                "name": name, "available": False,
                "error": f"{type(exc).__name__}: {exc}"[:300],
                "fingerprint": fp}}

    # GGUF/llama.cpp: один backend на процесс (CPU или GPU-сборка, например Vulkan).
    if not args.no_gguf:
        try:
            import copy as _copy

            from ragraf import ggufembed

            gguf_cfg = _copy.deepcopy(cfg)
            gguf_cfg.embedding.gguf_enabled = True
            requested = int(args.gguf_gpu_layers)
            if requested < 0:
                requested = 99 if ggufembed.gpu_runtime() != "cpu" else 0
            if requested > 0 and ggufembed.effective_device(requested) == "cpu":
                requested = 0
            gguf_cfg.embedding.gguf_n_gpu_layers = requested
            gguf_embedder = Embedder(gguf_cfg, allow_download=False)
            gguf_name = f"gguf-{ggufembed.effective_device(requested)}"

            def _gguf_encode(items, _e=gguf_embedder):
                return _e.embed(items)

            def _gguf_warm(_e=gguf_embedder, _t=texts[0]):
                _e.embed([_t])

            res = run_backend(gguf_name, _gguf_encode, texts, warm=_gguf_warm)
            fp = gguf_embedder.backend_fingerprint()
            if gguf_embedder.gguf_error:
                res["info"]["available"] = False
                res["info"]["error"] = gguf_embedder.gguf_error[:300]
            res["info"]["fingerprint"] = fp
            results[fp or gguf_name] = res
        except Exception as exc:  # noqa: BLE001 — недоступный GGUF называется причиной
            fp = compute.backend_fingerprint("gguf", "cpu", model=model)
            results[fp] = {"info": {
                "name": "gguf", "available": False,
                "error": f"{type(exc).__name__}: {exc}"[:300],
                "fingerprint": fp}}

    available = {fp: item for fp, item in results.items() if item["info"].get("available")}
    pairs = []
    keys = sorted(available)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            metrics = compute.parity_compare(available[a]["vectors"],
                                             available[b]["vectors"], top_k=6)
            pairs.append({
                "a": available[a]["info"]["fingerprint"],
                "b": available[b]["info"]["fingerprint"],
                **metrics,
                "parity_ok": bool(metrics.get("min_cosine") is not None
                                  and float(metrics["min_cosine"])
                                  >= compute.PARITY_MIN_COSINE),
            })

    payload = {
        "schema": 1,
        "model": model,
        "dim": cfg.embedding.dim,
        "texts": len(texts),
        "threshold_min_cosine": compute.PARITY_MIN_COSINE,
        "backends": {fp: item["info"] for fp, item in results.items()},
        "pairs": pairs,
        "recorded": False,
    }
    if args.record:
        try:
            conn = store.connect(cfg.control_db)
            for pair in pairs:
                compute.parity_record(
                    conn, model=model, a_backend=pair["a"], b_backend=pair["b"],
                    min_cosine=float(pair["min_cosine"]),
                    max_abs_diff=float(pair["max_abs_diff"]),
                    top1_mismatch=int(pair["top1_mismatch"]),
                    top6_mismatch=int(pair["top6_mismatch"]),
                    texts=int(pair["texts"]))
            conn.commit()
            conn.close()
            payload["recorded"] = True
        except Exception as exc:  # noqa: BLE001 — запись не отменяет замер
            payload["record_error"] = f"{type(exc).__name__}: {exc}"[:200]

    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8", newline="\n")
    print(f"[parity] модель {model}, текстов {len(texts)}, "
          f"доступных бэкендов {len(available)}")
    for fp, item in payload["backends"].items():
        state = "ok" if item.get("available") else f"нет ({item.get('error', '')[:60]})"
        print(f"  {item.get('name'):<16} {state:<20} "
              f"{item.get('latency_ms_per_text')} мс/текст  "
              f"RSS {item.get('rss_after_mb')} МБ  {fp[:70]}")
    for pair in pairs:
        print(f"  пара {pair['a'][:28]} ~ {pair['b'][:28]}: "
              f"min_cos={pair['min_cosine']} max_diff={pair['max_abs_diff']} "
              f"top1={pair['top1_mismatch']} top6={pair['top6_mismatch']} "
              f"{'ПАРИТЕТ' if pair['parity_ok'] else 'НИЖЕ ПОРОГА'}")
    return 0 if available else 2


if __name__ == "__main__":
    raise SystemExit(main())
