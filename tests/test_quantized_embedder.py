"""Квантование эмбеддера: граница GGUF и int8-эмуляция (quantized-embedder-repair).

Запуск: python tests/test_quantized_embedder.py

Что проверяется:
  1. `gguf_boundary` возвращает словарь с флагом available и причиной, когда
     GGUF-рантайма нет (llama_cpp/gguf не установлены в окружении).
  2. `quantize_int8`/`dequantize_int8`: точный масштаб max|v|/127, клип в
     [-127,127], нулевой вектор без деления на ноль, ошибка квантования
     не больше шага scale.
  3. `cosine`: одинаковый вектор 1.0, ортогональный 0.0, пустой 0.0.
  4. `topk_flips`: перестановка меняет top-1 (flips=1), одинаковый порядок —
     flips=0 и overlap=1.0; k ограничивает выборку.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sys
from pathlib import Path

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

_spec = importlib.util.spec_from_file_location(
    "measure_quantized_embedder", str(REPO / "tools" / "measure_quantized_embedder.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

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
    print("\n=== 1. Граница GGUF ===")
    b = M.gguf_boundary()
    check(isinstance(b, dict) and "available" in b and "missing_modules" in b,
          "gguf_boundary отдаёт флаг и список недостающих модулей")
    if b["available"]:
        paths = b.get("gguf_models") or []
        check(bool(paths) and all(str(p).lower().endswith(".gguf") for p in paths),
              "GGUF-модель найдена в кэше/каталоге и путь назван", str(paths)[:200])
        check(not b.get("missing_modules"),
              "GGUF-рантайм (llama_cpp, gguf) установлен", str(b.get("missing_modules")))
        check(Path(b.get("model_path") or "").is_file(),
              "model_path указывает на существующий файл", str(b.get("model_path")))
    else:
        check("reason" in b and bool(b.get("reason")),
              "GGUF недоступен — причина названа", str(b))
        check(bool(b.get("missing_modules")) or "нет GGUF-модели" in str(b.get("reason")),
              "причина называет модули или отсутствие модели", str(b))
    check(callable(getattr(M, "measure_gguf_models", None)),
          "функция замера GGUF-квантов присутствует")

    print("\n=== 2. int8 квантизация вектора ===")
    vec = [1.0, -0.5, 0.25, 0.0]
    q, scale = M.quantize_int8(vec)
    check(len(q) == len(vec) and all(-127 <= x <= 127 for x in q),
          "квантованные значения в [-127,127]")
    check(abs(scale - 1.0 / 127.0) < 1e-9, "scale = max|v|/127", str(scale))
    deq = M.dequantize_int8(q, scale)
    err = [abs(a - b) for a, b in zip(vec, deq, strict=False)]
    check(max(err) <= scale + 1e-9, "ошибка не больше шага scale", str(max(err)))
    zq, zs = M.quantize_int8([0.0, 0.0])
    check(zq == [0, 0] and zs == 0.0, "нулевой вектор — без деления на ноль")
    check(M.dequantize_int8(zq, zs) == [0.0, 0.0], "dequant нулевого — нули")

    print("\n=== 3. cosine ===")
    check(abs(M.cosine([1.0, 0.0], [1.0, 0.0]) - 1.0) < 1e-9, "одинаковый — 1.0")
    check(abs(M.cosine([1.0, 0.0], [0.0, 1.0])) < 1e-9, "ортогональный — 0.0")
    check(M.cosine([], [1.0]) == 0.0, "пустой — 0.0")
    check(M.cosine([0.0, 0.0], [1.0, 1.0]) == 0.0, "нулевой — 0.0")

    print("\n=== 4. topk_flips ===")
    a = [[0.9, 0.5, 0.1], [0.8, 0.7, 0.6]]
    same = M.topk_flips(a, a, k=2)
    check(same["top1_flips"] == 0 and same["topk_overlap_mean"] == 1.0,
          "одинаковый порядок — без flips", str(same))
    b = [[0.5, 0.9, 0.1], [0.8, 0.7, 0.6]]
    flip = M.topk_flips(a, b, k=2)
    check(flip["top1_flips"] == 1, "другой top-1 — flip", str(flip))
    check(0.0 <= flip["topk_overlap_mean"] <= 1.0, "overlap в [0,1]")
    k1 = M.topk_flips(a, a, k=1)
    check(k1["k"] == 1, "k сохраняется")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
