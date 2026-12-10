# -*- coding: utf-8 -*-
"""X16: детерминизм манифеста с путями и отчёт ворот на двух выпусках."""
import hashlib
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, "src")
sys.path.insert(0, "tools/release")

from ragraf import pin as pin_mod  # noqa: E402
import build_release as builder  # noqa: E402
import gate_release as gate  # noqa: E402

work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x16-"))
corpus = work / "corpus"
(corpus / "src" / "ragraf").mkdir(parents=True)
(corpus / ".ragraf").mkdir(parents=True)
(corpus / "src" / "ragraf" / "facade.py").write_text(
    "class Facade:\n    def op_alpha(self, limit: int = 10) -> dict:\n        return {}\n", encoding="utf-8")
(corpus / "src" / "ragraf" / "__init__.py").write_text('__version__ = "0.11.0"\n', encoding="utf-8")

import sqlite3  # noqa: E402

conn = sqlite3.connect(corpus / ".ragraf" / "control.sqlite")
pin_mod.ensure_schema(conn)


def call_first(op, args):
    return {"catalog": {"corpora": ["amd"]}, "route": {"candidates": ["ragraf"]},
            "freshness": {"found": False, "error": "индекс не собран"},
            "index_status": {"found": False, "error": "индекс не собран"},
            "usage": {"calls": 3}}[op]


pin_mod.take(conn, corpus, call=call_first, ready=lambda need: need != "index")


def call_second(op, args):
    value = call_first(op, args)
    if op == "catalog":
        value = {"corpora": ["amd", "revoap"]}
    return value


check = pin_mod.compare(conn, corpus, call=call_second, ready=lambda need: need != "index")
print("сверка:", check["verdict"], check["totals"])
print("пути:", [(item["op"], item["paths"]) for item in check["checks"] if item["paths"]])
print("статусы:", [(item["op"], item["status"]) for item in check["checks"]])
conn.close()

first = builder.pins_document(corpus)
body_one = json.dumps(first, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
second = builder.pins_document(corpus)
body_two = json.dumps(second, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
print("schema:", first["schema"], "| samples.pin_state:", first["samples"]["pin_state"])
print("два прогона одинаковы:", hashlib.sha256(body_one.encode()).hexdigest()
      == hashlib.sha256(body_two.encode()).hexdigest())
print("в манифесте пути:", {name: block.get("paths")
                             for name, block in first["samples"]["probes"].items()
                             if block.get("paths")})

before = work / "before.json"
after = work / "after.json"
before.write_text(json.dumps({"version": "0.10.0", "samples": {"probes": {
    "catalog": {"entries": [{"args": "a", "value": "1", "status": "sampled"}],
                "verdict": "same", "paths": []}}}}, ensure_ascii=False), encoding="utf-8")
after.write_text(body_one, encoding="utf-8")
print("ворота:", gate.check_samples_since(before, after))

# Приём проб и повторная сборка.
code, message = builder.accept_samples(corpus, by="Михаил", note="0.11.0")
print("приём:", code, message)
print("после приёма:", builder.pins_document(corpus)["samples"]["pin_state"])
import shutil  # noqa: E402

shutil.rmtree(work, ignore_errors=True)
