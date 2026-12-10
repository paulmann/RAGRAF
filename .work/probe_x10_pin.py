# -*- coding: utf-8 -*-
"""Проба X10: хеши инструментов, миграция kind, состояние обоих контрактов."""
import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import pin as pin_mod  # noqa: E402
from ragraf import store  # noqa: E402

tools = pin_mod.tool_hashes(REPO)
ops = pin_mod.hashes(REPO)
print("операций:", len(ops), "инструментов:", len(tools))
print("пример инструмента:", sorted(tools)[0], tools[sorted(tools)[0]][:16])

sandbox = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x10-"))
conn = store.connect(sandbox / "control.sqlite")
store.init_control(conn)
pin_mod.ensure_schema(conn)
columns = {row[1] for row in conn.execute("PRAGMA table_info(op_pin)")}
print("колонки op_pin:", sorted(columns))
print("колонки pin_event:", [row[1] for row in conn.execute("PRAGMA table_info(pin_event)")])

pin_mod.approve(conn, REPO, everything=True, by="проверка", kind="all")
state = pin_mod.state_all(conn, REPO)
print("состояние:", state["state"], "| операции:", state["ops"]["state"],
      "| инструменты:", state["tools"]["state"])
report = pin_mod.status(conn, REPO)
print("totals:", report["totals"], "| tools:", report["totals_tools"])
print("pin_state_all:", report["pin_state_all"])

# Расхождение по инструменту: пин на один, наблюдение — заведомо другое.
event = pin_mod.observe(conn, sorted(tools)[0], "f" * 64, root=REPO, kind="tool")
print("событие tool:", event and {k: event[k] for k in ("op", "kind", "pin_age_seconds")})
print("состояние после:", pin_mod.state_all(conn, REPO)["state"])
print("события tool:", [item["contract"] for item in pin_mod.events(conn, contract="tool")])
conn.close()
shutil.rmtree(sandbox, ignore_errors=True)
