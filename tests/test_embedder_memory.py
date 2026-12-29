"""Память локального эмбеддера: чистые помощники.

Проверяется: косинус и детерминизм между партиями (одинаковые векторы → 1.0,
сдвиг → меньше), RSS/пик измеряются числом, выгрузки по простою в Embedder
нет (приманка: «модель выгружается сама» не подтверждается).

Запуск: python tests/test_embedder_memory.py
"""
from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import embeddermemory as em  # noqa: E402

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
    print("1. Память процесса")
    rss = em.rss_mb()
    peak = em.peak_rss_mb()
    check(rss is not None and rss > 0, "RSS процесса измерен числом", str(rss))
    check(peak is not None and peak >= rss - 1.0, "пик не меньше текущего RSS", f"{peak}/{rss}")

    print("2. Косинус и детерминизм партий")
    a = [1.0, 0.0, 0.0]
    check(abs(em.cosine(a, a) - 1.0) < 1e-9, "косинус одинаковых векторов 1")
    check(abs(em.cosine(a, [0.0, 1.0, 0.0])) < 1e-9, "ортогональные векторы 0")
    check(em.cosine([0, 0], [1, 0]) == 0.0, "нулевой вектор не даёт деления на ноль")
    same = em.batch_determinism([[1.0, 0.0]], [[1.0, 0.0]])
    check(same["pairs"] == 1 and same["min_cosine"] == 1.0 and same["max_abs_diff"] == 0.0,
          "одинаковые партии побитово совпадают")
    diff = em.batch_determinism([[1.0, 0.0]], [[0.0, 1.0]])
    check(diff["min_cosine"] == 0.0 and diff["max_abs_diff"] == 1.0,
          "разные партии дают заметное расхождение (приманка)")
    empty = em.batch_determinism([], [])
    check(empty["pairs"] == 0 and empty["min_cosine"] is None,
          "пустой вход не притворяется измерением")

    print("3. Простой и выгрузка")
    check(em.idle_unload_supported() is False,
          "выгрузки модели по простою в Embedder нет — модель живёт до конца процесса")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
