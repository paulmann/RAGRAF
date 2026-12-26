# -*- coding: utf-8 -*-
"""Реестр против индекса: расхождение учёта видно, а не тонет в notes.

Проверяется поведение:

  1. После ensure(create=True) запись реестра совпадает с графом (rev_id,
     corpus_hash, file/node/edge_count, capability), catalog_status=ok;
  2. Порча node_count/rev_id/capability/corpus_hash в реестре → ensure
     возвращает catalog_mismatch с названным полем, индекс не ломается,
     запись реестра помечена catalog_status=catalog_mismatch + note;
  3. После исправления записи ensure снова ok;
  4. catalog.summary даёт last_run_at/last_trigger; CLI catalog печатает
     дату, триггер и строку учёта;
  5. context (McpServer._op_context) сверяет ревизию реестра с диском:
     mismatch=false при совпадении, mismatch=true + warning при расхождении;
  6. error/not_a_project сверку не превращают в catalog_mismatch.
"""

from __future__ import annotations

import io
import os
import pathlib
import shutil
import sys
import tempfile
import contextlib

root = pathlib.Path(r"C:\AutoClaw\RAGRAF")
state = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-regidx-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(state)
os.environ["RAGRAF_CONFIG_DIR"] = str(state / "config")
(state / "config").mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(root / "src"))

from ragraf import config as config_mod  # noqa: E402
from ragraf import ensure as ensure_mod  # noqa: E402
from ragraf.catalog import Catalog  # noqa: E402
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


def search_ok(cfg_path: str) -> bool:
    cfg = config_mod.load(cfg_path)
    facade = Facade(cfg, tool="probe", telemetry=False, watch=False)
    try:
        res = facade.op_search("hello", limit=5)
        return bool(res.get("found"))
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
        print("=== 1. После ensure(create=True) учёт совпадает ===")
        first = ensure_mod.ensure(project, create=True, index=True, with_vectors=False)
        category = first.category or ""
        cfg = config_mod.load(first.config)
        check(first.status == "created", "ensure создал корпус", f"{first.status}: {first.reason}")
        check(first.catalog_status == "ok",
              "catalog_status=ok после создания", str(first.catalog_status))
        check(ensure_mod.registry_problems(category, cfg) == [],
              "registry_problems пуст", str(ensure_mod.registry_problems(category, cfg)))
        entry = Catalog().get(category)
        check(entry is not None and entry.rev_id == first.rev_id
              and int(entry.node_count or 0) > 0,
              "запись реестра: rev_id и node_count из графа",
              str(entry.rev_id if entry else None))

        print("\n=== 2. catalog.summary и CLI catalog показывают дату/триггер ===")
        row = [r for r in Catalog().summary()["entries"] if r["category"] == category][0]
        check(bool(row.get("last_run_at")) and bool(row.get("last_trigger")),
              "summary: last_run_at и last_trigger заполнены", str(row))
        check(row.get("catalog_status") == "ok", "summary: catalog_status=ok",
              str(row.get("catalog_status")))
        import subprocess

        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        out = subprocess.run(
            [sys.executable, str(root / "tools" / "ragraf.py"), "catalog"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=120).stdout
        check("последний прогон:" in out and "триггер=" in out,
              "CLI catalog печатает дату и триггер последнего прогона", out[-300:])

        print("\n=== 3. Порча учёта: node_count / rev_id / capability / corpus_hash ===")
        book = Catalog()
        entry = book.get(category)
        check(entry is not None, "запись найдена")
        original = dict(
            rev_id=entry.rev_id, node_count=entry.node_count, capability=entry.capability,
            corpus_hash=entry.corpus_hash, file_count=entry.file_count,
            edge_count=entry.edge_count,
        )
        entry.node_count = int(entry.node_count) + 777
        book.put(entry)
        problems = ensure_mod.registry_problems(category, cfg)
        check(any("node_count" in p for p in problems),
              "registry_problems называет node_count", str(problems))
        broken = ensure_mod.ensure(project, create=False, index=True, with_vectors=False)
        check(broken.status == "catalog_mismatch",
              "ensure → catalog_mismatch при расхождении node_count",
              f"{broken.status}: {broken.reason}")
        check("node_count" in broken.reason and bool(broken.catalog_problems),
              "причина и catalog_problems называют поле", str(broken.reason))
        check(broken.catalog_status == "catalog_mismatch",
              "outcome.catalog_status=catalog_mismatch", str(broken.catalog_status))
        marked = Catalog().get(category)
        check(str(getattr(marked, "catalog_status", "")) == "catalog_mismatch"
              and "node_count" in str(getattr(marked, "catalog_note", "")),
              "в реестре запись помечена catalog_status/catalog_note",
              str((getattr(marked, "catalog_status", ""), getattr(marked, "catalog_note", ""))))
        check(search_ok(first.config), "индекс не отменён, search работает")
        summary_row = [r for r in Catalog().summary()["entries"] if r["category"] == category][0]
        # чиним сломанное поле node_count перед следующими проверками
        e = Catalog().get(category)
        e.node_count = original["node_count"]
        Catalog().put(e)
        out2 = subprocess.run(
            [sys.executable, str(root / "tools" / "ragraf.py"), "catalog"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=120).stdout
        check("catalog_mismatch" in out2 and "учёт:" in out2,
              "CLI catalog печатает строку учёта catalog_mismatch", out2[-300:])

        # проверяем каждый оставшийся признак по очереди
        for field, bad in (("rev_id", "rev-9999"),
                           ("capability", "degraded"),
                           ("corpus_hash", "0" * 64),
                           ("file_count", 999999)):
            e = Catalog().get(category)
            setattr(e, field, bad)
            Catalog().put(e)
            probs = ensure_mod.registry_problems(category, cfg)
            check(any(field in p for p in probs),
                  f"registry_problems ловит {field}", str(probs))
            e = Catalog().get(category)
            setattr(e, field, original[field])
            Catalog().put(e)

        print("\n=== 4. После починки записи учёт снова ok ===")
        healed = ensure_mod.ensure(project, create=False, index=True, with_vectors=False)
        check(healed.status in ("actual", "reindexed") and healed.catalog_status == "ok",
              "ensure снова ok после восстановления реестра",
              f"{healed.status}: {healed.reason}")
        check(str(getattr(Catalog().get(category), "catalog_status", "")) == "ok",
              "catalog_status сброшен в ok в реестре")

        print("\n=== 5. context сверяет ревизию реестра с диском ===")
        from ragraf.mcp_server import McpServer

        server = McpServer(first.config, watch=False)
        try:
            payload = server._op_context({})
            cons = payload.get("catalog_consistency") or {}
            check(payload.get("found") is True and cons.get("mismatch") is False,
                  "context: совпадение ревизий — mismatch=false", str(cons))
            check(cons.get("disk_rev") == original["rev_id"] and cons.get("catalog_rev") == original["rev_id"],
                  "context: ревизии названы", str(cons))
            e = Catalog().get(category)
            e.rev_id = "rev-0000"
            Catalog().put(e)
            payload2 = server._op_context({})
            cons2 = payload2.get("catalog_consistency") or {}
            check(cons2.get("mismatch") is True and "rev-0000" in str(cons2.get("reason")),
                  "context: расхождение — mismatch=true и причина с rev-0000", str(cons2))
            warnings = payload2.get("stale_warnings") or []
            check(any("расхождение учёта" in str(w.get("reason")) for w in warnings if isinstance(w, dict)),
                  "context: предупреждение в stale_warnings", str(warnings))
            e = Catalog().get(category)
            e.rev_id = original["rev_id"]
            Catalog().put(e)
        finally:
            server.close() if hasattr(server, "close") else None

        print("\n=== 6. error/not_a_project не становятся catalog_mismatch ===")
        missing = ensure_mod.ensure(state / "nope", create=False, index=False)
        check(missing.status != "catalog_mismatch", "not_a_project остаётся not_a_project",
              str(missing.status))
    finally:
        shutil.rmtree(state, ignore_errors=True)

    print()
    print("=" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {OK}, провалов: {FAIL}")
    print("=" * 70)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
