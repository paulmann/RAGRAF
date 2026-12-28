"""Паритет бэкендов эмбеддера (embedding-backend-parity).

Идея 17.12.2026 (8/10): одна модель и одни тексты на разных бэкендах (ONNX
CPU, torch CPU, CUDA) — минимальный косинус, максимальная разница координат,
несовпадения top-1/top-6, латентность и память; отпечаток бэкенда в vec_meta;
гейт: не смешивать индекс и запросы с разными бэкендами без проверки.

Проверяется:
  1. backend_fingerprint детерминирован и различает onnx/torch/cpu/cuda;
  2. parity_compare: одинаковые/возмущённые векторы, перестановка соседей,
     пустой вход;
  3. таблица embedding_parity: запись/чтение, пара не зависит от порядка;
  4. parity_allows: пустой индекс/совпадение/чужой без записи/запись выше и
     ниже порога/часть бэкендов без паритета;
  5. vec_meta.backend: догоняющая миграция старой базы; запись отпечатка при
     индексации с векторами (ONNX), vec_backends(rev);
  6. гейт запроса: подмена бэкенда активной ревизии на чужой → в limits
     причина «паритет бэкендов не подтверждён», лексика находит; записанный
     паритет 0.9995 → примечание «паритет подтверждён»; запись ниже порога →
     снова отказ;
  7. гейт индексации: предыдущая ревизия с чужим бэкендом без паритета →
     новые векторы не создаются, причина в notes; после записи паритета создаются.

Набор герметичен (временные корпуса/базы), но использует кэш модели ONNX.
"""

from __future__ import annotations

import base64
import os
import pathlib
import secrets
import shutil
import sqlite3
import sys
import tempfile

TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-embparity-"))
REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import compute, store  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


SAVED_ENV = {k: os.environ.get(k) for k in (
    "RAGRAF_CATALOG_DIR", "RAGRAF_HOME", "RAGRAF_CONFIG_DIR", "RAGRAF_SECRETS_KEY",
    "RAGRAF_AGENT", "RAGRAF_EDITION_LICENSE", "RAGRAF_EDITION_PUBKEY",
    "RAGRAF_EDITION", "RAGRAF_EDITION_BASELINE")}

try:
    print("=== 1. backend_fingerprint ===")
    fp_onnx = compute.backend_fingerprint("onnx", "cpu")
    check(fp_onnx.startswith("onnx|device=cpu|onnxruntime="),
          "onnx: формат и версия библиотеки", fp_onnx)
    check(fp_onnx == compute.backend_fingerprint("onnx", "cpu"),
          "отпечаток детерминирован")
    fp_tcpu = compute.backend_fingerprint("torch", "cpu")
    fp_cuda = compute.backend_fingerprint("torch", "cuda:0")
    check(fp_tcpu.startswith("torch|device=cpu|torch="),
          "torch-cpu: формат", fp_tcpu)
    check("device=cuda:0" in fp_cuda and fp_cuda != fp_tcpu,
          "cuda отличается от cpu", fp_cuda)
    check(fp_onnx != fp_tcpu, "onnx отличается от torch")

    print()
    print("=== 2. parity_compare ===")
    base = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0],
            [0.9, 0.1, 0.0]]
    same = compute.parity_compare(base, base)
    check(same["min_cosine"] == 1.0 and same["max_abs_diff"] == 0.0,
          "одинаковые векторы: cos=1, diff=0", str(same))
    check(same["top1_mismatch"] == 0 and same["top6_mismatch"] == 0,
          "одинаковые векторы: несовпадений соседей нет")
    noisy = [[x + (0.001 if i % 2 else -0.001) for x in row]
             for i, row in enumerate(base)]
    near = compute.parity_compare(base, noisy)
    check(near["min_cosine"] is not None and 0.999 < near["min_cosine"] <= 1.0,
          "малое возмущение: коснус близок к 1", str(near["min_cosine"]))
    check(near["max_abs_diff"] is not None and near["max_abs_diff"] > 0,
          "малое возмущение: разница координат видна", str(near["max_abs_diff"]))
    # Перестановка: меняем местами второй и третий вектор во второй руке —
    # топ-1 у текстов 2 и 3 становится другим (сосед 1 вместо 2).
    import math as _math
    ring = [[_math.cos(2 * _math.pi * i / 8), _math.sin(2 * _math.pi * i / 8)]
            for i in range(8)]
    swapped = [ring[1], ring[0]] + ring[2:]
    sw = compute.parity_compare(ring, swapped)
    check(sw["top1_mismatch"] >= 1, "перестановка соседей: top-1 mismatch считаются",
          str(sw))
    check(sw["top6_mismatch"] >= 1, "перестановка соседей: top-6 mismatch считаются",
          str(sw))
    check(sw["top1_mismatch"] <= sw["texts"], "mismatch не больше числа текстов")
    empty = compute.parity_compare([], [])
    check(empty["reason"] and empty["min_cosine"] is None,
          "пустой вход: причина, не 1.0", str(empty))
    diff_len = compute.parity_compare(base, base[:2])
    check(bool(diff_len["reason"]), "разное число векторов: причина")

    print()
    print("=== 3. Таблица embedding_parity ===")
    conn = store.connect(TMP / "control.sqlite")
    store.init_control(conn)
    ok = compute.parity_record(conn, model="m1", a_backend="b|x", b_backend="a|y",
                               min_cosine=0.9995, max_abs_diff=0.001,
                               top1_mismatch=0, top6_mismatch=0, texts=10)
    check(ok is True, "parity_record записал")
    recs = compute.parity_records(conn, "m1")
    check(len(recs) == 1, "одна запись паритета", str(recs))
    key = next(iter(recs))
    check(key == ("a|y", "b|x"), "пара ключей упорядочена (порядок не важен)", str(key))
    check(abs(float(recs[key]["min_cosine"]) - 0.9995) < 1e-9,
          "min_cosine прочитан", str(recs[key]["min_cosine"]))
    check(compute.parity_records(conn, "другая-модель") == {},
          "другая модель — пусто")
    compute.parity_record(conn, model="m1", a_backend="b|x", b_backend="a|y",
                          min_cosine=0.5)
    recs2 = compute.parity_records(conn, "m1")
    check(len(recs2) == 1 and abs(float(recs2[key]["min_cosine"]) - 0.5) < 1e-9,
          "повторная запись обновляет, а не дублирует", str(recs2))

    print()
    print("=== 4. parity_allows ===")
    check(compute.parity_allows("q", [], {}) == (True, ""),
          "индекс без отпечатков (NULL) — можно")
    check(compute.parity_allows("q", ["q"], {}) == (True, ""), "совпал — можно")
    allowed, note = compute.parity_allows("q", ["other"], {})
    check(allowed is False and "не подтверждён" in note and "bench_embedding_parity"
          in note, "чужой без записи — нельзя, причина и подсказка", note[:120])
    good = {("other", "q"): {"min_cosine": 0.9995}}
    allowed, note = compute.parity_allows("q", ["other"], good)
    check(allowed is True and "паритет подтверждён" in note,
          "запись 0.9995 выше порога — можно с примечанием", note[:120])
    low = {("other", "q"): {"min_cosine": 0.997}}
    allowed, note = compute.parity_allows("q", ["other"], low)
    check(allowed is False and "ниже порога" in note,
          "запись 0.997 ниже порога — нельзя", note[:120])
    partial = {("other", "q"): {"min_cosine": 0.9999}}
    allowed, note = compute.parity_allows("q", ["other", "third"], partial)
    check(allowed is False, "один из бэкендов индекса без паритета — нельзя", note[:80])
    allowed, note = compute.parity_allows(
        "q", ["q", "other"], {("other", "q"): {"min_cosine": 0.9999}})
    check(allowed is True and "паритет подтверждён" in note,
          "свой бэкенд в индексе + паритет с чужим — можно")

    print()
    print("=== 5. vec_meta.backend: миграция и запись ===")
    old_db = TMP / "old_lex.sqlite"
    oc = sqlite3.connect(str(old_db))
    oc.execute("CREATE TABLE vec_meta (rev_id TEXT, chunk_id TEXT, model TEXT,"
               " model_version TEXT, chunk_sha256 TEXT, text_hash TEXT,"
               " PRIMARY KEY (rev_id, chunk_id))")
    oc.execute("CREATE TABLE chunk_map (rev_id TEXT, chunk_id TEXT, source_kind TEXT,"
               " path TEXT, node_id TEXT, start_line INTEGER, end_line INTEGER,"
               " lang TEXT, tokens INTEGER, doc_role TEXT)")
    oc.commit()
    oc.close()
    lv = store.connect(old_db)
    lv.row_factory = sqlite3.Row
    from ragraf.lexvec import LexVecStore

    holder = LexVecStore.__new__(LexVecStore)
    holder.conn = lv
    holder._migrate_doc_role()
    cols = {r["name"] for r in lv.execute("PRAGMA table_info(vec_meta)")}
    check("backend" in cols, "миграция добавила vec_meta.backend", str(sorted(cols)))
    holder._migrate_doc_role()
    cols2 = {r["name"] for r in lv.execute("PRAGMA table_info(vec_meta)")}
    check(cols2 == cols, "повторная миграция идемпотентна")
    check(holder.vec_backends("rev-1") == {}, "vec_backends на пустой базе — {}")
    lv.close()

    print()
    print("=== 6-7. Сквозной: индексация с векторами и гейт запроса/индексации ===")
    (TMP / "catalog").mkdir()
    os.environ["RAGRAF_CATALOG_DIR"] = str(TMP / "catalog")
    os.environ["RAGRAF_HOME"] = str(TMP / "home")
    os.environ["RAGRAF_CONFIG_DIR"] = str(TMP / "config")
    os.environ["RAGRAF_SECRETS_KEY"] = base64.b64encode(
        secrets.token_bytes(32)).decode("ascii")
    os.environ["RAGRAF_AGENT"] = "test-embparity"

    from ragraf import edition as edition_mod
    from ragraf import signing
    from ragraf.config import load as load_config
    from ragraf.facade import Facade
    from ragraf.indexer import Indexer
    from ragraf.init_corpus import create_config

    key = TMP / "key.txt"
    signing.ensure_key(key)
    lic = TMP / "parity.license"
    lic.write_bytes(b'{"schema": 1, "edition": "enterprise", "licensee": "x"}')
    signing.sign_file(lic, key)
    os.environ[edition_mod.LICENSE_ENV] = str(lic)
    os.environ[edition_mod.PUBKEY_ENV] = signing.public_key_b64(key)
    os.environ.pop(edition_mod.DECLARED_ENV, None)
    os.environ.pop(edition_mod.BASELINE_ENV, None)

    corpus = TMP / "corpus"
    (corpus / "src").mkdir(parents=True)
    (corpus / ".gitignore").write_text(".work/\n", encoding="utf-8")
    (corpus / "src" / "search.py").write_text(
        '"""Поиск по корпусу."""\n\n\n'
        "def search_corpus(query: str) -> list[str]:\n"
        '    """Ищет документы по запросу."""\n'
        "    return [query]\n", encoding="utf-8")
    (corpus / "src" / "rank.py").write_text(
        "def rank_hits(items):\n    return sorted(items)\n", encoding="utf-8")
    (corpus / "src" / "cache.py").write_text(
        "def cache_get(key):\n    return key\n", encoding="utf-8")
    cfg_path, _scan = create_config(corpus, project="parityprobe",
                                    config_path=corpus / "corpus.yaml")
    text = cfg_path.read_text(encoding="utf-8").replace(
        "joern_enabled: true", "joern_enabled: false")
    cfg_path.write_text(text, encoding="utf-8", newline="\n")
    cfg = load_config(cfg_path)
    idx = Indexer(cfg, mode="fast")
    try:
        rep = idx.run(with_vectors=True)
    finally:
        idx.close()
    rev1 = str(rep.rev_id or "")
    check(bool(rep.ok) and bool(rev1), "индекс с векторами собран", f"{rep.ok} {rev1}")
    conn = store.connect(cfg.lexvec_db, readonly=True)
    rows = conn.execute("SELECT COALESCE(backend, '') AS b, COUNT(*) AS n"
                        " FROM vec_meta WHERE rev_id = ? GROUP BY b", (rev1,)).fetchall()
    conn.close()
    by_backend = {str(r[0]): int(r[1]) for r in rows}
    onnx_rows = sum(n for fp, n in by_backend.items() if fp.startswith("onnx|"))
    check(onnx_rows > 0, "векторы новой ревизии несут отпечаток onnx-бэкенда",
          str(by_backend))
    fp_onnx_actual = next((fp for fp in by_backend if fp.startswith("onnx|")), "")
    check("onnxruntime=" in fp_onnx_actual, "отпечаток содержит сборку onnxruntime",
          fp_onnx_actual)

    fake = "torch|device=cuda:0|torch=0.0|cuda=0|gpu=FAKE PARITY PROBE"
    fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
    try:
        ok_search = fc.op_search("ищет документы по запросу поиск корпус", limit=5)
        limits_ok = " ".join(str(x) for x in (ok_search.get("limits") or []))
        check("паритет бэкендов не подтверждён" not in limits_ok,
              "свой бэкенд запроса совпадает с индексом — вектора не отключались",
              limits_ok[:160])
        check(bool(ok_search.get("result")), "лексический/гибридный поиск находит",
              str(ok_search.get("found")))
    finally:
        fc.close()

    # Подмена бэкенда в vec_meta (лексическая база) — гейт должен отказать.
    lvc = store.connect(cfg.lexvec_db)
    lvc.execute("UPDATE vec_meta SET backend = ? WHERE rev_id = ?", (fake, rev1))
    lvc.commit()
    lvc.close()
    fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
    try:
        denied = fc.op_search("ищет документы по запросу поиск корпус", limit=5)
        limits = " ".join(str(x) for x in (denied.get("limits") or []))
        check("паритет бэкендов не подтверждён" in limits,
              "чужой бэкенд индекса без записи → вектор не применён с причиной",
              limits[:200])
        check(bool(denied.get("result")), "при отказе вектора лексика всё равно находит",
              str(denied.get("found")))
        query_fp = fc.embedder.backend_fingerprint()
        check(query_fp.startswith("onnx|"), "отпечаток запроса — onnx-путь",
              query_fp)
        compute.parity_record(fc.control.conn, model=cfg.embedding.model,
                              a_backend=query_fp, b_backend=fake,
                              min_cosine=0.9995, texts=4)
        allowed = fc.op_search("ищет документы по запросу поиск корпус", limit=5)
        limits2 = " ".join(str(x) for x in (allowed.get("limits") or []))
        check("паритет подтверждён" in limits2
              and "паритет бэкендов не подтверждён" not in limits2,
              "записанный паритет 0.9995 → вектор применён с примечанием",
              limits2[:200])
        compute.parity_record(fc.control.conn, model=cfg.embedding.model,
                              a_backend=query_fp, b_backend=fake,
                              min_cosine=0.997, texts=4)
        denied2 = fc.op_search("ищет документы по запросу поиск корпус", limit=5)
        limits3 = " ".join(str(x) for x in (denied2.get("limits") or []))
        check("ниже порога" in limits3,
              "запись ниже порога → снова отказ", limits3[:200])
        compute.parity_record(fc.control.conn, model=cfg.embedding.model,
                              a_backend=query_fp, b_backend=fake,
                              min_cosine=0.9995, texts=4)

        print()
        print("--- гейт индексации: новая ревизия при чужом бэкенде ---")
        compute.parity_record(fc.control.conn, model=cfg.embedding.model,
                              a_backend=query_fp, b_backend=fake,
                              min_cosine=0.5, texts=4)
        (corpus / "src" / "rank.py").write_text(
            "def rank_hits(items):\n    return sorted(items)\n\n"
            "def rank_extra(x):\n    return x\n", encoding="utf-8")
        idx2 = Indexer(cfg, mode="fast")
        try:
            rep2 = idx2.run(with_vectors=True)
        finally:
            idx2.close()
        notes2 = " ".join(str(x) for x in (rep2.notes or []))
        check(rep2.ok is True, "индексация не падает при отказе паритета", notes2[:120])
        check(("паритет бэкендов не подтверждён" in notes2 or "ниже порога" in notes2)
              and "новые векторы не создавались" in notes2,
              "чужой бэкенд без паритета: новые векторы не создаются, причина в notes",
              " | ".join(str(n) for n in (rep2.notes or []))[:600])
        compute.parity_record(fc.control.conn, model=cfg.embedding.model,
                              a_backend=query_fp, b_backend=fake,
                              min_cosine=0.9995, texts=4)
        (corpus / "src" / "rank.py").write_text(
            "def rank_hits(items):\n    return sorted(items)\n\n"
            "def rank_extra(x):\n    return x\n\n"
            "def rank_more(y):\n    return y\n", encoding="utf-8")
        idx3 = Indexer(cfg, mode="fast")
        try:
            rep3 = idx3.run(with_vectors=True)
        finally:
            idx3.close()
        notes3 = " ".join(str(x) for x in (rep3.notes or []))
        check("новые векторы не создавались" not in notes3,
              "с записанным паритетом новые векторы создаются", notes3[:200])
    finally:
        fc.close()
finally:
    for name, value in SAVED_ENV.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
    shutil.rmtree(TMP, ignore_errors=True)

print()
print(f"итог: пройдено {PASS}, провалено {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
