# -*- coding: utf-8 -*-
"""ensure после исчезновения .ragraf: «индекс актуален» не выдаётся за факт.

Воспроизведённый дефект 22.12.2026: реестр помнит rev-0001, `.ragraf` удалён,
`ensure` отвечал `actual` (создав только watch_fingerprint.json), а следующий
`search` отказывал `IndexNotBuilt`.

Проверяется поведение:

  1. контроль: ensure создаёт корпус, повторный ensure — actual;
  2. storage_gap пуст у собранного корпуса и называет причину без хранилищ;
  3. после удаления всего `.ragraf` ensure говорит reindexed/created (НЕ actual),
     хранилища снова есть, search находит;
  4. ensure --no-index при отсутствии хранилищ → error «индекс отсутствует»;
  5. приманки: удалён только lexvec.sqlite / только graph.sqlite / только
     строка ревизии в графе → пересборка, не actual.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile

root = pathlib.Path(r"C:\AutoClaw\RAGRAF")
state = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-missing-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(state)
os.environ["RAGRAF_CONFIG_DIR"] = str(state / "config")
(state / "config").mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(root / "src"))

from ragraf import config as config_mod  # noqa: E402
from ragraf import ensure as ensure_mod  # noqa: E402
from ragraf import watch as watch_mod  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

PASS = 0
FAIL = 0
OK = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL, OK
    if cond:
        PASS += 1
        OK += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def search_found(cfg_path: str) -> tuple[bool, str]:
    cfg = config_mod.load(cfg_path)
    facade = Facade(cfg, tool="probe", telemetry=False, watch=False)
    try:
        result = facade.op_search("hello", limit=5)
        return bool(result.get("found")), str(result.get("error") or "")
    finally:
        facade.close()


def main() -> int:
    project = state / "proj"
    project.mkdir()
    (project / ".gitignore").write_text("x\n", encoding="utf-8")
    for i in range(4):
        (project / f"app{i}.py").write_text(
            f"def hello{i}():\n    return 'hi {i}'\n", encoding="utf-8")
    try:
        print("=== 1. Контроль: создание и повторный ensure ===")
        first = ensure_mod.ensure(project, create=True, index=True, with_vectors=False)
        check(first.status == "created" and bool(first.rev_id),
              "ensure создал корпус и ревизию", f"{first.status}: {first.reason}")
        cfg = config_mod.load(first.config)
        check(watch_mod.storage_gap(cfg, first.rev_id or "") == "",
              "storage_gap пуст у собранного корпуса",
              watch_mod.storage_gap(cfg, first.rev_id or ""))
        again = ensure_mod.ensure(project, create=False, index=True, with_vectors=False)
        check(again.status == "actual",
              "повторный ensure без удаления — actual (прежнее поведение)",
              f"{again.status}: {again.reason}")

        print("\n=== 2. Удалён весь .ragraf ===")
        shutil.rmtree(project / ".ragraf", ignore_errors=True)
        check(bool(watch_mod.storage_gap(cfg, first.rev_id or "")),
              "storage_gap не пуст после удаления .ragraf")
        no_index = ensure_mod.ensure(project, create=False, index=False, with_vectors=False)
        check(no_index.status == "error" and "индекс отсутствует" in no_index.reason,
              "ensure --no-index без хранилищ — error «индекс отсутствует», не actual",
              f"{no_index.status}: {no_index.reason}")
        check(not (project / ".ragraf").exists(),
              "ensure --no-index не создал .ragraf")
        fixed = ensure_mod.ensure(project, create=False, index=True, with_vectors=False)
        check(fixed.status in ("reindexed", "created"),
              "ensure после удаления .ragraf — reindexed/created, НЕ actual",
              f"{fixed.status}: {fixed.reason}")
        check(any("индекса не было" in note for note in fixed.notes),
              "ответ называет, что индекса не было", str(fixed.notes))
        check((project / ".ragraf" / "index").is_dir(),
              "хранилища индекса восстановлены")
        check(watch_mod.storage_gap(cfg, fixed.rev_id or "") == "",
              "storage_gap пуст после пересборки",
              watch_mod.storage_gap(cfg, fixed.rev_id or ""))
        found, error = search_found(first.config)
        check(found is True and not error,
              "search после ensure находит факты", error)

        print("\n=== 3. Приманка: удалён только lexvec.sqlite ===")
        lexvec = cfg.lexvec_db
        backup = lexvec.with_suffix(".bak")
        lexvec.replace(backup)
        try:
            check("lexvec" in watch_mod.storage_gap(cfg, fixed.rev_id or ""),
                  "storage_gap называет отсутствующий lexvec",
                  watch_mod.storage_gap(cfg, fixed.rev_id or ""))
            lex_fixed = ensure_mod.ensure(project, create=False, index=True, with_vectors=False)
            check(lex_fixed.status != "actual",
                  "ensure при живом графе и пропавшем lexvec — не actual",
                  f"{lex_fixed.status}: {lex_fixed.reason}")
            check(watch_mod.storage_gap(cfg, lex_fixed.rev_id or "") == "",
                  "lexvec восстановлен",
                  f"{lex_fixed.status}: {lex_fixed.reason}; notes={lex_fixed.notes}; "
                  f"gap={watch_mod.storage_gap(cfg, lex_fixed.rev_id or '')}; "
                  f"lex_exists={cfg.lexvec_db.exists()}; "
                  f"lex_dir={sorted(p.name for p in cfg.lexvec_db.parent.glob('*'))};")
        finally:
            if backup.exists():
                backup.unlink()

        print("\n=== 4. Приманка: удалён только graph.sqlite ===")
        graph = cfg.graph_db
        backup_g = graph.with_suffix(".bak")
        graph.replace(backup_g)
        try:
            check("graph" in watch_mod.storage_gap(cfg, fixed.rev_id or ""),
                  "storage_gap называет отсутствующий graph",
                  watch_mod.storage_gap(cfg, fixed.rev_id or ""))
            g_fixed = ensure_mod.ensure(project, create=False, index=True, with_vectors=False)
            check(g_fixed.status != "actual",
                  "ensure при пропавшем graph — не actual",
                  f"{g_fixed.status}: {g_fixed.reason}")
            found2, error2 = search_found(first.config)
            check(found2 is True and not error2,
                  "search после восстановления графа работает", error2)
        finally:
            if backup_g.exists():
                backup_g.unlink()

        print("\n=== 5. Приманка: граф есть, но ревизии в нём нет ===")
        conn = sqlite3.connect(str(cfg.graph_db))
        try:
            conn.execute("DELETE FROM rev")
            conn.commit()
        finally:
            conn.close()
        check("не найдена" in watch_mod.storage_gap(cfg, fixed.rev_id or "")
              or "нет завершённой" in watch_mod.storage_gap(cfg, fixed.rev_id or ""),
              "storage_gap называет пропавшую ревизию",
              watch_mod.storage_gap(cfg, fixed.rev_id or ""))
        r_fixed = ensure_mod.ensure(project, create=False, index=True, with_vectors=False)
        check(r_fixed.status != "actual",
              "ensure при пустой таблице ревизий — не actual",
              f"{r_fixed.status}: {r_fixed.reason}")
        found3, error3 = search_found(first.config)
        check(found3 is True and not error3,
              "search после восстановления ревизии работает", error3)
    finally:
        shutil.rmtree(state, ignore_errors=True)

    print()
    print("=" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {OK}, провалов: {FAIL}")
    print("=" * 70)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
