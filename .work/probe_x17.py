# -*- coding: utf-8 -*-
"""X17: замер на двух каталогах и отчёт ворот с видами изменений."""
import json
import pathlib
import shutil
import sqlite3
import sys
import tempfile

sys.path.insert(0, "src")
sys.path.insert(0, "tools/release")

from ragraf import pin as pin_mod  # noqa: E402
import build_release as builder  # noqa: E402
import gate_release as gate  # noqa: E402

work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x17-"))


def make(root: pathlib.Path) -> pathlib.Path:
    (root / "src" / "ragraf").mkdir(parents=True)
    (root / ".ragraf").mkdir(parents=True)
    (root / "src" / "ragraf" / "facade.py").write_text(
        "class Facade:\n    def op_alpha(self, limit: int = 10) -> dict:\n        return {}\n",
        encoding="utf-8")
    return root


def refusal(path: pathlib.Path):
    def call(op, args):
        return {"op": op, "found": False, "index_rev": "rev-1503",
                "error": f"корпус не собран: {path / 'config' / 'ragraf.yaml'} (rev-1503)"}
    return call


results = {}
for name in ("one", "two-different-name"):
    root = make(work / name)
    conn = sqlite3.connect(root / ".ragraf" / "control.sqlite")
    pin_mod.ensure_schema(conn)
    taken = pin_mod.take(conn, root, call=refusal(root))
    results[name] = {item["op"]: item["value_hash"] for item in taken["taken"]}
    print(name, "→", list(results[name].values())[:2])
    if name == "one":
        doc = builder.pins_document(root)
    conn.close()

print("хеши совпали на двух каталогах:", results["one"] == results["two-different-name"])
print("что осталось от отказа:", pin_mod.clean_text(
    "корпус не собран: C:/tmp/a/b/config/ragraf.yaml (rev-1503), хеш a8b28ec85165f420bb12"))

# Виды изменений в отчёте ворот.
before = work / "before.json"
after = work / "after.json"
before.write_text(json.dumps({"version": "0.10.0", "samples": {"probes": {
    "catalog": {"entries": [{"args": "a", "value": "1", "status": "sampled"}],
                "verdict": "same", "paths": []}}}}, ensure_ascii=False), encoding="utf-8")
after.write_text(json.dumps({"version": "0.11.0", "samples": {"probes": {
    "catalog": {"entries": [{"args": "a", "value": "2", "status": "sampled"}],
                "verdict": "changed",
                "paths": ["corpora (длина 1 → 2)", "totals.changed", "b (появилось)"]}}}},
    ensure_ascii=False), encoding="utf-8")
print("ворота:", gate.check_samples_since(before, after))

# Отбор: приём одной пробы.
select = make(work / "select")
sconn = sqlite3.connect(select / ".ragraf" / "control.sqlite")
pin_mod.ensure_schema(sconn)


def value_call(marker):
    def call(op, args):
        return {"op": op, "value": marker}
    return call


pin_mod.take(sconn, select, call=value_call(1))
pin_mod.compare(sconn, select, call=value_call(2))
print("разошлось:", pin_mod.changed_ops(sconn))
one = pin_mod.accept(sconn, select, by="Михаил", note="только route",
                     call=value_call(2), ops=["route"])
print("приняли:", one["total"], "| осталось разошедшимися:", pin_mod.changed_ops(sconn))
sconn.close()
shutil.rmtree(work, ignore_errors=True)
