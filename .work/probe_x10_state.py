# -*- coding: utf-8 -*-
"""Почему после расхождения по инструменту состояние осталось agreed."""
import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import pin as pin_mod  # noqa: E402
from ragraf import store  # noqa: E402

sandbox = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x10b-"))
conn = store.connect(sandbox / "control.sqlite")
store.init_control(conn)
pin_mod.approve(conn, REPO, everything=True, by="проверка", kind="tool")
tools = pin_mod.tool_hashes(REPO)
name = sorted(tools)[0]
pinned = pin_mod.pins(conn, "tool")
print("пинов tool:", len(pinned))
print("пин совпадает с текущим:", pinned[name]["hash"] == tools[name])
event = pin_mod.observe(conn, name, "f" * 64, root=REPO, kind="tool")
print("событие:", event)
payload = pin_mod.state(conn, REPO, kind="tool")
print("payload:", {k: payload[k] for k in ("state", "pinned", "unpinned", "stale", "diverged")})
print("events:", [(item["kind"], item["contract"], item["op"][:24]) for item in pin_mod.events(conn)])
conn.close()
shutil.rmtree(sandbox, ignore_errors=True)
