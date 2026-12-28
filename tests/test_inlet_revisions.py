"""Две ревизии входа и два замка записи (code-docs-split, срез 5).

Запуск: python tests/test_inlet_revisions.py

Что проверяется:
  1. Замки входов: у «кода» и «документов» свои файлы-замки; замок одного
     входа не блокирует другой; контекст `corpus_lock(inlets=...)` берёт оба
     в фиксированном порядке и при отказе второго снимает уже взятый.
  2. Полная индексация: `rev_history.inlet == "all"`, в `rev.json` — карта
     `inlets` (оба входа указывают на одну ревизию).
  3. Правка только документа: `inlet == "docs"`, `inlets.docs` уходит вперёд,
     `inlets.code` остаётся на прежней ревизии.
  4. Правка только кода: `inlet == "code"`, `inlets.code` уходит вперёд,
     `inlets.docs` остаётся на прежней; документы НЕ читаются заново
     (`_read_document` не вызван), документный слой и чанки документов
     перенесены из донора, код разобран заново.
  5. `reserve_rev` занимает разные номера двум последовательным вызовам, а
     `inlet_revs()` возвращает карту ревизий входов.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import indexer as indexer_mod  # noqa: E402
from ragraf import store, util  # noqa: E402
from ragraf.catalog import Catalog  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.revisions import ControlStore  # noqa: E402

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


def _write_config(root: pathlib.Path) -> pathlib.Path:
    cfg_path = root / "ragraf.yaml"
    cfg_path.write_text(
        "project: inlet_revisions\n"
        f"root: {util.to_posix(root)}\n"
        "\n"
        "languages:\n  - php\n  - markdown\n"
        "\n"
        'include:\n  - "**/*.php"\n  - "**/*.md"\n'
        "\n"
        'exclude:\n  - "**/.ragraf/**"\n'
        "\n"
        "db:\n  enabled: false\n"
        "\n"
        "index:\n"
        "  retain_revs: 3\n"
        "  batch_size: 2000\n"
        "  joern_enabled: false\n"
        "  reindex_after_changes: 3\n"
        "  full_reindex_after_changes: 7\n"
        "  reindex_interval_minutes: 30\n"
        "  auto_thresholds: false\n",
        encoding="utf-8",
        newline="\n",
    )
    return cfg_path


def _run_index(cfg, mode: str):
    """Прогон индексатора со счётчиками разбора кода и документов."""
    code_calls: list[str] = []
    doc_calls: list[str] = []
    orig_extract = indexer_mod.MultiExtractor.extract
    orig_read = Indexer._read_document

    def spy_extract(self, path, data):
        code_calls.append(str(path))
        return orig_extract(self, path, data)

    def spy_read(self, rel, abs_path, sha256):
        doc_calls.append(str(rel))
        return orig_read(self, rel, abs_path, sha256)

    indexer_mod.MultiExtractor.extract = spy_extract  # type: ignore[assignment]
    Indexer._read_document = spy_read  # type: ignore[assignment]
    try:
        idx = Indexer(cfg, mode=mode)
        try:
            report = idx.run(with_vectors=False)
        finally:
            idx.close()
    finally:
        indexer_mod.MultiExtractor.extract = orig_extract  # type: ignore[assignment]
        Indexer._read_document = orig_read  # type: ignore[assignment]
    return report, code_calls, doc_calls


def _rev_history_inlet(cfg, rev: str) -> str:
    conn = store.connect(cfg.control_db, readonly=True)
    try:
        row = conn.execute("SELECT inlet FROM rev_history WHERE rev_id = ?", (rev,)).fetchone()
        return str(row["inlet"]) if row is not None else "<нет>"
    finally:
        conn.close()


def _doc_counts(cfg, rev: str) -> dict:
    lv = store.connect(cfg.lexvec_db, readonly=True)
    queries = {
        "document": "SELECT COUNT(*) FROM document WHERE rev_id = ?",
        "document_node": "SELECT COUNT(*) FROM document_node WHERE rev_id = ?",
        "document_chunk": "SELECT COUNT(*) FROM document_chunk WHERE rev_id = ?",
        "chart_chunks": "SELECT COUNT(*) FROM chunk_map WHERE rev_id = ? AND path LIKE 'docs/%'",
    }
    try:
        return {name: lv.execute(sql, (rev,)).fetchone()[0] for name, sql in queries.items()}
    finally:
        lv.close()


def _doc_text(cfg, rev: str) -> str:
    lv = store.connect(cfg.lexvec_db, readonly=True)
    try:
        rows = lv.execute("SELECT text FROM document_chunk WHERE rev_id = ?", (rev,)).fetchall()
        return "\n".join(str(r["text"]) for r in rows)
    finally:
        lv.close()


def _code_nodes(cfg, rev: str) -> int:
    conn = store.connect(cfg.graph_db, readonly=True)
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM node WHERE rev_id = ? AND path LIKE 'src/%'", (rev,)
        ).fetchone()
        return int(row[0]) if row else 0
    finally:
        conn.close()


def _rev_doc(cfg) -> dict:
    return json.loads(cfg.rev_file.read_text(encoding="utf-8"))


def main() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_inlet_revs_"))
    state = tmp / "state"
    state.mkdir()
    (state / "catalog.json").write_text(json.dumps({"version": 1, "entries": {}}), encoding="utf-8")
    old_state = os.environ.get("RAGRAF_CATALOG_DIR")
    os.environ["RAGRAF_CATALOG_DIR"] = str(state)
    try:
        print("\n=== 1. Замки входов ===")
        catalog = Catalog()
        p_code = catalog.corpus_lock_path("corp", "code")
        p_docs = catalog.corpus_lock_path("corp", "docs")
        p_plain = catalog.corpus_lock_path("corp")
        check(
            p_code.name == "corp.code.lock" and p_docs.name == "corp.docs.lock",
            "у входов свои файлы-замки",
            f"{p_code.name}, {p_docs.name}",
        )
        check(p_plain.name == "corp.lock", "без входа — прежний общий замок", p_plain.name)
        got_docs = catalog.acquire_corpus_lock("corp", timeout_sec=0.5, poll=0.05, inlet="docs")
        check(got_docs, "замок входа docs взят")
        got_code = catalog.acquire_corpus_lock("corp", timeout_sec=0.5, poll=0.05, inlet="code")
        check(got_code, "замок входа docs не блокирует вход code")
        other = Catalog()
        blocked = other.acquire_corpus_lock("corp", timeout_sec=0.2, poll=0.05, inlet="docs")
        check(not blocked, "чужой захват того же входа docs подождал и не прошёл")
        info = other.corpus_lock_info("corp", inlet="docs")
        check(
            info.get("inlet") == "docs" and info.get("pid") == os.getpid(),
            "corpus_lock_info называет вход и pid держателя",
            str(info),
        )
        catalog.release_corpus_lock("corp", inlet="docs")
        catalog.release_corpus_lock("corp", inlet="code")
        check(not p_docs.exists() and not p_code.exists(), "свои замки входов сняты")

        with Catalog().corpus_lock("corp", inlets=("code", "docs")) as got:
            check(got, "контекст берёт оба замка входов")
            check(
                p_code.exists() and p_docs.exists(), "оба файла-замка существуют внутри контекста"
            )
        check(not p_code.exists() and not p_docs.exists(), "контекст снял оба замка на выходе")

        holder = Catalog()
        check(
            holder.acquire_corpus_lock("corp", timeout_sec=0.5, poll=0.05, inlet="docs"),
            "держим замок docs для проверки частичного отказа",
        )
        with Catalog().corpus_lock(
            "corp", timeout_sec=0.2, poll=0.05, inlets=("code", "docs")
        ) as got:
            check(not got, "занятый docs не пускает контекст обоих входов")
        check(not p_code.exists(), "уже взятый code снят при отказе на docs (не остался висеть)")
        check(p_docs.exists(), "замок docs остался у своего держателя")
        holder.release_corpus_lock("corp", inlet="docs")

        print("\n=== 2. Полная сборка: ревизия обоих входов ===")
        root = tmp / "proj"
        (root / "src").mkdir(parents=True)
        (root / "docs").mkdir(parents=True)
        (root / "src" / "a.php").write_text(
            "<?php\nfunction t_a(): int { return 1; }\n", encoding="utf-8", newline="\n"
        )
        (root / "src" / "b.php").write_text(
            "<?php\nfunction t_b(): int { return 2; }\n", encoding="utf-8", newline="\n"
        )
        (root / "docs" / "guide.md").write_text(
            "# Guide\n\nПервая версия.\n", encoding="utf-8", newline="\n"
        )
        cfg = load_config(_write_config(root))
        rep1, code1, docs1 = _run_index(cfg, "full")
        check(rep1.ok, "полная индексация прошла", str(rep1.notes))
        rev1 = rep1.rev_id
        check(
            bool(code1) and bool(docs1),
            "полная сборка разобрала и код, и документы",
            f"code={code1} docs={docs1}",
        )
        check(
            _rev_history_inlet(cfg, rev1) == "all",
            "rev_history.inlet полной сборки = all",
            _rev_history_inlet(cfg, rev1),
        )
        rd1 = _rev_doc(cfg)
        check(
            rd1.get("inlets") == {"code": rev1, "docs": rev1},
            "rev.json: inlets оба входа на rev1",
            str(rd1.get("inlets")),
        )
        check(
            rd1.get("rev_id") == rev1
            and "capability" in rd1
            and "cpg" in rd1
            and "extractor_versions" in rd1,
            "прежние ключи паспорта сохранены",
        )
        d1 = _doc_counts(cfg, rev1)
        check(d1["document"] == 1 and d1["document_chunk"] > 0, "документный слой записан", str(d1))
        nodes1 = _code_nodes(cfg, rev1)
        check(nodes1 > 0, "узлы кода записаны", str(nodes1))
        check("Первая версия" in _doc_text(cfg, rev1), "текст документа в слое")

        print("\n=== 3. Правка только документа: inlet = docs ===")
        (root / "docs" / "guide.md").write_text(
            "# Guide\n\nВторая версия.\n", encoding="utf-8", newline="\n"
        )
        rep2, code2, docs2 = _run_index(cfg, "fast")
        check(rep2.ok, "doc-only пересборка прошла", str(rep2.notes))
        check(not code2, "экстрактор кода не вызывался", str(code2))
        check(bool(docs2), "документ прочитан заново (_read_document вызван)", str(docs2))
        rev2 = rep2.rev_id
        check(
            _rev_history_inlet(cfg, rev2) == "docs",
            "rev_history.inlet = docs",
            _rev_history_inlet(cfg, rev2),
        )
        rd2 = _rev_doc(cfg)
        check(
            rd2.get("inlets") == {"code": rev1, "docs": rev2},
            "inlets: docs ушёл вперёд, code остался на rev1",
            str(rd2.get("inlets")),
        )
        check("Вторая версия" in _doc_text(cfg, rev2), "документ обновлён")

        print("\n=== 4. Правка только кода: inlet = code, документы перенесены ===")
        (root / "src" / "a.php").write_text(
            "<?php\nfunction t_a(): int { return 7; }\nfunction t_c(): int { return 3; }\n",
            encoding="utf-8",
            newline="\n",
        )
        rep3, code3, docs3 = _run_index(cfg, "fast")
        check(rep3.ok, "пересборка после правки кода прошла", str(rep3.notes))
        rev3 = rep3.rev_id
        check(
            any("a.php" in c for c in code3), "код разобран заново (экстрактор вызван)", str(code3)
        )
        check(not docs3, "документы НЕ читались заново (_read_document не вызван)", str(docs3))
        check(
            _rev_history_inlet(cfg, rev3) == "code",
            "rev_history.inlet = code",
            _rev_history_inlet(cfg, rev3),
        )
        rd3 = _rev_doc(cfg)
        check(
            rd3.get("inlets") == {"code": rev3, "docs": rev2},
            "inlets: code ушёл вперёд, docs остался на rev2",
            str(rd3.get("inlets")),
        )
        check(
            any("документы" in n and "не менялся" in n for n in rep3.notes),
            "заметка прогона называет перенос документов",
            " | ".join(rep3.notes[:4]),
        )
        d2 = _doc_counts(cfg, rev2)
        d3 = _doc_counts(cfg, rev3)
        check(d3 == d2, "документный слой и чанки документов перенесены из донора", f"{d2} / {d3}")
        check("Вторая версия" in _doc_text(cfg, rev3), "текст документа сохранён в новой ревизии")
        check(
            _code_nodes(cfg, rev3) >= nodes1,
            "код пересобран: узлы на месте",
            f"{nodes1} -> {_code_nodes(cfg, rev3)}",
        )
        g_conn = store.connect(cfg.graph_db, readonly=True)
        try:
            row = g_conn.execute(
                "SELECT COUNT(*) FROM file WHERE rev_id = ? AND path LIKE 'docs/%'", (rev3,)
            ).fetchone()
            docs_files = int(row[0]) if row else 0
        finally:
            g_conn.close()
        check(docs_files == 1, "строка file документа перенесена в новую ревизию", str(docs_files))

        print("\n=== 5. reserve_rev и inlet_revs ===")
        ctl = ControlStore(cfg)
        try:
            ra = ctl.reserve_rev(rev3, "probe")
            rb = ctl.reserve_rev(rev3, "probe")
            check(ra != rb, "два резерва дают разные номера ревизий", f"{ra} / {rb}")
            check(
                ctl.inlet_revs() == {"code": rev3, "docs": rev2},
                "inlet_revs называет ревизии входов",
                str(ctl.inlet_revs()),
            )
            conn = store.connect(cfg.control_db, readonly=True)
            try:
                states = {
                    str(r["rev_id"]): str(r["state"])
                    for r in conn.execute(
                        "SELECT rev_id, state FROM rev_history WHERE rev_id IN (?, ?)", (ra, rb)
                    )
                }
            finally:
                conn.close()
            check(
                states.get(ra) == "building" and states.get(rb) == "building",
                "резерв пишет строки building",
                str(states),
            )
        finally:
            ctl.close()

        print("\n=== 6. Длинная стадия: _progress обновляет признаки живости ===")
        ctl = ControlStore(cfg)
        try:
            rb2 = ctl.reserve_rev(rev3, "probe-beat")
        finally:
            ctl.close()
        conn = store.connect(cfg.control_db)
        try:
            conn.execute(
                "UPDATE rev_history SET heartbeat_at = ? WHERE rev_id = ?",
                ("2000-01-01T00:00:00+00:00", rb2),
            )
            conn.commit()
        finally:
            conn.close()
        beats: list[int] = []
        idx = Indexer(cfg, mode="fast", heartbeat=lambda: beats.append(1))
        try:
            idx._progress_rev = rb2
            idx._last_beat = 0.0
            idx._progress("cpg", 0, 0, note="проба: слияние связей")
        finally:
            idx.close()
        conn = store.connect(cfg.control_db, readonly=True)
        try:
            hb = conn.execute(
                "SELECT heartbeat_at FROM rev_history WHERE rev_id = ?", (rb2,)
            ).fetchone()
        finally:
            conn.close()
        check(bool(beats), "_progress обновил признак живости замка (beat вызван)")
        check(
            hb is not None and str(hb["heartbeat_at"]) != "2000-01-01T00:00:00+00:00",
            "_progress обновил heartbeat_at живой ревизии",
            str(hb["heartbeat_at"] if hb is not None else ""),
        )
    finally:
        if old_state is None:
            os.environ.pop("RAGRAF_CATALOG_DIR", None)
        else:
            os.environ["RAGRAF_CATALOG_DIR"] = old_state
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
