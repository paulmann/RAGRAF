"""Входы корпуса «код» и «документы»: отдельные суммы и выбор глубины по ним.

Запуск: python tests/test_inlet_split.py

Что проверяется:
  1. Вход файла: языки разбора — «код», остальное — «документы».
  2. Сумма входов считается тем же правилом, что corpus_hash: сумма `all`
     совпадает с `corpus_hash`, порядок пар не влияет.
  3. Правка документа меняет только «документы», правка кода — только «код».
  4. changed_inlets: doc-only → ["docs"], код → ["code"], оба, ничего,
     неизвестно (expected=None) → [].
  5. Приманка: ПУСТОЙ журнал расхождений и старый индекс — без inlets_changed
     choose_mode даёт полный пересбор (прежнее поведение), с ["docs"] — быстрый
     и причина docs_only; с ["code"] — остаётся полный; без правок — none.
  6. Ожидаемые суммы из таблицы file активной ревизии совпадают с суммами
     скана (свойство, на котором держится сторож).
  7. Сквозь: правка .md → watch.check даёт reindexed, режим fast, в
     inlets_changed «docs»; правка .php → в inlets_changed «code».
"""

from __future__ import annotations

import os
import pathlib
import shutil
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import catalog as catalog_mod  # noqa: E402
from ragraf import corpus, formats as formats_mod, inlets, store, util, watch  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402

PASS = 0
FAIL = 0
_TEST_CATALOG: pathlib.Path | None = None


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def _patch_catalog() -> None:
    """Реестр подменяется на временный: проверка не должна трогать рабочий."""
    original = catalog_mod.Catalog

    def factory(*args, **kwargs):
        if kwargs.get("path") is None and not args:
            kwargs["path"] = _TEST_CATALOG
        return original(*args, **kwargs)

    catalog_mod.Catalog = factory  # type: ignore[assignment]
    watch.Catalog = factory  # type: ignore[assignment]


def test_inlet_of() -> None:
    print("\n=== 1. Вход файла ===")
    for path, expected in (
        ("src/app.py", "code"), ("src/A.PHP", "code"), ("web/main.ts", "code"),
        ("docs/guide.md", "docs"), ("config/data.json", "docs"),
        ("settings.yaml", "docs"), ("readme.txt", "docs"),
        ("docs/report.docx", "docs"), ("Makefile", "docs"),
    ):
        check(inlets.inlet_of(path) == expected,
              f"inlet_of({path}) = {expected}", inlets.inlet_of(path))


def test_hash_formula() -> None:
    print("\n=== 2. Суммы входов и общая сумма ===")
    pairs = [("src/a.php", "a" * 64), ("docs/a.md", "b" * 64),
             ("src/b.py", "c" * 64), ("docs/b.md", "d" * 64)]
    hashes = inlets.inlet_hashes(pairs)
    check(hashes["code"] != hashes["docs"],
          "суммы входов различаются (не одна на всё)")
    check(hashes["all"] == util.sha256_text(
        "\n".join(f"{p}\t{d}" for p, d in sorted(pairs))),
        "all считается формулой corpus_hash")
    check(inlets.inlet_hashes(list(reversed(pairs))) == hashes,
          "порядок пар на сумму не влияет")
    check(inlets.inlet_hashes([("docs/a.md", "b" * 64)])["code"]
          == util.sha256_text(""),
          "пустой вход — сумма пустого множества, а не «нет суммы»")
    doc_changed = [("src/a.php", "a" * 64), ("docs/a.md", "e" * 64),
                   ("src/b.py", "c" * 64), ("docs/b.md", "d" * 64)]
    other = inlets.inlet_hashes(doc_changed)
    check(other["code"] == hashes["code"] and other["docs"] != hashes["docs"]
          and other["all"] != hashes["all"],
          "правка документа меняет docs и all, но не code")
    code_changed = [("src/a.php", "f" * 64), ("docs/a.md", "b" * 64),
                    ("src/b.py", "c" * 64), ("docs/b.md", "d" * 64)]
    other2 = inlets.inlet_hashes(code_changed)
    check(other2["docs"] == hashes["docs"] and other2["code"] != hashes["code"],
          "правка кода меняет code, но не docs")


def test_changed_inlets() -> None:
    print("\n=== 3. Какие входы разошлись ===")
    base = [("src/a.php", "a" * 64), ("docs/a.md", "b" * 64)]
    doc = [("src/a.php", "a" * 64), ("docs/a.md", "z" * 64)]
    code = [("src/a.php", "y" * 64), ("docs/a.md", "b" * 64)]
    both = [("src/a.php", "y" * 64), ("docs/a.md", "z" * 64)]
    check(inlets.changed_inlets(base, base) == [], "без изменений — пусто")
    check(inlets.changed_inlets(base, doc) == ["docs"], "правка документа — docs")
    check(inlets.changed_inlets(base, code) == ["code"], "правка кода — code")
    check(inlets.changed_inlets(base, both) == ["code", "docs"],
          "оба входа — code, docs (порядок фиксирован)")
    check(inlets.changed_inlets(None, doc) == [],
          "неизвестно (expected=None) — пусто, а не догадка")
    check(inlets.changed_inlets([], doc) == [],
          "пустая ожидаемая таблица — неизвестно, пусто")
    check(inlets.changed_inlets(base, base + [("docs/new.md", "q" * 64)])
          == ["docs"], "новый документ — docs")


def _write_config(root: pathlib.Path) -> pathlib.Path:
    cfg_path = root / "ragraf.yaml"
    cfg_path.write_text(
        "project: inlet_split\n"
        f"root: {util.to_posix(root)}\n"
        "\n"
        "languages:\n  - php\n  - markdown\n"
        "\n"
        "include:\n  - \"**/*.php\"\n  - \"**/*.md\"\n"
        "\n"
        "exclude:\n  - \"**/.ragraf/**\"\n"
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
        encoding="utf-8", newline="\n",
    )
    return cfg_path


def test_scan_and_choose(tmp: pathlib.Path) -> None:
    root = tmp / "proj"
    (root / "src").mkdir(parents=True)
    (root / "docs").mkdir(parents=True)
    (root / "src" / "a.php").write_text(
        "<?php\nfunction t_a(): int { return 1; }\n", encoding="utf-8", newline="\n")
    (root / "src" / "b.php").write_text(
        "<?php\nfunction t_b(): int { return 2; }\n", encoding="utf-8", newline="\n")
    (root / "docs" / "guide.md").write_text(
        "# Guide\n\nПервая версия.\n", encoding="utf-8", newline="\n")
    cfg_path = _write_config(root)
    cfg = load_config(cfg_path)
    category = "inlet_split"

    print("\n=== 4. Суммы входов из скана ===")
    scanned = corpus.scan(cfg, digest=True)
    hashes = scanned.inlet_hashes()
    check(hashes["all"] == scanned.corpus_hash,
          "inlet_hashes['all'] == corpus_hash", hashes["all"][:12])
    check(len(scanned.files) == 3, "в скане 3 файла", str(len(scanned.files)))
    code_files = [f for f in scanned.files if inlets.inlet_of(f.path) == "code"]
    doc_files = [f for f in scanned.files if inlets.inlet_of(f.path) == "docs"]
    check(len(code_files) == 2 and len(doc_files) == 1,
          "код 2 файла, документы 1", f"{len(code_files)}/{len(doc_files)}")

    print("\n=== 5. Индексация и ожидаемые суммы из таблицы file ===")
    ok, rev, _secs, note = watch.run_reindex(cfg, category, trigger="test", mode="full")
    check(ok and bool(rev), "индексация временного корпуса выполнена", note)
    watch.invalidate_cache(category)
    conn = store.connect(cfg.graph_db, readonly=True)
    rows = conn.execute("SELECT path, sha256 FROM file WHERE rev_id = ?",
                        (rev,)).fetchall()
    conn.close()
    expected = {(str(r["path"]), str(r["sha256"])) for r in rows}
    actual = {(f.path, f.sha256) for f in scanned.files}
    check(expected == actual, "таблица file активной ревизии совпадает со сканом")
    exp_hashes = inlets.inlet_hashes(expected)
    check(exp_hashes["code"] == hashes["code"]
          and exp_hashes["docs"] == hashes["docs"],
          "ожидаемые суммы входов выводятся из таблицы file")

    print("\n=== 6. Приманки выбора режима ===")
    original_measure = watch.measure_accumulation
    original_pending = watch.pending_changes
    # Журнал расхождений пуст (или недоступен) и индекс старше интервала:
    # прежнее правило давало полный пересбор с CPG на правке документа.
    watch.pending_changes = lambda c, r: (_ for _ in ()).throw(
        RuntimeError("журнал пуст"))
    watch.measure_accumulation = lambda c, r: (30, cfg.index.reindex_interval_minutes + 5)
    try:
        mode_old, info_old = watch.choose_mode(cfg, rev, changed=True)
        mode_docs, info_docs = watch.choose_mode(
            cfg, rev, changed=True, inlets_changed=["docs"])
        mode_code, info_code = watch.choose_mode(
            cfg, rev, changed=True, inlets_changed=["code"])
        watch.measure_accumulation = lambda c, r: (0, 0)
        mode_none, _ = watch.choose_mode(cfg, rev, changed=False,
                                         inlets_changed=["docs"])
    finally:
        watch.measure_accumulation = original_measure
        watch.pending_changes = original_pending
    check(mode_old == "full",
          "без inlets_changed и пустом журнале — прежний полный пересбор",
          f"режим={mode_old}")
    check(mode_docs == "fast" and info_docs.get("full_skipped") == "docs_only",
          "doc-only по суммам даёт быстрый режим и причину docs_only",
          f"режим={mode_docs} {info_docs.get('full_skipped')}")
    check("документы" in str(info_docs.get("reason")),
          "причина называет вход «документы»", str(info_docs.get("reason")))
    check(mode_code == "full", "правка кода остаётся полным пересбором",
          f"режим={mode_code}")
    check(mode_none == "none", "без правок — none даже с inlets_changed",
          f"режим={mode_none}")

    print("\n=== 7. Сквозь: watch.check после правок ===")
    (root / "docs" / "guide.md").write_text(
        "# Guide\n\nВторая версия.\n", encoding="utf-8", newline="\n")
    watch.invalidate_cache(category)
    fresh = watch.check(cfg, category, auto_reindex=True, force=True, use_cache=False)
    check(fresh.reindexed, "переиндексация по правке документа выполнена", fresh.note)
    check(fresh.reindex_mode == "fast",
          "выбран быстрый режим (без CPG)", fresh.reindex_mode)
    check(fresh.inlets_changed == ["docs"],
          "inlets_changed называет только документы", str(fresh.inlets_changed))
    payload = fresh.to_dict()
    check(payload.get("inlets_changed") == ["docs"],
          "inlets_changed есть в конверте ответа", str(payload.get("inlets_changed")))
    watch.invalidate_cache(category)
    post = watch.check(cfg, category, auto_reindex=False, force=True, use_cache=False)
    check(not post.changed and post.inlets_changed == [],
          "после пересборки расхождения и входов нет",
          f"{post.changed}/{post.inlets_changed}")

    (root / "src" / "a.php").write_text(
        "<?php\nfunction t_a(): int { return 7; }\n", encoding="utf-8", newline="\n")
    watch.invalidate_cache(category)
    fresh2 = watch.check(cfg, category, auto_reindex=True, force=True, use_cache=False)
    check(fresh2.reindexed, "переиндексация по правке кода выполнена", fresh2.note)
    check(fresh2.inlets_changed == ["code"],
          "inlets_changed называет код", str(fresh2.inlets_changed))

    print("\n=== 8. Суммы входов в freshness ===")
    now_scan = corpus.scan(cfg, digest=True)
    now_hashes = now_scan.inlet_hashes()
    payload = fresh2.to_dict()
    got = payload.get("inlet_hashes") or {}
    check(got.get("all") == now_scan.corpus_hash,
          "inlet_hashes['all'] == corpus_hash в конверте freshness",
          f"{got.get('all', '')[:12]} != {now_scan.corpus_hash[:12]}")
    check(got.get("code") == now_hashes["code"]
          and got.get("docs") == now_hashes["docs"],
          "inlet_hashes code/docs совпадают со сканом")
    check(inlets.inlet_of("config/data.json") == "docs"
          and formats_mod.group_of_material("config/data.json") == "data",
          "приманка: material и inlet различаются на данных "
          "(json: material=data, inlet=docs)")

    print("\n=== 9. Провенанс хита и входы в index_status ===")
    from ragraf.facade import Facade

    fac = Facade(cfg, tool="test_inlet_split", telemetry=False, watch=False)
    try:
        status = fac.op_index_status()
        res = status.get("result") or {}
        inl = res.get("inlets") or {}
        code_block = inl.get("code") or {}
        docs_block = inl.get("docs") or {}
        all_block = inl.get("all") or {}
        check(code_block.get("files") == 2 and docs_block.get("files") == 1,
              "index_status.inlets: файлов code=2, docs=1",
              f"{code_block.get('files')}/{docs_block.get('files')}")
        check(code_block.get("hash") == now_hashes["code"]
              and docs_block.get("hash") == now_hashes["docs"],
              "inlets.code/docs совпадают с суммами скана")
        check(all_block.get("hash") == now_scan.corpus_hash,
              "inlets.all.hash == corpus_hash", str(all_block.get("hash"))[:12])
        check(code_block.get("hash") != docs_block.get("hash")
              and all_block.get("hash") not in (code_block.get("hash"),
                                                 docs_block.get("hash")),
              "приманка: суммы входов не подменяют друг друга")
        env_doc = fac.op_search(query="guide версия", limit=10)
        doc_hits = env_doc.get("result") or []
        check(bool(doc_hits), "search нашёл документ", str(env_doc.get("error")))
        check(all(h.get("inlet") == inlets.inlet_of(str(h.get("path")))
                  for h in doc_hits),
              "каждый хит несёт inlet по inlets.inlet_of",
              str([(h.get("path"), h.get("inlet")) for h in doc_hits][:4]))
        mix_doc = env_doc.get("inlet_mix") or {}
        check(sum(mix_doc.values()) == len(doc_hits),
              "inlet_mix в сумме равен числу хитов", f"{mix_doc} vs {len(doc_hits)}")
        check(any(str(h.get("path")) == "docs/guide.md"
                  and h.get("inlet") == "docs" for h in doc_hits),
              "хит документа назван входом docs",
              str([(h.get("path"), h.get("inlet")) for h in doc_hits][:4]))
        env_code = fac.op_search(query="t_a return", limit=10)
        code_hits = env_code.get("result") or []
        check(any(str(h.get("path")) == "src/a.php" and h.get("inlet") == "code"
                  for h in code_hits),
              "хит кода назван входом code",
              str([(h.get("path"), h.get("inlet")) for h in code_hits][:4]))
        mix_code = env_code.get("inlet_mix") or {}
        check(sum(mix_code.values()) == len(code_hits),
              "inlet_mix кодовой выдачи равен числу хитов",
              f"{mix_code} vs {len(code_hits)}")
    finally:
        fac.close() if hasattr(fac, "close") else None

    print("\n=== 10. Читатель не ждёт чужую пересборку ===")
    from ragraf.catalog import Catalog as CatalogCls

    rev_before = fresh2.reindex_rev
    cat = CatalogCls()
    got_lock = cat.acquire_corpus_lock(category, timeout_sec=1.0, poll=0.05,
                                       inlet="docs")
    check(got_lock, "замок входа docs взят (имитация живой пересборки)")
    (root / "docs" / "guide.md").write_text(
        "# Guide\n\nТретья версия.\n", encoding="utf-8", newline="\n")
    watch.invalidate_cache(category)
    t0 = time.perf_counter()
    fresh_locked = watch.check(cfg, category, auto_reindex=True, force=True,
                               use_cache=False, lock_wait_sec=0.05)
    locked_secs = time.perf_counter() - t0
    check(not fresh_locked.reindexed and fresh_locked.stale,
          "при занятом замке пересборка не идёт, свежесть stale",
          f"reindexed={fresh_locked.reindexed} stale={fresh_locked.stale}")
    check(locked_secs < 10.0, "ожидание замка короткое, а не 120 с",
          f"{locked_secs:.2f} с")
    check("индексация уже выполняется другим процессом" in fresh_locked.note,
          "причина названа", fresh_locked.note)
    check(f"pid {os.getpid()}" in fresh_locked.note,
          "причина называет pid держателя", fresh_locked.note)
    check("ответ по прежней ревизии" in fresh_locked.note,
          "причина говорит, что ответ по прежней ревизии", fresh_locked.note)
    check(fresh_locked.inlets_changed == ["docs"],
          "изменённый вход назван и при занятом замке",
          str(fresh_locked.inlets_changed))

    fac2 = Facade(cfg, tool="test_inlet_split", telemetry=False, watch=True)
    try:
        t0 = time.perf_counter()
        env_busy = fac2.op_search(query="guide версия", limit=5)
        busy_secs = time.perf_counter() - t0
        check(busy_secs < 10.0, "facade-op при занятом замке отвечает быстро",
              f"{busy_secs:.2f} с")
        check(bool(env_busy.get("result")), "факты по прежней ревизии есть",
              str(env_busy.get("found")))
        fr = env_busy.get("freshness") or {}
        check(bool(fr.get("stale")), "freshness ответа помечен stale",
              str(fr.get("stale")))
        warn = str(fr.get("warning") or "")
        check("индексация уже выполняется другим процессом" in warn
              and f"pid {os.getpid()}" in warn,
              "warning называет держателя замка", warn)
        check(rev_before and env_busy.get("index_rev") == rev_before,
              "ответ несёт прежнюю ревизию",
              f"{env_busy.get('index_rev')} vs {rev_before}")
    finally:
        fac2.close() if hasattr(fac2, "close") else None
    cat.release_corpus_lock(category, inlet="docs")
    watch.invalidate_cache(category)
    fresh_after = watch.check(cfg, category, auto_reindex=True, force=True,
                              use_cache=False, lock_wait_sec=0.05)
    check(fresh_after.reindexed and fresh_after.reindex_mode == "fast",
          "после снятия замка — fast-пересборка",
          f"reindexed={fresh_after.reindexed} mode={fresh_after.reindex_mode}")
    check(fresh_after.inlets_changed == ["docs"],
          "после снятия замка назван вход docs", str(fresh_after.inlets_changed))

    print("\n=== 11. inlet у grep и search_multi ===")
    fac3 = Facade(cfg, tool="test_inlet_split", telemetry=False, watch=False)
    try:
        g = fac3.op_grep(pattern="t_a")
        ghits = g.get("result") or []
        check(bool(ghits), "grep нашёл строки", str(g.get("error")))
        check(all(h.get("inlet") == inlets.inlet_of(str(h.get("path")))
                  for h in ghits),
              "у каждого хита grep есть inlet по inlets.inlet_of",
              str([(h.get("path"), h.get("inlet")) for h in ghits][:4]))
        check(any(str(h.get("path")) == "src/a.php" and h.get("inlet") == "code"
                  for h in ghits),
              "хит grep кода назван code",
              str([(h.get("path"), h.get("inlet")) for h in ghits][:4]))
        m = fac3.op_search_multi(["t_a"], limit=5)
        mres = m.get("result") or {}
        mhits = [h for q in (mres.get("queries") or [])
                 for h in (q.get("hits") or [])]
        check(bool(mhits), "search_multi (literal) нашёл хиты", str(m.get("error")))
        check(all(h.get("inlet") == inlets.inlet_of(str(h.get("path")))
                  for h in mhits),
              "у каждого хита search_multi есть inlet",
              str([(h.get("path"), h.get("inlet")) for h in mhits][:4]))
        check(any(str(h.get("path")) == "src/a.php" and h.get("inlet") == "code"
                  for h in mhits),
              "хит search_multi кода назван code",
              str([(h.get("path"), h.get("inlet")) for h in mhits][:4]))
    finally:
        fac3.close() if hasattr(fac3, "close") else None


def main() -> int:
    global _TEST_CATALOG
    print("=" * 70)
    print("ВХОДЫ КОРПУСА: КОД И ДОКУМЕНТЫ")
    print("=" * 70)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_inlet_split_"))
    _TEST_CATALOG = tmp / "catalog" / "catalog.json"
    _patch_catalog()
    try:
        test_inlet_of()
        test_hash_formula()
        test_changed_inlets()
        test_scan_and_choose(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
