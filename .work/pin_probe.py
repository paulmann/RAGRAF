import sys, pathlib
sys.path.insert(0, r"C:\AutoClaw\RAGRAF.git\RAGRAF\src")
from ragraf import pin
for root in (r"C:\AutoClaw\RAGRAF.git\RAGRAF", r"C:\AutoClaw\RevoAp", r"C:\AutoClaw\AMD"):
    try:
        h = pin.hashes(root)
        print(root, "->", len(h), "ops", list(h)[:3])
    except Exception as exc:
        print(root, "-> REFUSED:", type(exc).__name__, str(exc)[:120])
