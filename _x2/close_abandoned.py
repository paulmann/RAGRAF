from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
sys.path.insert(0, str(ROOT / "src"))

from ragraf import config  # noqa: E402
from ragraf.revisions import ControlStore  # noqa: E402

cfg = config.load(ROOT / "config" / "ragraf.yaml")
store = ControlStore(cfg)
try:
    closed = store.close_abandoned(600)
    for item in closed:
        print("закрыта:", item["rev_id"], item["state"] if "state" in item else "",
              round(item["idle_seconds"]), "с простоя")
    print("всего закрыто:", len(closed))
    print("активная:", store.latest_ready_rev())
finally:
    store.close()
