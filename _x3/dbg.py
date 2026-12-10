import sys, pathlib, tempfile
sys.path.insert(0, r"C:\AutoClaw\RAGRAF\src")
from ragraf import init_corpus
from ragraf.config import load
from ragraf.indexer import Indexer
import sqlite3

base = pathlib.Path(tempfile.mkdtemp(prefix="dbg-"))
root = base / "p"
(root / "src" / "auth").mkdir(parents=True)
(root / "src" / "auth" / "tokens.py").write_text(
    "def extract_token(req):\n    return req.get('token')\n", encoding="utf-8")
(root / "src" / "auth" / "validate.py").write_text(
    "from .tokens import extract_token\n\n\ndef validate_user(req):\n"
    "    token = extract_token(req)\n    return token\n", encoding="utf-8")
(root / "src" / "other.py").write_text("def other_thing():\n    return 1\n",
                                       encoding="utf-8")
cfg_path = base / "p.yaml"
path, _ = init_corpus.create_config(root, project="p", config_path=cfg_path)
cfg = load(path)
ix = Indexer(cfg)
rep = ix.run(with_vectors=False)
ix.close()
print("ok", rep.ok, rep.notes[-2:])
con = sqlite3.connect(str(cfg.index_dir / "graph" / "graph.sqlite"))
rev = con.execute("select rev_id from rev where state='ready' order by created_at desc limit 1").fetchone()[0]
print("rev", rev)
for row in con.execute("select node_id, kind, name, path, start_line from node where rev_id=? and kind in ('function','method')", (rev,)):
    print("NODE", row)
for row in con.execute("select src, dst, kind, provenance from edge where rev_id=? limit 30", (rev,)):
    print("EDGE", row)
print("text_chunk paths", con.execute("select distinct path from text_chunk where rev_id=?", (rev,)).fetchall())
