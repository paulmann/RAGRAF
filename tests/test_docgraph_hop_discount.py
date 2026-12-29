# -*- coding: utf-8 -*-
"""neighbor-hop-discount: дисконт веса за хоп и порог доказательства пассажа.

Проверяется то, чего чтением кода не подтвердить:

  1. Сосед входит с весом отношения × 0.85**step: hop 1 — 0.85, hop 2 —
     0.7225, hop 3 — 0.614125; исходный вес и дисконт названы полями
     relation_weight и hop_discount.
  2. Сосед входит, только если его собственный пассаж (document_chunk.text
     отношения) называет его имя: текст без имени (синоним другим словом) —
     отказ rejected_no_evidence, сосед не входит.
  3. Сосед без доказательства не раскрывается: то, на что он ссылается, по
     этому пути тоже не входит (даже если его собственный пассаж хорош).
  4. Нет строки document_chunk (и даже нет таблицы) — отказ с причиной, а не
     исключение.
  5. Имя с ё/е и словоформой в пассаже принимается (основа первых пяти букв,
     как в evidence.coverage), короткое имя («API») — по точному вхождению.
  6. Отказ по адресу остаётся отдельным счётчиком rejected_no_citation и не
     смешивается с отказом по доказательству.
  7. Обход детерминирован: два вызова дают одинаковые списки.

Песочница: свой каталог состояния, корпус в %TEMP%, поддельный транспорт не
нужен — отношения ставятся прямо в слой. Живое состояние не трогается.
"""

from __future__ import annotations

import base64
import os
import secrets
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src"

PASS = 0
FAIL = 0

LONG = ("Абзац документа о выкладке, индексации и проверках. " * 5).strip()
DOC = f"""# Руководство по выкладке

Метка документа: MARKER-ALPHA. {LONG}

## Раздел первый

{LONG} RAGRAF хранит факты и адреса.
"""

MODULE = '''"""Пробный модуль корпуса."""


def probe_ops(value: int) -> int:
    return value * 3
'''

#: Пассажи и сущности пробы. Имена нарочно с дефисом и разного регистра:
#: точное сравнение в нижнем регистре берёт «Бета-Хранилище», основа —
#: «ёмкости бака» для «Ёмкость-Бак», а «API» короче четырёх букв и идёт по
#: точному вхождению.
CHUNKS = {
    "probe-c1": (1, 2, "Альфа-Сервис строит связь с Бета-Хранилище в этом пассаже."),
    "probe-c2": (3, 4, "Бета-Хранилище связано с Гамма-Доставка здесь."),
    "probe-c3": (5, 6, "Гамма-Доставка ведёт к Дельта-Индексация тут."),
    "probe-c4": (7, 8, "Совсем другой текст без нужного имени про ёмкость."),
    "probe-c5": (9, 10, "Эхо-Служба и Фокстрот-Сервис упомянуты вместе."),
    "probe-c6": (11, 12, "ёмкости бака указаны здесь."),
    "probe-c7": (13, 14, "API используется здесь."),
    "probe-c8": (15, 16, "Каппа-Сервис появляется в пассаже."),
}
ENTITIES = {
    "ea": "Альфа-Сервис",
    "eb": "Бета-Хранилище",
    "ec": "Гамма-Доставка",
    "ed": "Дельта-Индексация",
    "ee": "Эхо-Служба",
    "ef": "Фокстрот-Сервис",
    "eg": "Ёмкость-Бак",
    "eh": "API",
    "ei": "Йота-Модуль",
    "ej": "Проба-Без-Адреса",
    "ek": "Каппа-Сервис",
}
#: (rel_id, src, dst, chunk_id, path, start_line, end_line, weight, kind)
RELATIONS = [
    ("r-ab", "ea", "eb", "probe-c1", "docs/guide.md", 1, 2, 1.0, "mentions"),
    ("r-bc", "eb", "ec", "probe-c2", "docs/guide.md", 3, 4, 1.0, "mentions"),
    ("r-cd", "ec", "ed", "probe-c3", "docs/guide.md", 5, 6, 1.0, "mentions"),
    ("r-ae", "ea", "ee", "probe-c4", "docs/guide.md", 7, 8, 2.0, "mentions"),
    ("r-ef", "ee", "ef", "probe-c5", "docs/guide.md", 9, 10, 1.0, "mentions"),
    ("r-bg", "eb", "eg", "probe-c6", "docs/guide.md", 11, 12, 1.0, "mentions"),
    ("r-bh", "eb", "eh", "probe-c7", "docs/guide.md", 13, 14, 1.0, "mentions"),
    ("r-bk", "eb", "ek", "probe-c8", "docs/guide.md", 15, 16, 2.0, "mentions"),
    ("r-ai", "ea", "ei", "probe-missing", "docs/guide.md", 17, 18, 1.0, "mentions"),
    ("r-aj", "ea", "ej", "probe-c1", "", 0, 0, 1.0, "mentions"),
]


def check(condition: bool, title: str, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [OK ] {title}")
    else:
        FAIL += 1
        print(f"  [FAIL] {title}" + (f"\n      {detail}" if detail else ""))


def fill_layer(conn: sqlite3.Connection, rev: str) -> None:
    for chunk_id, (start, end, text) in CHUNKS.items():
        conn.execute(
            "INSERT OR REPLACE INTO document_chunk(rev_id, chunk_id, doc_id, path, "
            "locator, kind, text, tokens, extraction_status) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (rev, chunk_id, "doc-probe", "docs/guide.md",
             f"docs/guide.md:{start}-{end}", "text", text, len(text.split()), "ok"))
    for eid, name in ENTITIES.items():
        conn.execute(
            "INSERT OR REPLACE INTO entity(rev_id, entity_id, name, norm_name, kind, "
            "mentions, first_path, first_line) VALUES(?,?,?,?,?,?,?,?)",
            (rev, eid, name, name.casefold().replace("ё", "е"), "concept", 1,
             "docs/guide.md", 1))
    for rel_id, src, dst, chunk_id, path, start, end, weight, kind in RELATIONS:
        conn.execute(
            "INSERT OR REPLACE INTO entity_relation(rev_id, rel_id, src_entity_id, "
            "dst_entity_id, kind, quote_hash, chunk_id, path, start_line, end_line, "
            "weight) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (rev, rel_id, src, dst, kind, "probe", chunk_id, path, start, end, weight))
    conn.commit()


def by_name(payload: dict) -> dict[str, dict]:
    return {str(item.get("name")): item for item in payload.get("neighbors") or []}


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_docgraph_hop_discount_"))
    (tmp / "catalog").mkdir()
    os.environ["RAGRAF_CATALOG_DIR"] = str(tmp / "catalog")
    os.environ["RAGRAF_HOME"] = str(tmp / "home")
    os.environ["RAGRAF_CONFIG_DIR"] = str(tmp / "config")
    os.environ["RAGRAF_SECRETS_KEY"] = base64.b64encode(
        secrets.token_bytes(32)).decode("ascii")
    os.environ["RAGRAF_AGENT"] = "test-docgraph-hop-discount"

    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))

    from ragraf import docgraph as dg  # noqa: E402
    from ragraf import docgraph_ops as ops  # noqa: E402
    from ragraf.config import load as load_config  # noqa: E402
    from ragraf.indexer import Indexer  # noqa: E402
    from ragraf.init_corpus import create_config  # noqa: E402

    print("=" * 78)
    print("0. ПЕСОЧНИЦА: корпус, индекс, документные чанки")
    print("=" * 78)
    corpus = tmp / "corpus"
    (corpus / "docs").mkdir(parents=True)
    (corpus / "src").mkdir()
    (corpus / "docs" / "guide.md").write_text(DOC, encoding="utf-8", newline="\n")
    (corpus / "src" / "mod.py").write_text(MODULE, encoding="utf-8", newline="\n")
    for extra in ("alpha", "beta"):
        (corpus / "src" / f"{extra}.py").write_text(
            f'"""Модуль {extra}."""\n\n\ndef {extra}_value() -> int:\n    return 1\n',
            encoding="utf-8", newline="\n")
    (corpus / ".gitignore").write_text("probe\n", encoding="utf-8", newline="\n")
    cfg_path, _scan = create_config(corpus, project="hopprobe",
                                    config_path=corpus / "corpus.yaml")
    text = cfg_path.read_text(encoding="utf-8").replace(
        "joern_enabled: true", "joern_enabled: false")
    cfg_path.write_text(text, encoding="utf-8", newline="\n")
    cfg = load_config(cfg_path)

    indexer = Indexer(cfg, mode="fast")
    try:
        report = indexer.run(with_vectors=False)
    finally:
        indexer.close()
    rev = str(report.rev_id or "")
    check(bool(report.ok) and bool(rev), "индекс собран", f"ok={report.ok} rev={rev}")

    conn = sqlite3.connect(str(cfg.lexvec_db))
    conn.row_factory = sqlite3.Row
    try:
        dg.ensure_schema(conn)
        has_chunks = conn.execute(
            "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='document_chunk'"
        ).fetchone()[0]
        check(bool(has_chunks), "таблица document_chunk есть в песочнице", str(has_chunks))
        fill_layer(conn, rev)

        # ---------------- 1. Дисконт веса за хоп ----------------
        print()
        print("=" * 78)
        print("1. ВЕС СОСЕДА: 0.85 ЗА КАЖДЫЙ ХОП")
        print("=" * 78)
        one = ops.entity_neighbors(conn, rev, "Альфа-Сервис", depth=1, limit=50)
        two = ops.entity_neighbors(conn, rev, "Альфа-Сервис", depth=2, limit=50)
        three = ops.entity_neighbors(conn, rev, "Альфа-Сервис", depth=3, limit=50)
        n1, n2, n3 = by_name(one), by_name(two), by_name(three)
        check(ops.HOP_DISCOUNT == 0.85, "константа HOP_DISCOUNT = 0.85",
              str(ops.HOP_DISCOUNT))
        b = n1.get("Бета-Хранилище") or {}
        check(b.get("weight") == 0.85, "hop 1: вес 1.0 × 0.85 = 0.85", str(b.get("weight")))
        check(b.get("relation_weight") == 1.0, "hop 1: relation_weight = 1.0",
              str(b.get("relation_weight")))
        check(b.get("hop_discount") == 0.85, "hop 1: hop_discount = 0.85",
              str(b.get("hop_discount")))
        check(b.get("step") == 1, "hop 1: step = 1", str(b.get("step")))
        c = n2.get("Гамма-Доставка") or {}
        check(c.get("weight") == 0.7225, "hop 2: вес 1.0 × 0.85² = 0.7225",
              str(c.get("weight")))
        check(c.get("step") == 2, "hop 2: step = 2", str(c.get("step")))
        k = n2.get("Каппа-Сервис") or {}
        check(k.get("weight") == 1.445, "hop 2: вес 2.0 × 0.85² = 1.445",
              str(k.get("weight")))
        check(k.get("relation_weight") == 2.0, "hop 2: relation_weight = 2.0",
              str(k.get("relation_weight")))
        d = n3.get("Дельта-Индексация") or {}
        check(d.get("weight") == 0.614125, "hop 3: вес 1.0 × 0.85³ = 0.614125",
              str(d.get("weight")))
        check(d.get("step") == 3, "hop 3: step = 3", str(d.get("step")))
        check(bool(d.get("citations")), "у принятого соседа адрес на месте",
              str(d.get("citations"))[:120])

        # ---------------- 2. Порог доказательства пассажа ----------------
        print()
        print("=" * 78)
        print("2. СОСЕД БЕЗ ПАССАЖА С ЕГО ИМЕНЕМ НЕ ВХОДИТ")
        print("=" * 78)
        check("Эхо-Служба" not in n1,
              "текст без имени соседа (синоним другим словом) — сосед не вошёл",
              str(sorted(n1)))
        check(int(one.get("rejected_no_evidence") or 0) == 2,
              "rejected_no_evidence = 2 (нет имени в пассаже и нет пассажа)",
              str(one.get("rejected_no_evidence")))
        check("Йота-Модуль" not in n1,
              "нет строки document_chunk для chunk_id — сосед не вошёл",
              str(sorted(n1)))
        check("Фокстрот-Сервис" not in n3 and "Фокстрот-Сервис" not in n2,
              "то, на что ссылается отвергнутый сосед, не входит и на глубине 3",
              str(sorted(n3)))
        check("Проба-Без-Адреса" not in n1 and int(one.get("rejected_no_citation") or 0) == 1,
              "отказ по адресу — отдельный счётчик rejected_no_citation = 1",
              str(one.get("rejected_no_citation")))

        # ---------------- 3. ё/е, словоформа, короткое имя ----------------
        print()
        print("=" * 78)
        print("3. Ё/Е, СЛОВОФОРМА, КОРОТКОЕ ИМЯ")
        print("=" * 78)
        g = n2.get("Ёмкость-Бак") or {}
        check(bool(g), "«Ёмкость-Бак» найден по «ёмкости бака» (ё→е, основа слова)",
              str(sorted(n2)))
        h = n2.get("API") or {}
        check(bool(h), "короткое имя «API» — по точному вхождению", str(sorted(n2)))
        check(h.get("weight") == 0.7225, "у короткого имени тот же дисконт hop 2",
              str(h.get("weight")))

        # ---------------- 4. Детерминизм ----------------
        print()
        print("=" * 78)
        print("4. ДЕТЕРМИНИЗМ И ГРАНИЦЫ")
        print("=" * 78)
        again = ops.entity_neighbors(conn, rev, "Альфа-Сервис", depth=3, limit=50)
        check(again.get("neighbors") == three.get("neighbors"),
              "два вызова дают одинаковый список соседей",
              str(len(again.get("neighbors") or [])))
        check(len(n3) == 6, "на глубине 3: Бета, Гамма, Дельта, Ёмкость, API, Каппа",
              str(sorted(n3)))
    finally:
        conn.close()

    # ---------------- 5. Нет таблицы document_chunk — не исключение ----------------
    print()
    print("=" * 78)
    print("5. СЛОЙ БЕЗ ТАБЛИЦЫ ПАССАЖЕЙ: ОТКАЗ ПО ДОКАЗАТЕЛЬСТВУ, НЕ ИСКЛЮЧЕНИЕ")
    print("=" * 78)
    bare = sqlite3.connect(":memory:")
    bare.row_factory = sqlite3.Row
    try:
        dg.ensure_schema(bare)
        bare.execute(
            "INSERT INTO entity(rev_id, entity_id, name, norm_name, kind, mentions) "
            "VALUES(?,?,?,?,?,?)", ("r", "a", "Альфа-Сервис", "альфа-сервис", "concept", 1))
        bare.execute(
            "INSERT INTO entity(rev_id, entity_id, name, norm_name, kind, mentions) "
            "VALUES(?,?,?,?,?,?)", ("r", "b", "Бета-Хранилище", "бета-хранилище", "concept", 1))
        bare.execute(
            "INSERT INTO entity_relation(rev_id, rel_id, src_entity_id, dst_entity_id, "
            "kind, quote_hash, chunk_id, path, start_line, end_line, weight) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ("r", "rel", "a", "b", "mentions", "h", "c1", "docs/guide.md", 1, 2, 1.0))
        bare.commit()
        bare_payload = ops.entity_neighbors(bare, "r", "Альфа-Сервис", depth=1, limit=10)
        check(bare_payload.get("neighbors") == [] and
              int(bare_payload.get("rejected_no_evidence") or 0) == 1,
              "без таблицы document_chunk сосед отвергнут с причиной, не исключением",
              str(bare_payload)[:180])
    finally:
        bare.close()

    print()
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
