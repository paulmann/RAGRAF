"""Проверка: лёгкий профиль корпуса (index.light_profile) и смета размера.

Дефект замера A/B MD.Viewer.Windows (23.12.2026): .ragraf 153,9 MiB
(graph 44,8 + lexvec 106,35), index 25,47 с, reindex 7,29–10,53 с на ~300
файлах — заметная цена для среднего C#-репозитория.

Проверяется:
  1. IndexConfig.light_profile читается из YAML, по умолчанию False;
  2. корпус с light_profile: true индексируется без векторного слоя даже при
     with_vectors=True: notes называют лёгкий профиль, vectors_created=0,
     vec_chunk=0, vector_layer=0, поиск и символ работают (лексика);
  3. preflight отдаёт size_estimate: light_mb < full_mb, ОЦЕНКА и basis
     названы;
  4. CLI --light у index/reindex/ensure включает no_vectors.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-light-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_GATE_STATE"] = str(_STATE / "gate_state.json")

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import cli as _cli  # noqa: E402
from ragraf import store  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402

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


PHP = """<?php
function step_%(i)d($x) {
    return $x * %(i)d;
}
// unique_marker_light_profile
"""


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_light_"))
    try:
        print("=" * 78)
        print("1. НАСТРОЙКА: light_profile ЧИТАЕТСЯ, ПО УМОЛЧАНИЮ FALSE")
        print("=" * 78)
        default_cfg = load_config(REPO / "config" / "ragraf.yaml")
        check(default_cfg.index.light_profile is False,
              "по умолчанию light_profile=False", str(default_cfg.index.light_profile))
        proj = tmp / "proj"
        (proj / "src").mkdir(parents=True)
        for i in range(4):
            (proj / "src" / f"m{i}.php").write_text(PHP % {"i": i},
                                                     encoding="utf-8", newline="\n")
        (proj / "docs").mkdir()
        (proj / "docs" / "guide.md").write_text("# guide\n", encoding="utf-8",
                                                newline="\n")
        cfg_path, _ = create_config(proj, project="lightcheck",
                                    config_path=proj / "lightcheck.yaml")
        t = cfg_path.read_text(encoding="utf-8").replace(
            "joern_enabled: true", "joern_enabled: false\n  light_profile: true")
        cfg_path.write_text(t, encoding="utf-8", newline="\n")
        cfg = load_config(cfg_path)
        check(cfg.index.light_profile is True, "light_profile=true прочитан")
        check(cfg.index.joern_enabled is False, "joern_enabled=false прочитан")

        print("\n" + "=" * 78)
        print("2. ИНДЕКСАЦИЯ: ВЕКТОРОВ НЕТ, ПОИСК И СИМВОЛ РАБОТАЮТ")
        print("=" * 78)
        idx = Indexer(cfg)
        try:
            rep = idx.run(with_vectors=True, budget_seconds=120)
        finally:
            idx.close()
        check(rep.ok, "корпус проиндексирован", str(rep.notes))
        check(any("лёгкий профиль" in n for n in rep.notes),
              "примечание о лёгком профиле названо", str(rep.notes))
        check(rep.vectors_created == 0 and rep.vectors == 0,
              "векторы не созданы (0)", f"{rep.vectors_created}/{rep.vectors}")
        conn = store.connect(cfg.graph_db, readonly=True)
        try:
            cov = {str(r[0]): r[1] for r in conn.execute(
                "SELECT metric, value FROM coverage WHERE rev_id = ?",
                (rep.rev_id,)).fetchall()}
        finally:
            conn.close()
        check(float(cov.get("vector_layer") or 0) == 0.0,
              "coverage.vector_layer=0", str(cov.get("vector_layer")))
        fc = Facade(cfg, tool="selftest", telemetry=False, watch=False)
        try:
            found = fc.op_search("step", limit=5)
            sym = fc.op_symbol("step_2", limit=5)
            st = fc.op_index_status()
        finally:
            fc.close()
        check(found.get("found") is True, "лексический поиск находит функцию (маркер step)",
              str(found.get("error")))
        check(sym.get("found") is True, "symbol работает", str(sym.get("error")))
        res = st.get("result") or {}
        check(int(res.get("vectors_indexed") or 0) == 0
              and res.get("vector_available") is False,
              "index_status: векторов 0, vector_available=false",
              f"{res.get('vectors_indexed')} / {res.get('vector_available')}")

        print("\n" + "=" * 78)
        print("3. PREFLIGHT: СМЕТА РАЗМЕРА ДО ИНДЕКСАЦИИ")
        print("=" * 78)
        from ragraf import preflight as preflight_mod  # noqa: PLC0415

        pf_data = preflight_mod.scan(proj)
        est = pf_data.get("size_estimate") or {}
        check(est.get("available") is True, "смета доступна", str(est)[:120])
        check(float(est.get("light_mb") or 0) > 0
              and float(est.get("full_mb") or 0) > float(est.get("light_mb") or 0),
              "light_mb < full_mb", f"{est.get('light_mb')} vs {est.get('full_mb')}")
        check(float(est.get("light_saves_mb") or 0) > 0,
              "экономия названа числом", str(est.get("light_saves_mb")))
        check("ОЦЕНКА" in str(est.get("method") or "")
              and "замер" in str(est.get("basis") or ""),
              "метод помечен ОЦЕНКОЙ, основание — замер",
              f"{est.get('method')} | {est.get('basis')}")
        lp = est.get("light_profile") or {}
        check("light_profile" in str(lp.get("how") or ""),
              "смета называет способ включения", str(lp.get("how")))

        print("\n" + "=" * 78)
        print("4. CLI --light У index/reindex/ensure")
        print("=" * 78)
        parser = _cli.build_parser()
        for args in (["index", "--light"], ["reindex", "--light"], ["ensure", "--light"]):
            ns = parser.parse_args(args)
            check(bool(getattr(ns, "no_vectors", False)),
                  f"{args[0]} --light → no_vectors=True", str(ns))
        ns_none = parser.parse_args(["index"])
        check(bool(getattr(ns_none, "no_vectors", False)) is False,
              "без --light no_vectors=False")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)

    print()
    print("=" * 78)
    print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
    print("=" * 78)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
