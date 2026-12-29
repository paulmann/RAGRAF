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
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

CROSS_GGUF = ("llama_cpp", "gguf")


def gguf_boundary() -> dict:
    """Есть ли GGUF-рантайм/модель: без них числа Q8_0/Q4_K_M не выдумываются."""
    missing: list[str] = []
    for name in CROSS_GGUF:
        try:
            __import__(name)
        except Exception:  # noqa: BLE001 — отсутствие названо
            missing.append(name)
    models = list(Path.cwd().glob("*.gguf"))
    if missing or not models:
        return {"available": False,
                "reason": ("нет GGUF-рантайма: " + ", ".join(missing)) if missing
                else "нет GGUF-модели в рабочем каталоге",
                "missing_modules": missing, "gguf_models": [m.name for m in models]}
    return {"available": True, "missing_modules": [], "gguf_models": [m.name for m in models]}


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
            model: object | None, reason: str = "") -> dict:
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
    return {
        "available": True,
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
    boundary = gguf_boundary()
    model, reason = _load_local_model()
    result = measure(facade, questions, texts, model, reason)
    payload = {"card": "quantized-embedder-repair", "date": "2026-12-29",
               "corpus": cfg.project, "index_rev": rev,
               "gguf": boundary, "int8_torch": result}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8", newline="\n")
    print(f"[quantized-embedder] rev={rev} gguf_available={boundary['available']} "
          f"({boundary.get('reason', '')})")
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
