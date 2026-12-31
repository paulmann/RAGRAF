#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Квантование эмбеддера: граница GGUF и замер int8 (quantized-embedder-repair).

Карточка 14j (arXiv:2612.39298): кванты GGUF-эмбеддеров/реранкеров ниже 16 бит
(Q8_0…Q3_K_M); imatrix снимает часть потерь; overlap top-10 предсказывает провал.

Граница: GGUF-рантайма (`llama_cpp`, `gguf`) и GGUF-модели в RAGRAF нет —
числа Q8_0/Q4_K_M не выдумываются, поле `gguf` отчёта называет причину.
Доступное: локальный эмбеддер `sentence-transformers/paraphrase-multilingual-
MiniLM-L12-v2` (sentence-transformers 6.3.0, torch) — динамическое
int8-квантование линейных слоёв (`torch.ao.quantization.quantize_dynamic`)
против f32: min/средний косинус, flips top-1/top-6 на вопросах, размер весов,
скорость.

Запуск:
    python tools/measure_quantized_embedder.py -p config/ragraf.yaml \\
        --out .work/bench-quantized-embedder-2026-12-29.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

CROSS_GGUF = ("llama_cpp", "gguf")


def gguf_model_paths(cfg=None, extra: list[str] | None = None) -> list[Path]:
    """Найти GGUF-модели: настройка/окружение, кэш RAGRAF, cwd и явные пути."""
    found: list[Path] = []
    seen: set[str] = set()

    def add(raw) -> None:
        if not raw:
            return
        path = Path(str(raw)).expanduser()
        if not path.is_file() or path.suffix.lower() != ".gguf":
            return
        key = str(path.resolve())
        if key not in seen:
            seen.add(key)
            found.append(path)

    for raw in (extra or []):
        add(raw)
    if cfg is not None:
        try:
            from ragraf import ggufembed

            add(ggufembed.resolve_model_path(cfg))
        except Exception:  # noqa: BLE001 — путь из настроек не обязателен
            pass
    add(os.environ.get("RAGRAF_GGUF_MODEL", ""))
    cache_roots = []
    override = os.environ.get("RAGRAF_MODEL_CACHE", "").strip()
    if override:
        cache_roots.append(Path(override) / "gguf")
    cache_roots.append(Path.home() / ".ragraf" / "models" / "gguf")
    for folder in cache_roots:
        if folder.is_dir():
            for path in sorted(folder.glob("*.gguf")):
                add(path)
    for path in sorted(Path.cwd().glob("*.gguf")):
        add(path)
    return found


def gguf_boundary(cfg=None, extra: list[str] | None = None) -> dict:
    """Есть ли GGUF-рантайм/модель: без них числа Q8_0/Q4_K_M не выдумываются."""
    missing: list[str] = []
    for name in CROSS_GGUF:
        try:
            __import__(name)
        except Exception:  # noqa: BLE001 — отсутствие названо
            missing.append(name)
    models = gguf_model_paths(cfg, extra)
    if missing or not models:
        return {"available": False,
                "reason": ("нет GGUF-рантайма: " + ", ".join(missing)) if missing
                else "нет GGUF-модели в кэше RAGRAF и рабочем каталоге",
                "missing_modules": missing, "gguf_models": [str(m) for m in models]}
    return {"available": True, "missing_modules": [],
            "gguf_models": [str(m) for m in models],
            "model_path": str(models[0])}


def _unit(values) -> list[list[float]]:
    out = []
    for row in values:
        vec = [float(x) for x in row]
        norm = math.sqrt(sum(x * x for x in vec))
        out.append([x / norm for x in vec] if norm > 0 else vec)
    return out


def _gguf_model_quant(path: Path) -> str:
    try:
        from ragraf import ggufmanifest as gm

        info = gm.read_gguf_info(path)
        return str(info.get("quant") or "")
    except Exception:  # noqa: BLE001 — имя файла остаётся запасным источником
        return ""


def measure_gguf_models(model_paths: list, texts: list[str], questions: list[str],
                        f32_texts: list[list[float]], f32_q: list[list[float]]) -> list[dict]:
    """Замерить GGUF-кванты через llama.cpp: косинус к f32, flips, размер, скорость."""
    from llama_cpp import Llama  # type: ignore

    def _scores(qv, docs):
        return [[sum(a * b for a, b in zip(q, d, strict=False)) for d in docs] for q in qv]

    f32_scores = _scores(f32_q, f32_texts)
    out: list[dict] = []
    for raw in model_paths:
        path = Path(raw)
        label = _gguf_model_quant(path) or path.stem
        try:
            t0 = time.perf_counter()
            llm = Llama(model_path=str(path), embedding=True, n_ctx=512,
                        n_threads=4, pooling_type=1, verbose=False)
            load_ms = (time.perf_counter() - t0) * 1000.0
            t0 = time.perf_counter()
            g_raw = llm.embed(texts)
            ms_texts = (time.perf_counter() - t0) * 1000.0
            t0 = time.perf_counter()
            gq_raw = llm.embed(questions)
            ms_questions = (time.perf_counter() - t0) * 1000.0
            g_texts = _unit(g_raw)
            g_q = _unit(gq_raw)
            cos = [cosine(a, b) for a, b in zip(f32_texts, g_texts, strict=False)]
            flips = topk_flips(f32_scores, _scores(g_q, g_texts), k=6)
            out.append({
                "available": True,
                "model": str(path),
                "quant": label,
                "texts": len(texts), "questions": len(questions),
                "min_cosine": min(cos) if cos else None,
                "mean_cosine": round(sum(cos) / len(cos), 6) if cos else None,
                "flips": flips,
                "size_bytes": {"gguf": int(path.stat().st_size)},
                "speed_ms": {"load": round(load_ms, 1),
                             "texts": round(ms_texts, 1),
                             "questions": round(ms_questions, 1)},
                "method": "llama-cpp-python (GGUF), pooling_type=1 (mean), L2-нормировка перед сравнением",
            })
        except Exception as exc:  # noqa: BLE001 — сбой кванта назван, не скрыт
            out.append({"available": False, "model": str(path), "quant": label,
                        "reason": f"{type(exc).__name__}: {exc}"[:300]})
    return out


def cosine(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return round(num / (na * nb), 6) if na and nb else 0.0


def quantize_int8(vec: list[float]) -> tuple[list[int], float]:
    """Симметричное int8-квантование одного вектора (по максимуму |v|)."""
    peak = max((abs(x) for x in vec), default=0.0)
    scale = peak / 127.0 if peak else 0.0
    if scale == 0.0:
        return [0] * len(vec), 0.0
    return [int(round(x / scale)) for x in vec], scale


def dequantize_int8(q: list[int], scale: float) -> list[float]:
    return [x * scale for x in q]


def topk_flips(a_scores: list[list[float]], b_scores: list[list[float]],
               k: int = 6) -> dict:
    """Сравнить ранжирования: сколько top-1 изменилось и overlap top-k."""
    flips_top1 = 0
    overlaps: list[float] = []
    for a, b in zip(a_scores, b_scores, strict=False):
        oa = sorted(range(len(a)), key=lambda i: -a[i])[:k]
        ob = sorted(range(len(b)), key=lambda i: -b[i])[:k]
        if oa and ob and oa[0] != ob[0]:
            flips_top1 += 1
        inter = len(set(oa) & set(ob))
        overlaps.append(round(inter / max(1, min(k, len(oa), len(ob))), 4))
    return {"top1_flips": flips_top1,
            "topk_overlap_mean": round(sum(overlaps) / len(overlaps), 4) if overlaps else 0.0,
            "k": k}


def _load_local_model() -> tuple[object | None, str]:
    try:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(
            "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
        return model, ""
    except Exception as exc:  # noqa: BLE001 — причина названа
        return None, f"{type(exc).__name__}: {exc}"[:300]


def _param_bytes(module) -> int:
    return sum(p.numel() * p.element_size() for p in module.parameters())


def quantize_linear_weights_int8(module, torch) -> dict:
    """Симметричная per-tensor int8-квантизация весов nn.Linear (fake-quant).

    Вес копии модели округляется к шагу scale = max|w|/127 и возвращается во
    float32 (dequant) — прямая эмуляция потери точности весов; скорость
    вычисления такая эмуляция не меняет, и это названо в отчёте.
    """
    f32_bytes = 0
    int8_bytes = 0
    layers = 0
    for child in module.modules():
        if not isinstance(child, torch.nn.Linear):
            continue
        with torch.no_grad():
            weight = child.weight.detach().float()
            peak = float(weight.abs().max().item()) if weight.numel() else 0.0
            scale = peak / 127.0 if peak > 0 else 0.0
            if scale > 0:
                q = torch.round(weight / scale).clamp(-127, 127)
                child.weight.data.copy_(q * scale)
            f32_bytes += int(weight.numel()) * 4
            int8_bytes += int(weight.numel()) * 1 + 4  # 4 байта — scale слоя
            layers += 1
    return {"layers": layers, "f32_weight_bytes": f32_bytes,
            "int8_weight_bytes": int8_bytes,
            "ratio": round(int8_bytes / f32_bytes, 4) if f32_bytes else None}


def measure(facade: Facade, questions: list[str], texts: list[str],
            model: object | None, reason: str = "",
            gguf_models: list | None = None) -> dict:
    if model is None:
        return {"available": False, "reason": reason or "эмбеддер недоступен"}
    import copy
    import torch

    # Прогрев: первый вызов encode включает ленивую сборку и искажает время.
    try:
        model.encode(texts[:1] or ["warmup"], normalize_embeddings=True,
                     show_progress_bar=False)
    except Exception:  # noqa: BLE001 — прогрев вспомогательный
        pass

    t0 = time.perf_counter()
    f32_texts = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    ms_f32 = (time.perf_counter() - t0) * 1000.0
    t0 = time.perf_counter()
    f32_q = model.encode(questions, normalize_embeddings=True, show_progress_bar=False)
    ms_q_f32 = (time.perf_counter() - t0) * 1000.0

    try:
        qmodel = copy.deepcopy(model)
        qstats = quantize_linear_weights_int8(qmodel[0].auto_model, torch)
        t0 = time.perf_counter()
        q_texts = qmodel.encode(texts, normalize_embeddings=True,
                                show_progress_bar=False)
        ms_q8 = (time.perf_counter() - t0) * 1000.0
        t0 = time.perf_counter()
        q_q = qmodel.encode(questions, normalize_embeddings=True,
                            show_progress_bar=False)
        ms_q_q8 = (time.perf_counter() - t0) * 1000.0
    except Exception as exc:  # noqa: BLE001 — граница названа
        return {"available": False,
                "reason": f"int8 weights: {type(exc).__name__}: {exc}"[:300],
                "f32_ms": round(ms_f32, 1)}

    f32_list = [[float(x) for x in row] for row in f32_texts]
    q8_list = [[float(x) for x in row] for row in q_texts]
    cos = [cosine(a, b) for a, b in zip(f32_list, q8_list, strict=False)]
    f32_q_list = [[float(x) for x in row] for row in f32_q]
    q8_q_list = [[float(x) for x in row] for row in q_q]

    def _scores(qv, docs):
        return [[sum(a * b for a, b in zip(q, d, strict=False)) for d in docs] for q in qv]

    flips = topk_flips(_scores(f32_q_list, f32_list),
                       _scores(q8_q_list, q8_list), k=6)
    gguf_results = (measure_gguf_models(gguf_models or [], texts, questions,
                                        f32_list, f32_q_list)
                    if gguf_models else [])
    return {
        "available": True,
        "gguf_results": gguf_results,
        "texts": len(texts), "questions": len(questions),
        "min_cosine": min(cos) if cos else None,
        "mean_cosine": round(sum(cos) / len(cos), 6) if cos else None,
        "flips": flips,
        "size_bytes": {"f32": qstats["f32_weight_bytes"],
                       "int8": qstats["int8_weight_bytes"],
                       "ratio": qstats["ratio"], "layers": qstats["layers"]},
        "speed_ms": {"f32_texts": round(ms_f32, 1), "int8_texts": round(ms_q8, 1),
                     "f32_questions": round(ms_q_f32, 1),
                     "int8_questions": round(ms_q_q8, 1)},
        "method": ("ручная симметричная per-tensor int8-квантизация весов "
                   "nn.Linear (fake-quant, dequant обратно во float32) на копии "
                   "модели; скорость эмуляция не ускоряет"),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--project", default="config/ragraf.yaml")
    ap.add_argument("--questions", default=".work/bench-questions-ragraf.json")
    ap.add_argument("--texts", type=int, default=40)
    ap.add_argument("--gguf-model", action="append", default=[],
                    help="дополнительный путь .gguf (можно несколько раз)")
    ap.add_argument("--out", default=".work/bench-quantized-embedder-2026-12-29.json")
    args = ap.parse_args(argv)
    cfg = load_config(args.project)
    facade = Facade(cfg, watch=False)
    rev = facade.current_rev()
    questions: list[str] = []
    if Path(args.questions).is_file():
        payload = json.loads(Path(args.questions).read_text(encoding="utf-8")) or {}
        for q in (payload.get("questions") or [])[:10]:
            questions.append(str(q.get("query") or q.get("ask") or ""))
    questions = [q for q in questions if q]
    conn = facade.lexvec.conn
    rows = conn.execute(
        "SELECT text FROM chunk_text WHERE rev_id = ? ORDER BY chunk_id LIMIT ?",
        (rev, int(args.texts))).fetchall()
    texts = [str(r[0])[:400] for r in rows if r[0]]
    boundary = gguf_boundary(cfg, args.gguf_model)
    model, reason = _load_local_model()
    result = measure(
        facade, questions, texts, model, reason,
        gguf_models=boundary.get("gguf_models") if boundary.get("available") else [],
    )
    gguf_results = result.pop("gguf_results", [])
    payload = {"card": "quantized-embedder-repair", "date": "2026-12-31",
               "corpus": cfg.project, "index_rev": rev,
               "gguf": {**boundary, "results": gguf_results},
               "int8_torch": result}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[quantized-embedder] rev={rev} gguf_available={boundary['available']} "
          f"({boundary.get('reason', '')})")
    for row in gguf_results:
        if row.get("available"):
            print(f"  gguf {row.get('quant')}: min_cos {row.get('min_cosine')} "
                  f"mean {row.get('mean_cosine')} flips {row.get('flips')} "
                  f"size {row.get('size_bytes')} speed {row.get('speed_ms')}")
        else:
            print(f"  gguf {row.get('quant')}: НЕДОСТУПНО — {row.get('reason')}")
    if result.get("available"):
        print(f"  int8: min_cos {result['min_cosine']} mean {result['mean_cosine']} "
              f"flips {result['flips']} size {result['size_bytes']} "
              f"speed {result['speed_ms']}")
    else:
        print(f"  int8: недоступно — {result.get('reason')}")
    print(f"JSON: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
