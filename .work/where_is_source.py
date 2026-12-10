# -*- coding: utf-8 -*-
"""Какая копия где: живое дерево, community/ (источник сборки), клон публикации."""
import hashlib
import pathlib

BASE = pathlib.Path("C:/AutoClaw")


def h(path: pathlib.Path):
    if not path.is_file():
        return None
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest()[:12] + f"/{len(data)}"


rows = ["src/ragraf/pin.py", "src/ragraf/facade.py", "tools/release/release.py",
        "tools/release/release_report.py", "tests/test_release_gate.py", "README.md",
        "tools/release/manifest.toml", "tools/release/gate_release.py",
        "tests/test_contract_pin.py", "CHANGELOG.md"]
print(f"{'файл':40} {'живое':22} {'community/':22} {'клон':22}")
for rel in rows:
    live = h(BASE / "RAGRAF" / rel)
    comm = h(BASE / "RAGRAF" / "community" / rel)
    clone = h(BASE / "RAGRAF.git" / "RAGRAF" / rel)
    print(f"{rel:40} {str(live):22} {str(comm):22} {str(clone):22}")

print()
print("community/ верхний уровень:", sorted(p.name for p in (BASE / "RAGRAF" / "community").iterdir())[:20])
print("enterprise/ верхний уровень:", sorted(p.name for p in (BASE / "RAGRAF" / "enterprise").iterdir())[:20])
print("editions/:", sorted(p.name for p in (BASE / "RAGRAF" / "editions").iterdir())[:10])
