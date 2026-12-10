import sys
import time
sys.path.insert(0, r"C:\AutoClaw\RAGRAF\src")
from ragraf.config import load
from ragraf.facade import Facade

cfg = load(r"C:\AutoClaw\RAGRAF\config\ragraf.yaml")
for source in ("manifest", "anchors"):
    facade = Facade(cfg, telemetry=False, watch=False)
    t = time.time()
    try:
        res = facade.op_contract_drift(source=source)
    finally:
        facade.close()
    dt = time.time() - t
    result = res.get("result") or {}
    print("SOURCE", source, "sec=%.2f" % dt)
    print("  found", res.get("found"), "error", res.get("error"),
          "reason", (res.get("extra") or {}).get("reason"))
    print("  declared", result.get("declared"))
    print("  anchors", result.get("anchors"))
    drift = result.get("drift") or {}
    print("  drift_total", drift.get("total"), "kinds", drift.get("counts"))
    print("  limits", (res.get("limits") or [])[:2])
