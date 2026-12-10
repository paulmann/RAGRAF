# -*- coding: utf-8 -*-
"""X20: перечни изменений и отчёт из одного состояния — замер на песочнице."""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(".").resolve()
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools" / "release"))

import gate_release as gate  # noqa: E402
import release as rel  # noqa: E402

work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x20-"))
before = work / "before.json"
after = work / "after.json"
before.write_text(json.dumps({
    "version": "0.10.0", "ops": {"alpha": "1", "beta": "2"},
    "tools": {"ragraf_alpha": "3"},
    "details": {"alpha": {"name": "alpha", "params": {"limit": "10"}, "returns": ["a"]},
                "beta": {"name": "beta", "params": {}, "returns": ["b"]}},
    "tool_details": {"ragraf_alpha": {"name": "ragraf_alpha", "params": {}, "returns": ["x"],
                                      "safety": []}},
    "samples": {"probes": {"catalog": {"entries": [{"args": "a", "value": "111",
                                                    "status": "sampled"}],
                                       "verdict": "same", "paths": []}},
                "pin_state": "agreed", "changed": 0, "total": 1},
    "approved_at": "2026-11-01T00:00:00+00:00",
}, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
after.write_text(json.dumps({
    "version": "0.11.0", "ops": {"alpha": "1"}, "tools": {"ragraf_alpha": "3"},
    "details": {"alpha": {"name": "alpha", "params": {"limit": "10"}, "returns": ["a"]}},
    "tool_details": {"ragraf_alpha": {"name": "ragraf_alpha", "params": {}, "returns": ["x"],
                                      "safety": []}},
    "samples": {"probes": {"catalog": {"entries": [{"args": "a", "value": "222",
                                                    "status": "sampled"}],
                                       "verdict": "changed",
                                       "paths": ["corpora (длина 1 → 2)"]}},
                "pin_state": "agreed", "changed": 1, "total": 1},
    "approved_at": "2026-11-10T00:00:00+00:00",
}, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

print("имена:", gate.diff_names(before, after))
print("пробы:", gate.samples_changes(before, after))

out = work / "out"
out.mkdir()
(out / "ops_pins.json").write_bytes(after.read_bytes())
corpus = work / "corpus"
(corpus / ".ragraf").mkdir(parents=True)
(corpus / "src" / "ragraf").mkdir(parents=True)
(corpus / "src" / "ragraf" / "__init__.py").write_text('__version__ = "0.11.0"\n', encoding="utf-8")
from ragraf import store, pin as pin_mod  # noqa: E402

conn = store.connect(corpus / ".ragraf" / "control.sqlite")
store.init_control(conn)
pin_mod.ensure_schema(conn)
conn.close()

state, note = rel.release_state(corpus, out, previous=str(before))
markdown = rel.gate_markdown(state)
document = gate.summary_json(state)
print("вердикт:", document["verdict"], document["exit_code"], "|", document["verdict_text"])
print("changes:", json.dumps(document["changes"], ensure_ascii=False)[:220])
print("строк в отчёте:", len(markdown.splitlines()))
print(markdown)
shutil.rmtree(work, ignore_errors=True)
