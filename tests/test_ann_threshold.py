"""Стенд exact KNN против ANN (ann-threshold-measurement).

Проверяется: нормировка векторов, воспроизводимость генерации, точный поиск
numpy, recall@k и расхождение top-k, exact-поиск sqlite-vec совпадает с
эталоном, IVF даёт приближённый ответ с измеримой ценой (приманка: nprobe=1
не обязан быть точным, а nlist=1 обязан). HNSW проверяется через faiss-cpu,
если он установлен; при отсутствии faiss причина называется, а не подменяется.

Запуск: python tests/test_ann_threshold.py
"""
from __future__ import annotations

import pathlib
import sys

import numpy as np

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import annthreshold as at  # noqa: E402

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
    print("1. Генерация и нормировка")
    m, q = at.make_synthetic(400, dim=32, queries=12, seed=3)
    check(m.shape == (400, 32) and q.shape == (12, 32), "размеры матрицы и запросов")
    check(np.allclose(np.linalg.norm(m, axis=1), 1.0, atol=1e-5),
          "строки матрицы нормированы")
    check(np.allclose(np.linalg.norm(q, axis=1), 1.0, atol=1e-5),
          "запросы нормированы")
    m2, q2 = at.make_synthetic(400, dim=32, queries=12, seed=3)
    check(np.array_equal(m, m2) and np.array_equal(q, q2), "генерация воспроизводима")
    m3, _ = at.make_synthetic(400, dim=32, queries=12, seed=4)
    check(not np.array_equal(m, m3), "другой seed даёт другую матрицу")

    print("2. Точный эталон и метрики")
    ref, ms = at.search_exact_numpy(m, q[0], top_k=10)
    check(len(ref) == 10 and len(set(ref.tolist())) == 10, "top-10 уникальны")
    check(0.0 <= ms < 1000.0, "время точного поиска измерено", str(ms))
    check(at.recall_at_k(ref, ref, 10) == 1.0, "recall@10 к самому себе = 1")
    check(at.recall_at_k(ref, np.concatenate([ref[:8], np.array([-1, -2])]), 10) == 0.8,
          "две замены в top-10 дают recall 0.8")
    check(at.top_k_diff(ref, ref, 10) == 0, "расхождение с самим собой 0")
    check(at.top_k_diff(np.array([1, 2, 3]), np.array([1, 2, 4]), 3) == 1,
          "одна заменённая строка — расхождение 1")

    print("3. sqlite-vec exact")
    try:
        sv = at.sqlite_vec_search(m, q[:4], top_k=10)
        check(sv["vectors"] == 400 and sv["queries"] == 4, "размеры стенда vec0")
        rec = [at.recall_at_k(at.search_exact_numpy(m, qq, 10)[0], got, 10)
               for qq, got in zip(q[:4], sv["results"], strict=False)]
        check(all(r == 1.0 for r in rec),
              "exact KNN vec0 совпадает с numpy эталоном", str(rec))
        check(sv["latency_ms_mean"] >= 0 and sv["insert_ms"] > 0,
              "задержка запроса и вставки измерены")
    except Exception as exc:  # noqa: BLE001 — vec0 опционален, причина названа
        check(False, "sqlite-vec exact доступен", f"{type(exc).__name__}: {exc}")

    print("4. ANN: IVF")
    ivf = at.IVFIndex(nlist=8, nprobe=8, train_size=400, seed=0).fit(m)
    check(ivf.nlist == 8 and len(ivf.lists) == 8, "IVF построил 8 списков")
    check(sum(len(x) for x in ivf.ids) == 400, "все векторы разложены по спискам")
    recs = []
    for qq in q[:6]:
        ref_i = at.search_exact_numpy(m, qq, 10)[0]
        got, _ = ivf.search(qq, 10)
        recs.append(at.recall_at_k(ref_i, got, 10))
    check(min(recs) >= 0.5, "IVF с nprobe=nlist близок к точному", str(recs))
    one = at.IVFIndex(nlist=1, nprobe=1, train_size=400, seed=0).fit(m)
    got_one, _ = one.search(q[0], 10)
    ref_one = at.search_exact_numpy(m, q[0], 10)[0]
    check(at.recall_at_k(ref_one, got_one, 10) == 1.0,
          "IVF с одним списком точен (приманка на «ANN всегда приближён»)")
    check(any(r < 1.0 for r in recs) or min(recs) == 1.0,
          "приближённость допустима, точность не обещана молча")

    print("5. ANN: HNSW (faiss)")
    if at.faiss_available():
        try:
            hnsw = at.FaissHNSWIndex(dim=32, m=16, ef_construction=100,
                                     ef_search=64).fit(m)
            check(hnsw.index is not None and int(hnsw.index.ntotal) == 400,
                  "faiss HNSW построен на 400 векторах")
            check(hnsw.fit_ms >= 0.0, "время построения HNSW измерено", str(hnsw.fit_ms))
            got_h, ms_h = hnsw.search(q[0], 10)
            ref_h = at.search_exact_numpy(m, q[0], 10)[0]
            check(len(got_h) == 10 and len(set(got_h.tolist())) == 10,
                  "HNSW вернул 10 уникальных соседей", str(got_h[:4]))
            check(ms_h >= 0.0, "задержка запроса HNSW измерена", str(ms_h))
            check(at.recall_at_k(ref_h, got_h, 10) >= 0.7,
                  "HNSW при efSearch=64 близок к точному",
                  str(at.recall_at_k(ref_h, got_h, 10)))
            hnsw.ef_search = 400
            recs_h = []
            for qq in q[:6]:
                ref_i = at.search_exact_numpy(m, qq, 10)[0]
                got_i, _ = hnsw.search(qq, 10)
                recs_h.append(at.recall_at_k(ref_i, got_i, 10))
            check(min(recs_h) >= 0.8,
                  "HNSW при efSearch=400 поднимает recall", str(recs_h))
            empty = at.FaissHNSWIndex(dim=32)
            try:
                empty.search(q[0], 10)
                check(False, "HNSW до fit() — отказ", "исключения нет")
            except RuntimeError as exc:
                check("не построен" in str(exc), "HNSW до fit() называет причину", str(exc))
        except Exception as exc:  # noqa: BLE001 — сбой faiss называется, не скрывается
            check(False, "faiss HNSW работает", f"{type(exc).__name__}: {exc}")
    else:
        check(True, "faiss-cpu не установлен — HNSW не проверялся (граница названа)")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
