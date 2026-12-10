"""Пересобрать песочницу восстановления с нуля: копия `.ragraf` + те же файлы корпуса.

Полная пересборка, а не досыпка: после первых правок в песочнице остались файлы,
которых в живом корпусе уже нет, и скан расходился на восемь имён — сверка
«то же множество файлов» показывала бы расхождение самой песочницы, а не копии
хранилища.
"""

from __future__ import annotations

import pathlib
import shutil
import sys
import time

LIVE = pathlib.Path(r"C:\AutoClaw\RAGRAF")
SANDBOX = pathlib.Path(r"C:\AutoClaw\RAGRAF-restore-check")
CONFIG = pathlib.Path(r"C:\AutoClaw\RAGRAF-restore-config\ragraf.yaml")


def main() -> int:
    sys.path.insert(0, str(LIVE / "src"))
    from ragraf import config as config_mod
    from ragraf import corpus

    cfg = config_mod.load(str(LIVE / "config" / "ragraf.yaml"))
    files = [item.path for item in corpus.scan(cfg).files]
    print(f"живой скан: {len(files)} файлов")

    started = time.perf_counter()
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    SANDBOX.mkdir(parents=True)
    shutil.copytree(LIVE / ".ragraf", SANDBOX / ".ragraf")
    copy_seconds = time.perf_counter() - started
    for rel in files:
        target = SANDBOX / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(LIVE / rel, target)
    total_seconds = time.perf_counter() - started

    size = sum(f.stat().st_size for f in SANDBOX.rglob("*") if f.is_file())
    stored = sum(f.stat().st_size for f in (SANDBOX / ".ragraf").rglob("*") if f.is_file())
    print(f"песочница собрана: {round(total_seconds, 1)} с "
          f"(копия хранилища {round(copy_seconds, 1)} с), "
          f"{round(size / 1_048_576, 1)} МБ всего, из них хранилище "
          f"{round(stored / 1_048_576, 1)} МБ")

    peer = config_mod.load(str(CONFIG))
    peer_files = [item.path for item in corpus.scan(peer).files]
    same = set(peer_files) == set(files)
    print(f"скан песочницы: {len(peer_files)} файлов, множество совпадает с живым: {same}")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
