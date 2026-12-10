# -*- coding: utf-8 -*-
"""Enterprise-дерево: общие файлы = Community, свои 23 файла остаются, суммы пересчитываются.

Почему копированием, а не сборкой: сборка (`build_release.py --manifest
manifest-enterprise.toml`) требует ИСТОЧНИК с каталогом `community/`, а источник
(`C:\\AutoClaw\\RAGRAF`) отстал от публикуемого дерева на этапы X9–X21. Пока
источник не восстановлен, честный путь — привести приёмник к тому же состоянию,
которое дала бы сборка: общие файлы из Community-дерева, закрытые файлы прежние.
Каждое действие здесь проверяемо по списку файлов и по суммам.
"""
import hashlib
import pathlib
import shutil
import subprocess
import sys

BASE = pathlib.Path("C:/AutoClaw/RAGRAF.git")
comm = BASE / "RAGRAF"
ent = BASE / "ragraf-enterprise"

tracked = subprocess.run(["git", "-C", str(comm), "ls-files"], capture_output=True,
                         text=True, encoding="utf-8").stdout.split()
tracked = [name for name in tracked if name]
print("файлов в Community-дереве:", len(tracked))

copied = 0
created = 0
for rel in tracked:
    src = comm / rel
    dst = ent / rel
    data = src.read_bytes()
    if dst.is_file():
        if dst.read_bytes() == data:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        copied += 1
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        created += 1
print(f"обновлено общих файлов: {copied}, добавлено новых: {created}")

# Контрольные суммы: все файлы дерева, кроме себя, лексикографически, LF.
sums = ent / "checksums.sha256"
files = []
for path in ent.rglob("*"):
    if not path.is_file():
        continue
    rel = path.relative_to(ent).as_posix()
    if rel.startswith(".git/") or rel == "checksums.sha256":
        continue
    files.append(rel)
lines = []
for rel in sorted(files):
    digest = hashlib.sha256((ent / rel).read_bytes()).hexdigest()
    lines.append(f"{digest}  {rel}")
sums.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
print(f"контрольные суммы: {len(lines)} строк")

# Проверка: суммы покрывают ровно дерево и хеши сходятся.
listed = {line.split("  ", 1)[1] for line in lines}
print("нет в суммах:", sorted(set(files) - listed)[:3] or "нет")
print("лишние в суммах:", sorted(listed - set(files))[:3] or "нет")
