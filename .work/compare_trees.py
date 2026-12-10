# -*- coding: utf-8 -*-
"""Разница двух деревьев: Community-клон против Enterprise-клона, и суммы Enterprise."""
import hashlib
import pathlib

BASE = pathlib.Path("C:/AutoClaw/RAGRAF.git")
comm = BASE / "RAGRAF"
ent = BASE / "ragraf-enterprise"
SKIP = {".git"}


def files(root: pathlib.Path) -> dict[str, str]:
    result = {}
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if any(part in SKIP for part in rel.split("/")):
            continue
        result[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


a = files(comm)
b = files(ent)
only_ent = sorted(set(b) - set(a))
only_comm = sorted(set(a) - set(b))
both_diff = sorted(name for name in set(a) & set(b) if a[name] != b[name])
print(f"Community: {len(a)} файлов, Enterprise: {len(b)} файлов")
print(f"только в Enterprise ({len(only_ent)}):")
for name in only_ent[:40]:
    print("  +", name)
print(f"только в Community ({len(only_comm)}): {only_comm[:10]}")
print(f"отличаются по содержимому ({len(both_diff)}): {both_diff[:12]}")

sums = ent / "checksums.sha256"
if sums.is_file():
    lines = [line for line in sums.read_text(encoding="utf-8").splitlines() if line.strip()]
    listed = {line.split("  ", 1)[-1].lstrip("*") for line in lines}
    tree = set(b) - {"checksums.sha256"}
    print(f"суммы: {len(listed)} строк; файлов в дереве без сумм {len(tree)}")
    print("  нет в суммах:", sorted(tree - listed)[:6])
    print("  лишние в суммах:", sorted(listed - tree)[:6])
    bad = 0
    for line in lines[:]:
        digest, name = line.split("  ", 1)
        name = name.lstrip("*")
        path = ent / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            bad += 1
    print("  расхождений хешей:", bad)
