"""Разбор: почему в песочнице политика не видит хвост и артефакты CPG."""

from __future__ import annotations

import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
sys.path.insert(0, str(REPO / "src"))

from ragraf import storage as storage_mod  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.indexer import Indexer  # noqa: E402
from ragraf.init_corpus import create_config  # noqa: E402

PHP = "<?php\nfunction probe_%(i)d($x) { return $x + %(i)d; }\n"

tmp = Path(tempfile.mkdtemp(prefix="dbg_storage_"))
src = tmp / "src"
src.mkdir()
for i in range(4):
    (src / f"mod{i}.php").write_text(PHP % {"i": i}, encoding="utf-8", newline="\n")
cfg_path, _ = create_config(tmp, project="dbgprobe", config_path=tmp / "dbg.yaml")
text = cfg_path.read_text(encoding="utf-8").replace("joern_enabled: true", "joern_enabled: false")
cfg_path.write_text(text, encoding="utf-8", newline="\n")
cfg = load_config(cfg_path)
print("root", cfg.root)
print("ragraf_dir", cfg.ragraf_dir, "exists", Path(cfg.ragraf_dir).is_dir())
print("graph_db", cfg.graph_db, Path(cfg.graph_db).is_file())
print("lexvec_db", cfg.lexvec_db, Path(cfg.lexvec_db).is_file())
ix = Indexer(cfg)
report = ix.run(with_vectors=False, budget_seconds=300)
ix.close()
print("rev", report.rev_id, "ok", report.ok)

con = sqlite3.connect(f"file:{Path(cfg.graph_db).as_posix()}?mode=ro", uri=True)
print("rev table rows", [r[0] for r in con.execute("select rev_id from rev")])
con.close()

for label, path in (("graph", cfg.graph_db), ("lexvec", cfg.lexvec_db)):
    con = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
    print(label, "tables_with_rev:", storage_mod.tables_with_rev(con))
    con.close()

print("revisions()", storage_mod.revisions(cfg))
print("plan orphans", storage_mod.plan(cfg)["orphans"])
print("cpg artifacts", {k: v for k, v in storage_mod.cpg_artifacts(cfg).items() if k != "unknown"})

# артефакты CPG
workdir = Path(cfg.ragraf_dir) / "cpg"
(workdir / "workspace").mkdir(parents=True, exist_ok=True)
(workdir / "rev-0002.cpg.bin").write_bytes(b"x" * 64)
packed = workdir / "workspace" / "rev-0002.cpg.bin"
packed.mkdir(parents=True, exist_ok=True)
(workdir / "probe-test.cpg.bin").write_bytes(b"")
print("после создания:", sorted(p.name for p in workdir.iterdir()))
arts = storage_mod.cpg_artifacts(cfg)
print("bins", list(arts["bins"]), "ws", list(arts["workspaces"]), "unknown", [u["path"] for u in arts["unknown"]])
plan2 = storage_mod.plan(cfg, retain=2)
print("cpg plan", {k: plan2["cpg"][k] for k in ("keep_revs", "remove_revs", "remove_mb")})
