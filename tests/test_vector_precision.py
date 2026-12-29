"""Профили точности векторов f32/f16/int8/binary (vector-precision-profile).

Карточка `vector-precision-profile` (14j, 2026-12-26). Проверяется:
  1. bytes_per_vector: 1536 / 768 / 388 / 48 для dim=384; неизвестный профиль —
     исключение (приманка).
  2. encode_matrix: f32 и f16 сохраняют топ; int8 близок; binary — отдельный
     режим hamming; storage_bytes соответствует профилю.
  3. recall_at_k: доля общих соседей.
  4. evaluate_precision на синтетической матрице: все четыре профиля есть в
     ответе, f32 имеет recall 1.0, f16 >= int8, binary слабее f16 (приманка на
     «binary бесплатен»).

Запуск: python tests/test_vector_precision.py
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import vectorprecision as vp  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def main() -> int:
    print("1. Размер вектора")
    check(vp.bytes_per_vector("f32", 384) == 1536, "f32: 1536 байт")
    check(vp.bytes_per_vector("f16", 384) == 768, "f16: 768 байт")
    check(vp.bytes_per_vector("int8", 384) == 388, "int8: 388 байт (384 + масштаб)")
    check(vp.bytes_per_vector("binary", 384) == 48, "binary: 48 байт (384 бита)")
    try:
        vp.bytes_per_vector("float128", 384)
        check(False, "неизвестный профиль должен бросать")
    except ValueError:
        check(True, "неизвестный профиль — ValueError")

    print("2. Кодирование")
    rng = np.random.default_rng(7)
    m = rng.normal(size=(12, 8)).astype(np.float32)
    enc_f32 = vp.encode_matrix(m, "f32")
    enc_f16 = vp.encode_matrix(m, "f16")
    enc_i8 = vp.encode_matrix(m, "int8")
    enc_bin = vp.encode_matrix(m, "binary")
    check(enc_f32["mode"] == "dot" and enc_f16["mode"] == "dot"
          and enc_i8["mode"] == "dot" and enc_bin["mode"] == "hamming",
          "режимы поиска названы")
    check(enc_f32["storage_bytes"] == 12 * 8 * 4, "f32 storage_bytes точен")
    check(enc_f16["storage_bytes"] == 12 * 8 * 2, "f16 storage_bytes вдвое меньше")
    check(enc_i8["storage_bytes"] == 12 * (8 + 4), "int8 storage_bytes: байты + масштаб")
    check(enc_bin["storage_bytes"] == 12 * 1, "binary storage_bytes: 1 байт на 8 измерений")

    print("3. recall_at_k")
    check(vp.recall_at_k(np.array([1, 2, 3]), np.array([1, 2, 9]), 3) == 2 / 3,
          "2 из 3 общих соседей")
    check(vp.recall_at_k(np.array([1]), np.array([5]), 1) == 0.0, "нет общих — 0")
    check(vp.recall_at_k(np.array([1, 2]), np.array([2, 1]), 2) == 1.0,
          "порядок внутри top-k не важен для recall@k")

    print("4. Сравнение профилей")
    rng = np.random.default_rng(11)
    base = rng.normal(size=(60, 8)).astype(np.float32)
    base /= np.linalg.norm(base, axis=1, keepdims=True)
    queries = base[:8] + rng.normal(scale=0.05, size=(8, 8)).astype(np.float32)
    res = vp.evaluate_precision(base, queries, top_k=5, k=5)
    prof = res["profiles"]
    check(set(prof) == {"f32", "f16", "int8", "binary"}, "все четыре профиля измерены")
    check(prof["f32"]["recall_at_k"] == 1.0 and prof["f32"]["hit_at_1"] == 1.0,
          "f32 — эталон recall 1.0")
    check(prof["f16"]["recall_at_k"] >= prof["int8"]["recall_at_k"] - 0.01,
          "f16 не хуже int8 (с точностью шума)", str(prof["f16"]["recall_at_k"]))
    check(prof["binary"]["recall_at_k"] < prof["f16"]["recall_at_k"],
          "binary слабее f16 — не «бесплатный» профиль",
          f"binary={prof['binary']['recall_at_k']} f16={prof['f16']['recall_at_k']}")
    check(prof["binary"]["bytes_per_vector"] < prof["int8"]["bytes_per_vector"]
          < prof["f16"]["bytes_per_vector"] < prof["f32"]["bytes_per_vector"],
          "размеры убывают от f32 к binary")
    check(res["vectors"] == 60 and res["dim"] == 8 and res["queries"] == 8,
          "размеры матрицы и число запросов в ответе")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
