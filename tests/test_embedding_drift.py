"""Дрейф индекса и сборки эмбеддера: проба косинуса, паспорт сборки.

Проверяется поведение, а не наличие полей:

  1. cosine: совпадение = 1.0, ортогональные = 0.0, разная длина и нули — 0.0.
  2. artifact_sha256: детерминирован и меняется от байта файла; модели нет — "".
  3. fingerprint: модель, model_version, SHA-256, pooling, окно, backend.
  4. probe: тот же текст → косинус 1.0, вердикт ok.
  5. Приманка: сохранённый вектор другой сборки → min_cosine ниже порога → drift.
  6. Приманка: иная размерность сохранённого вектора → косинус 0 → drift.
  7. Пустая выборка → empty с причиной; отказ модели → unavailable с причиной.
  8. Детерминированность выборки: (sample, seed) → те же chunk_id; иной seed
     даёт другую выборку; sample больше числа чанков — вся выборка.
  9. Текст пробы: `vec_embed_text` приоритетнее `chunk_text`; у прежнего
     индекса без таблицы — fallback chunk_text и это видно в key_sources.
 10. save/read meta: паспорт и вердикт переживают запись; битый JSON — {}.
"""

from __future__ import annotations

import pathlib
import sqlite3
import struct
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from ragraf import embeddrift as ed  # noqa: E402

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


SCHEMA = """
CREATE TABLE vec_meta (rev_id TEXT, chunk_id TEXT, model TEXT, model_version TEXT,
                       chunk_sha256 TEXT, text_hash TEXT);
CREATE TABLE chunk_text (rev_id TEXT, chunk_id TEXT, path TEXT, text TEXT);
CREATE TABLE chunk_map (rev_id TEXT, chunk_id TEXT, source_kind TEXT);
CREATE TABLE vec_embed_text (chunk_id TEXT PRIMARY KEY, text TEXT NOT NULL);
CREATE TABLE vec_chunk (chunk_id TEXT PRIMARY KEY, rev_id TEXT, embedding BLOB);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def blob(vec: list[float]) -> bytes:
    return struct.pack(f"<{len(vec)}f", *vec)


def new_conn(with_embed_text: bool = True) -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    ddl = SCHEMA
    if not with_embed_text:
        ddl = ddl.replace(
            "CREATE TABLE vec_embed_text (chunk_id TEXT PRIMARY KEY, text TEXT NOT NULL);", ""
        )
    conn.executescript(ddl)
    return conn


def add_chunk(
    conn: sqlite3.Connection,
    cid: str,
    text: str,
    vec: list[float],
    rev: str = "rev-1",
    model: str = "m1",
    key_text: str | None = None,
    path: str = "a.md",
    kind: str = "doc",
) -> None:
    conn.execute(
        "INSERT INTO vec_meta VALUES (?,?,?,?,?,?)", (rev, cid, model, None, cid, f"hash-{cid}")
    )
    conn.execute("INSERT INTO chunk_text VALUES (?,?,?,?)", (rev, cid, path, text))
    conn.execute("INSERT INTO chunk_map VALUES (?,?,?)", (rev, cid, kind))
    if key_text is not None:
        conn.execute("INSERT OR REPLACE INTO vec_embed_text VALUES (?,?)", (cid, key_text))
    conn.execute("INSERT INTO vec_chunk VALUES (?,?,?)", (cid, rev, blob(vec)))


class FakeEmbedder:
    """Эмбеддер-заглушка: заранее заданные векторы по тексту."""

    def __init__(
        self, mapping: dict[str, list[float]] | None = None, fail: Exception | None = None
    ):
        self.mapping = mapping or {}
        self.fail = fail
        self.calls = 0

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        if self.fail is not None:
            raise self.fail
        return [self.mapping.get(t, [0.0, 0.0]) for t in texts]

    def compute_status(self):
        class _S:
            backend = "fake-cpu"

        return _S()


def test_cosine() -> None:
    check(abs(ed.cosine([1.0, 0.0], [1.0, 0.0]) - 1.0) < 1e-9, "совпадение — косинус 1.0")
    check(abs(ed.cosine([1.0, 0.0], [0.0, 1.0])) < 1e-9, "ортогональные — 0.0")
    check(ed.cosine([1.0, 0.0], [1.0]) == 0.0, "приманка: разная длина — 0.0, не исключение")
    check(ed.cosine([0.0, 0.0], [1.0, 2.0]) == 0.0, "приманка: нулевой вектор — 0.0")
    check(ed.cosine([], []) == 0.0 and ed.cosine(None, [1.0]) == 0.0, "пустые/None — 0.0")


def test_artifact_sha() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        cache = pathlib.Path(tmp)
        model = cache / "models--q--mini-onnx"
        (model / "snapshots" / "abc").mkdir(parents=True)
        f = model / "snapshots" / "abc" / "model.onnx"
        f.write_bytes(b"weights-v1")
        first = ed.artifact_sha256(cache, "q/mini-onnx")
        second = ed.artifact_sha256(cache, "q/mini-onnx")
        check(
            len(first) == 64 and first == second,
            "SHA-256 детерминирован",
            f"{first[:12]} {second[:12]}",
        )
        f.write_bytes(b"weights-v2")
        ed._ARTIFACT_CACHE.clear()
        changed = ed.artifact_sha256(cache, "q/mini-onnx")
        check(bool(changed) and changed != first, "приманка: байт файла изменился — SHA другой")
        check(
            ed.artifact_sha256(cache, "нет-такой") == "",
            "модели нет в кэше — пусто, а не выдуманный хэш",
        )
        check(ed.artifact_sha256(None, "q/mini-onnx") == "", "без каталога кэша — пусто")


def test_fingerprint() -> None:
    class Cfg:
        class embedding:
            model = "q/mini-onnx"
            dim = 384

    with tempfile.TemporaryDirectory() as tmp:
        cache = pathlib.Path(tmp)
        model = cache / "models--q--mini-onnx"
        (model / "snapshots" / "abc").mkdir(parents=True)
        (model / "snapshots" / "abc" / "model.onnx").write_bytes(b"w")

        class Emb:
            cache_dir = cache

            def compute_status(self):
                class _S:
                    backend = "onnx-cpu"

                return _S()

        fp = ed.fingerprint(Cfg, Emb())
        check(
            fp["model"] == "q/mini-onnx" and fp["dim"] == 384,
            "модель и размерность в паспорте",
            str(fp),
        )
        check(
            len(fp["artifact_sha256"]) == 64
            and fp["artifact_found"]
            and fp["model_version"] == fp["artifact_sha256"][:16],
            "SHA-256 артефакта и короткая model_version",
            str(fp),
        )
        check(
            fp["pooling"] == "mean"
            and fp["window_chars"] == 4000
            and fp["backend"] == "onnx-cpu"
            and fp["role_prefixes"] is False,
            "pooling, окно, backend, роль-метки названы",
            str(fp),
        )
        check(
            ed.fingerprint(Cfg)["artifact_found"] is False,
            "без эмбеддера паспорт строится, артефакт не найден",
        )


def test_probe_ok_and_drift() -> None:
    conn = new_conn()
    v = [1.0, 0.0, 0.0]
    add_chunk(conn, "c1", "документ один", v, key_text="документ один")
    add_chunk(conn, "c2", "документ два", v, key_text="документ два")
    add_chunk(conn, "c3", "документ три", v, key_text="документ три")
    emb = FakeEmbedder({"документ один": v, "документ два": v, "документ три": v})
    res = ed.probe(conn, emb, "rev-1", "m1", sample=3)
    check(
        res["verdict"] == "ok"
        and res["min_cosine"] == 1.0
        and res["mean_cosine"] == 1.0
        and res["sampled"] == 3,
        "тот же текст — косинус 1.0, вердикт ok",
        str(res),
    )
    check(
        res["key_sources"]["vec_embed_text"] == 3,
        "текст пробы взят из vec_embed_text",
        str(res["key_sources"]),
    )

    # Приманка: один сохранённый вектор — из другой сборки (косинус 0).
    conn2 = new_conn()
    add_chunk(conn2, "c1", "t1", v, key_text="t1")
    add_chunk(conn2, "c2", "t2", [0.0, 1.0, 0.0], key_text="t2")
    emb2 = FakeEmbedder({"t1": v, "t2": v})
    res2 = ed.probe(conn2, emb2, "rev-1", "m1", sample=2)
    check(
        res2["verdict"] == "drift"
        and res2["min_cosine"] < 0.999
        and "переиндексация" in str(res2.get("reason")),
        "приманка: чужой вектор — drift и причина с переиндексацией",
        str(res2),
    )


def test_dimension_mismatch_trap() -> None:
    conn = new_conn()
    add_chunk(conn, "c1", "t", [0.5, 0.5], key_text="t")  # dim 2
    emb = FakeEmbedder({"t": [1.0, 0.0, 0.0]})  # dim 3
    res = ed.probe(conn, emb, "rev-1", "m1", sample=1)
    check(
        res["verdict"] == "drift" and res["min_cosine"] == 0.0,
        "приманка: иная размерность — косинус 0 и drift",
        str(res),
    )
    check(
        res["items"] and res["items"][0]["dim_stored"] == 2 and res["items"][0]["dim_fresh"] == 3,
        "размерности названы в строке пробы",
        str(res["items"]),
    )


def test_empty_and_unavailable() -> None:
    conn = new_conn()
    res = ed.probe(conn, FakeEmbedder(), "rev-1", "m1", sample=5)
    check(
        res["verdict"] == "empty" and res["sampled"] == 0 and bool(res.get("reason")),
        "пустая выборка — empty с причиной",
        str(res),
    )
    add_chunk(conn, "c1", "t", [1.0, 0.0], key_text="t")
    res_bad = ed.probe(
        conn, FakeEmbedder(fail=RuntimeError("модель недоступна")), "rev-1", "m1", sample=1
    )
    check(
        res_bad["verdict"] == "unavailable" and "модель" in str(res_bad.get("reason")),
        "отказ модели — unavailable с причиной",
        str(res_bad),
    )
    res_none = ed.probe(conn, None, "rev-1", "m1", sample=1)
    check(
        res_none["verdict"] == "unavailable",
        "эмбеддера нет — unavailable, не исключение",
        str(res_none),
    )
    # Чужая ревизия не смешивается со своей.
    res_other_rev = ed.probe(conn, FakeEmbedder({"t": [1.0, 0.0]}), "rev-2", "m1", sample=1)
    check(
        res_other_rev["verdict"] == "empty",
        "приманка: чужая ревизия — empty, вектор своей не подставлен",
    )


def test_deterministic_sampling() -> None:
    conn = new_conn()
    for i in range(30):
        add_chunk(conn, f"c{i:02d}", f"t{i}", [1.0, 0.0], key_text=f"t{i}")
    a = ed.sample_chunks(conn, "rev-1", "m1", 5, seed=7)
    b = ed.sample_chunks(conn, "rev-1", "m1", 5, seed=7)
    c = ed.sample_chunks(conn, "rev-1", "m1", 5, seed=8)

    def ids(rows):
        return [r["chunk_id"] for r in rows]

    check(
        ids(a) == ids(b) and len(ids(a)) == 5,
        "тот же (sample, seed) — те же chunk_id",
        f"{ids(a)} / {ids(b)}",
    )
    check(ids(a) != ids(c), "другой seed — другая выборка", f"{ids(a)} / {ids(c)}")
    big = ed.sample_chunks(conn, "rev-1", "m1", 999, seed=0)
    check(len(big) == 30, "sample больше числа чанков — вся выборка", f"{len(big)}")
    zero = ed.sample_chunks(conn, "rev-1", "m1", 0, seed=0)
    check(
        len(zero) == 30 or len(zero) == ed.SAMPLE_DEFAULT,
        "sample=0 — умолчание, а не пустая выборка",
        f"{len(zero)}",
    )


def test_embed_text_fallback() -> None:
    conn = new_conn()
    add_chunk(conn, "c1", "тело чанка", [1.0, 0.0], key_text="смысловой ключ")
    text, source = ed.embedded_text(conn, "c1", "тело чанка")
    check(
        text == "смысловой ключ" and source == "vec_embed_text",
        "vec_embed_text приоритетнее chunk_text",
        f"{text!r} {source}",
    )
    legacy = new_conn(with_embed_text=False)
    add_chunk(legacy, "c1", "тело чанка", [1.0, 0.0])
    text2, source2 = ed.embedded_text(legacy, "c1", "тело чанка")
    check(
        text2 == "тело чанка" and source2 == "chunk_text",
        "прежний индекс без таблицы — fallback chunk_text",
        f"{text2!r} {source2}",
    )


def test_legacy_symbol_trap() -> None:
    # Приманка старого индекса: у символа нет vec_embed_text, а в chunk_text
    # лежит тело; проба не должна объявлять ложный дрейф по подменённому тексту.
    legacy = new_conn(with_embed_text=False)
    v = [1.0, 0.0]
    add_chunk(legacy, "s1", "тело функции", v, kind="symbol")
    add_chunk(legacy, "d1", "текст документа", v, kind="doc")
    emb = FakeEmbedder({"текст документа": v, "тело функции": [0.0, 1.0]})
    res = ed.probe(legacy, emb, "rev-1", "m1", sample=10)
    check(
        res["skipped_no_key"] == 1 and res["probed"] == 1 and res["sampled"] == 2,
        "символ без vec_embed_text пропущен, документ пробит",
        str({k: res.get(k) for k in ("skipped_no_key", "probed", "sampled", "verdict")}),
    )
    check(
        res["verdict"] == "ok" and res["min_cosine"] == 1.0,
        "ложного дрейфа по телу символа нет",
        str(res),
    )
    only_symbol = new_conn(with_embed_text=False)
    add_chunk(only_symbol, "s1", "тело", v, kind="symbol")
    res2 = ed.probe(only_symbol, FakeEmbedder({}), "rev-1", "m1", sample=5)
    check(
        res2["verdict"] == "empty" and "vec_embed_text" in str(res2.get("reason")),
        "только символы без ключа — empty с причиной про переиндексацию",
        str(res2),
    )


def test_meta_roundtrip() -> None:
    conn = new_conn()
    ed.save_manifest(conn, {"model": "m1", "artifact_sha256": "x"})
    ed.save_probe(conn, {"verdict": "ok", "rev": "rev-1"}, FakeEmbedder())
    got_manifest = ed.read_meta(conn, ed.MANIFEST_KEY)
    got_probe = ed.read_meta(conn, ed.PROBE_KEY)
    check(
        got_manifest.get("model") == "m1"
        and got_probe.get("verdict") == "ok"
        and got_probe.get("backend") == "fake-cpu",
        "паспорт и вердикт пережили запись",
        f"{got_manifest} {got_probe}",
    )
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('bad','{oops')")
    check(
        ed.read_meta(conn, "bad") == {} and ed.read_meta(conn, "нет") == {},
        "битая запись и отсутствие ключа — пустой словарь",
    )


def main() -> int:
    print("=" * 70)
    print("ДРЕЙФ ИНДЕКСА И СБОРКИ ЭМБЕДДЕРА: ПРОБА КОСИНУСА И ПАСПОРТ СБОРКИ")
    print("=" * 70)
    for fn in (
        test_cosine,
        test_artifact_sha,
        test_fingerprint,
        test_probe_ok_and_drift,
        test_dimension_mismatch_trap,
        test_empty_and_unavailable,
        test_deterministic_sampling,
        test_embed_text_fallback,
        test_legacy_symbol_trap,
        test_meta_roundtrip,
    ):
        fn()
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
