#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Векторный слой: число векторов в контракте и выдача, которую он реально даёт.

Запуск: python tests/test_vector_layer.py

Два измеренных дефекта, из-за которых «векторный чанк» нельзя было ни увидеть,
ни замерить (30.11.2026, идея `token-economy-benchmark`):

  1. `op_index_status` читал ключ `vectors`, которого `lexvec.counts()` не
     возвращает НИКОГДА (там `vec_chunk`). Ответ объявлял «вектор НЕДОСТУПЕН»
     при 22 406 живых векторах в собственном корпусе и 31 154 в CONBAT, а
     проверка качества на том же состоянии печатала `ok` с тем же числом —
     отчёт расходился сам с собой.
  2. `search_vector` брал `limit*3` ближайших соседей из `vec0`, где лежат
     векторы ВСЕХ ревизий. Если ближайшие принадлежали файлам, которых в
     ревизии уже нет, ответ был пуст: на CONBAT из 15 соседей ревизии
     принадлежал 0, из 100 — 14. Пустой ответ неотличим от «не нашлось».

Проверяется свойство, а не написание: число в ответе равно числу векторов
ревизии (посчитанному отдельно), выдача непуста при заведомо мёртвых соседях,
чужих путей в ней нет, порядок воспроизводим. Приманки: 60 мёртвых векторов
ровно в точке запроса и вторая ревизия, собранная без векторов.

Модель эмбеддингов подменяется детерминированной заглушкой: проверяется
контракт хранилища, а не работа ONNX-модели (её отсутствие — законная
деградация, а не провал этого набора).
"""
from __future__ import annotations

import hashlib
import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import config as config_mod  # noqa: E402
from ragraf import indexer as indexer_mod  # noqa: E402
from ragraf import store as store_mod  # noqa: E402
from ragraf.embeddings import EmbeddingStatus  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.lexvec import _vec_to_blob  # noqa: E402

PASS = 0
FAIL = 0
PHP = "<?php\nfunction f{i}() {{ return {i}; }}  // метка-v{v}\n"
DEAD_NEIGHBOURS = 60


def check(cond: bool, title: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {title}")
    else:
        FAIL += 1
        print(f"  [FAIL] {title}" + (f" | {detail}" if detail else ""))


def _vec(text: str) -> list[float]:
    """Детерминированный вектор размерности 384 из текста."""
    out: list[float] = []
    seed = text.encode("utf-8")
    while len(out) < 384:
        seed = hashlib.sha256(seed).digest()
        out.extend(((b / 255.0) - 0.5) for b in seed)
    out = out[:384]
    norm = sum(v * v for v in out) ** 0.5 or 1.0
    return [v / norm for v in out]


class _FakeEmbedder:
    """Заглушка модели: контракт `Embedder`, векторы детерминированы текстом."""

    def __init__(self, cfg, *, allow_download: bool = False) -> None:
        self.cfg = cfg
        self.model_name = cfg.embedding.model
        self.dim = cfg.embedding.dim
        self.allow_download = allow_download

    def cached(self) -> bool:
        return True

    def status(self) -> EmbeddingStatus:
        return EmbeddingStatus(True, self.model_name, self.dim)

    def available(self) -> bool:
        return True

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [_vec(t) for t in texts]

    def embed_one(self, text: str) -> list[float]:
        return _vec(text)


def _write_corpus(corpus: pathlib.Path, version: str, prefix: str = "u") -> None:
    for i in range(6):
        (corpus / "src" / f"{prefix}{i}.php").write_text(
            PHP.format(i=i, v=version), encoding="utf-8")


def _result(env):
    return env["result"] if isinstance(env, dict) and "result" in env else env


def main() -> int:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        work = pathlib.Path(tmp)
        corpus = work / "corpus"
        (corpus / "src").mkdir(parents=True)
        (corpus / "composer.json").write_text("{}", encoding="utf-8")
        _write_corpus(corpus, "1")

        config_path = work / "corpus.yaml"
        config_path.write_text(
            f"project: vector-layer\nroot: {corpus.as_posix()}\n"
            "languages:\n  - php\ninclude:\n  - \"**/*.php\"\n"
            "exclude:\n  - \"**/.ragraf/**\"\n", encoding="utf-8")
        cfg = config_mod.load(config_path)

        indexer_mod.Embedder = _FakeEmbedder  # модель не нужна: проверяется контракт

        print("=" * 78)
        print("1. РЕВИЗИЯ С ВЕКТОРАМИ: ЧТО ГОВОРИТ КОНТРАКТ")
        print("=" * 78)
        idx = indexer_mod.Indexer(cfg)
        report = idx.run(budget_seconds=600, with_vectors=True)
        idx.close()
        check(report.ok, "индекс собрался", str(report.notes[-1:]))
        check(report.vectors > 0, "векторы посчитаны", f"vectors={report.vectors}")

        fac = Facade(cfg, tool="test_vector_layer", telemetry=False, watch=False)
        rev = fac.current_rev()
        counts = fac.lexvec.counts(rev)
        vec_in_rev = int(counts.get("vec_chunk") or 0)
        env = fac.op_index_status()
        res = _result(env)

        check(vec_in_rev == report.vectors,
              "векторов в ревизии столько же, сколько посчитал индексатор",
              f"counts={vec_in_rev}, отчёт={report.vectors}")
        check(int(res.get("vectors_indexed") or 0) == vec_in_rev,
              "status.vectors_indexed = числу векторов ревизии",
              f"status={res.get('vectors_indexed')}, хранилище={vec_in_rev}")
        check(res.get("vector_available") is True,
              "status.vector_available истинно при живых векторах",
              f"получено {res.get('vector_available')}, vec_ok={fac.lexvec.vec_ok}")
        check((res.get("vector_note") or "") == "",
              "причина недоступности пуста, когда вектор работает",
              f"note={res.get('vector_note')!r}")

        print()
        print("=" * 78)
        print("2. ПРИМАНКА: БЛИЖАЙШИЕ СОСЕДИ ПРИНАДЛЕЖАТ ДРУГОЙ РЕВИЗИИ")
        print("=" * 78)
        graph = store_mod.connect(cfg.graph_db, readonly=True)
        rev_paths = {str(r["path"]) for r in graph.execute(
            "SELECT path FROM file WHERE rev_id = ?", (rev,))}
        graph.close()

        query_vec = _vec("испытание разряда")
        blob = _vec_to_blob(query_vec)
        conn = fac.lexvec.conn
        for i in range(DEAD_NEIGHBOURS):
            conn.execute(
                "INSERT INTO vec_chunk(chunk_id, rev_id, embedding) VALUES (?, ?, ?)",
                (f"dead-{i:03d}", "rev-9999", blob))
        conn.commit()

        hits = fac.lexvec.search_vector(rev, query_vec, limit=3)
        check(len(hits) == 3,
              f"выдача полна при {DEAD_NEIGHBOURS} мёртвых соседях в точке запроса",
              f"получено {len(hits)} хитов")
        check(all(h.path in rev_paths for h in hits),
              "в выдаче нет путей, которых в ревизии нет",
              f"чужие: {[h.path for h in hits if h.path not in rev_paths][:3]}")
        check(len({h.chunk_id for h in hits}) == len(hits),
              "один чанк не занимает два места", f"хитов {len(hits)}")
        again = fac.lexvec.search_vector(rev, query_vec, limit=3)
        check([h.chunk_id for h in again] == [h.chunk_id for h in hits],
              "повторный вызов даёт тот же порядок (детерминизм)")

        print()
        print("=" * 78)
        print("3. ПРИМАНКА: РЕВИЗИЯ, СОБРАННАЯ БЕЗ ВЕКТОРОВ")
        print("=" * 78)
        _write_corpus(corpus, "2", prefix="w")  # другие ПУТИ -> другие chunk_id
        for old in (corpus / "src").glob("u*.php"):
            old.unlink()
        idx2 = indexer_mod.Indexer(cfg)
        report2 = idx2.run(budget_seconds=600, with_vectors=False)
        idx2.close()
        check(report2.ok, "вторая ревизия собралась")
        fac2 = Facade(cfg, tool="test_vector_layer", telemetry=False, watch=False)
        res2 = _result(fac2.op_index_status())
        check(int(res2.get("vectors_indexed") or 0) == 0,
              "vectors_indexed = 0, когда у чанков ревизии векторов нет",
              f"получено {res2.get('vectors_indexed')}")
        check(res2.get("vector_available") is False,
              "vector_available ложно, хотя библиотека и модель на месте",
              f"получено {res2.get('vector_available')}")
        check("векторов в ревизии нет" in (res2.get("vector_note") or ""),
              "причина названа: векторов в ревизии нет",
              f"note={res2.get('vector_note')!r}")

    print()
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    # Итог в форме контракта с раннером (`tools/check_all.py` разбирает именно её):
    # без этой строки исправный набор числился «молчит» — 30.6 с работы и 14
    # проверок невидимы для сводки (замер 03.12.2026).
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
