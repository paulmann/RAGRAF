"""Doc-only пересборка: код переносится из ревизии-донора без AST-разбора.

Запуск: python tests/test_doc_only_reuse.py

Что проверяется:
  1. Первая полная индексация временного корпуса (код + документ) проходит.
  2. После правки ТОЛЬКО документа следующая сборка не разбирает код:
     экстрактор кода не вызывается, в заметках прогона — перенос из донора.
  3. Граф кода (узлы, рёбра, файлы) и лексика кода в новой ревизии те же по
     числу, что в доноре; документ обновлён.
  4. После правки КОДА переноса нет: экстрактор вызван, разбор обычный.
  5. `_code_reuse_source`: правка документа → донор, правка кода → пусто.
"""

from __future__ import annotations

import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import indexer as indexer_mod  # noqa: E402
from ragraf import inlets as inlets_mod  # noqa: E402
from ragraf import store, util  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402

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
        "project: doc_only_reuse\n"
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
    """Прогон индексатора со счётчиком вызовов экстрактора кода."""
    calls: list[str] = []
    original = indexer_mod.MultiExtractor.extract

    def spy(self, path, data):
        calls.append(str(path))
        return original(self, path, data)

    indexer_mod.MultiExtractor.extract = spy  # type: ignore[assignment]
    try:
        idx = Indexer(cfg, mode=mode)
        try:
            report = idx.run(with_vectors=False)
        finally:
            idx.close()
    finally:
        indexer_mod.MultiExtractor.extract = original  # type: ignore[assignment]
    return report, calls


def _graph_counts(cfg, rev: str) -> dict:
    conn = store.connect(cfg.graph_db, readonly=True)
    queries = {
        "file": "SELECT COUNT(*) FROM file WHERE rev_id = ?",
        "node": "SELECT COUNT(*) FROM node WHERE rev_id = ?",
        "edge": "SELECT COUNT(*) FROM edge WHERE rev_id = ?",
        "code_nodes": "SELECT COUNT(*) FROM node WHERE rev_id = ? AND path LIKE 'src/%'",
        "code_paths": "SELECT COUNT(*) FROM file WHERE rev_id = ? AND path LIKE 'src/%'",
    }
    try:
        return {name: conn.execute(sql, (rev,)).fetchone()[0] for name, sql in queries.items()}
    finally:
        conn.close()


def _lex_counts(cfg, rev: str) -> dict:
    lv = store.connect(cfg.lexvec_db, readonly=True)
    queries = {
        "chunk_map": "SELECT COUNT(*) FROM chunk_map WHERE rev_id = ?",
        "ft_chunk": "SELECT COUNT(*) FROM ft_chunk WHERE rev_id = ?",
        "chunk_text": "SELECT COUNT(*) FROM chunk_text WHERE rev_id = ?",
        "vec_meta": "SELECT COUNT(*) FROM vec_meta WHERE rev_id = ?",
        "code_chunks": "SELECT COUNT(*) FROM chunk_map WHERE rev_id = ? AND path LIKE 'src/%'",
        "doc_chunks": "SELECT COUNT(*) FROM chunk_map WHERE rev_id = ? AND path LIKE 'docs/%'",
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


def main() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_doc_only_"))
    try:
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

        print("\n=== 1. Полная индексация ===")
        rep1, calls1 = _run_index(cfg, "full")
        check(rep1.ok, "полная индексация прошла", str(rep1.notes))
        check(
            any("a.php" in c for c in calls1),
            "код разобран обычным путём (экстрактор вызван)",
            str(calls1),
        )
        rev1 = rep1.rev_id
        g1 = _graph_counts(cfg, rev1)
        l1 = _lex_counts(cfg, rev1)
        check(g1["code_nodes"] > 0, "в графе есть узлы кода", str(g1))
        check(g1["code_paths"] == 2, "в файлах ревизии оба файла кода", str(g1))
        check(l1["code_chunks"] > 0, "в лексике есть чанки кода", str(l1))
        check("Первая версия" in _doc_text(cfg, rev1), "документ первой версии в слое")

        print("\n=== 2. Правка ТОЛЬКО документа ===")
        (root / "docs" / "guide.md").write_text(
            "# Guide\n\nВторая версия.\n", encoding="utf-8", newline="\n"
        )
        rep2, calls2 = _run_index(cfg, "fast")
        check(rep2.ok, "doc-only пересборка прошла", str(rep2.notes))
        check(not calls2, "экстрактор кода НЕ вызывался (AST по коду пропущен)", str(calls2))
        check(
            any("не менялся" in n for n in rep2.notes),
            "заметка прогона называет перенос из донора",
            " | ".join(rep2.notes[:4]),
        )
        rev2 = rep2.rev_id
        check(rev2 != rev1, "создана новая ревизия", f"{rev1} -> {rev2}")
        g2 = _graph_counts(cfg, rev2)
        l2 = _lex_counts(cfg, rev2)
        check(
            g2["node"] == g1["node"] and g2["edge"] == g1["edge"],
            "узлы и рёбра графа совпали с донором",
            f"{g1} / {g2}",
        )
        check(g2["code_nodes"] == g1["code_nodes"], "узлы кода перенесены", str(g2["code_nodes"]))
        check(
            g2["file"] == g1["file"], "файлов в ревизии столько же", f"{g1['file']} / {g2['file']}"
        )
        check(
            l2["code_chunks"] == l1["code_chunks"],
            "чанки кода перенесены",
            f"{l1['code_chunks']} / {l2['code_chunks']}",
        )
        check(
            l2["ft_chunk"] == l1["ft_chunk"] and l2["chunk_map"] == l1["chunk_map"],
            "лексика (ft_chunk, chunk_map) совпала по числу",
            f"{l1} / {l2}",
        )
        check("Вторая версия" in _doc_text(cfg, rev2), "документ второй версии в слое")
        check("Первая версия" not in _doc_text(cfg, rev2), "старый текст документа не остался")

        print("\n=== 3. Правка КОДА — переноса нет ===")
        (root / "src" / "a.php").write_text(
            "<?php\nfunction t_a(): int { return 7; }\nfunction t_c(): int { return 3; }\n",
            encoding="utf-8",
            newline="\n",
        )
        rep3, calls3 = _run_index(cfg, "fast")
        check(rep3.ok, "пересборка после правки кода прошла", str(rep3.notes))
        check(
            any("a.php" in c for c in calls3),
            "код разобран заново (экстрактор вызван)",
            str(calls3),
        )
        check(
            not any("вход «код» не менялся" in n for n in rep3.notes),
            "переноса кода при правке кода нет",
            " | ".join(rep3.notes[:4]),
        )
        g3 = _graph_counts(cfg, rep3.rev_id)
        check(
            g3["code_nodes"] >= g1["code_nodes"],
            "новый узел кода t_c появился",
            str(g3["code_nodes"]),
        )

        print("\n=== 4. _code_reuse_source напрямую ===")
        idx = Indexer(cfg, mode="fast")
        try:
            scan_now = idx._scan(None)
            ctx = indexer_mod.StageContext(cfg=cfg, rev_id="rev-probe", parent_rev=rev2)
            ctx.note_versions()
            review = [(f.path, f.sha256) for f in scan_now.files]
            rows = idx.graph.conn.execute(
                "SELECT path, sha256 FROM file WHERE rev_id = ?", (rev2,)
            ).fetchall()
            expected = [(str(r["path"]), str(r["sha256"])) for r in rows]
            changed = inlets_mod.changed_inlets(expected, review)
            check(
                changed == ["code"], "после правки кода changed_inlets называет «код»", str(changed)
            )
            check(
                idx._code_reuse_source(rev2, scan_now, ctx) == "",
                "после правки кода донор не выбирается",
            )
        finally:
            idx.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
