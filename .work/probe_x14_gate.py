# -*- coding: utf-8 -*-
"""X14: (1) правка поведения, которую проба видит; (2) строка ворот с расхождением."""
import pathlib
import shutil
import sqlite3
import sys
import tempfile

sys.path.insert(0, "src")
sys.path.insert(0, "tools/release")

from ragraf import pin as pin_mod  # noqa: E402
import gate_release as gate  # noqa: E402

work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x14-gate-"))
source = work / "corpus"
(source / ".ragraf").mkdir(parents=True)
shutil.copytree("src", source / "src")  # пакет нужен, чтобы gate импортировал pin
database = source / ".ragraf" / "control.sqlite"

conn = sqlite3.connect(database)
pin_mod.ensure_schema(conn)


def call_once(op, args):
    return {"catalog": {"corpora": ["amd"]}, "usage": {"calls": 3},
            "freshness": {"stale": False}, "index_status": {"rev": "rev-1"}}[op]


pin_mod.take(conn, source, call=call_once)
print("сверка без изменений:", pin_mod.compare(conn, source, call=call_once)["verdict"])
print("ворота (совпало):", gate.check_behaviour(source))


def call_changed(op, args):
    value = {"catalog": {"corpora": ["amd"]}, "usage": {"calls": 3},
             "freshness": {"stale": False}, "index_status": {"rev": "rev-1"}}[op]
    if op == "catalog":
        value = {"corpora": ["amd", "revoap"]}
    return value


after = pin_mod.compare(conn, source, call=call_changed)
print("после правки данных:", after["changed"], "|", after["verdict"])
print("ворота (расхождение):", gate.check_behaviour(source))
conn.close()
shutil.rmtree(work, ignore_errors=True)
