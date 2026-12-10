"""Собрать песочный корпус из РЕЗЕРВНОЙ КОПИИ `.ragraf` и сверить числа.

Что делает:
  1. берёт копию `.ragraf` из бэкапа (не трогая сам бэкап);
  2. копирует в песочницу ровно те файлы, которые видит скан живого корпуса
     (иначе скан песочницы даст другое множество и сверка будет ложной);
  3. пишет конфиг песочницы ВНЕ её корня, с `root` на песочницу;
  4. печатает путь конфига для `query index_status` и `check_corpus_revision.py`.

Почему конфиг вне корня: файл `*.yaml` внутри корня сам попал бы в скан и добавил
бы песочнице лишний файл — сверка «то же множество файлов» стала бы неправдой.
"""

from __future__ import annotations

import pathlib
import shutil
import sys

LIVE = pathlib.Path(r"C:\AutoClaw\RAGRAF")
BACKUP = pathlib.Path(r"C:\AutoClaw\RAGRAF-storage-backup-20261030")
SANDBOX = pathlib.Path(r"C:\AutoClaw\RAGRAF-restore-check")
CONFIG_DIR = pathlib.Path(r"C:\AutoClaw\RAGRAF-restore-config")
CONFIG = CONFIG_DIR / "ragraf.yaml"


def main() -> int:
    sys.path.insert(0, str(LIVE / "src"))
    from ragraf import config as config_mod
    from ragraf import corpus

    cfg = config_mod.load(str(LIVE / "config" / "ragraf.yaml"))
    scan = corpus.scan(cfg)
    files = [item.path for item in scan.files]
    print(f"живой скан: {len(files)} файлов, сумма корпуса {scan.corpus_hash[:16]}…")

    SANDBOX.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Копия хранилища из бэкапа.
    target_ragraf = SANDBOX / ".ragraf"
    if target_ragraf.exists():
        shutil.rmtree(target_ragraf)
    shutil.copytree(BACKUP / ".ragraf", target_ragraf)
    print(f"хранилище скопировано из бэкапа: {target_ragraf}")

    # 2. Те же файлы корпуса, что видит живой скан.
    copied = 0
    for rel in files:
        source = LIVE / rel
        target = SANDBOX / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied += 1
    print(f"файлов корпуса скопировано: {copied}")

    # 3. Конфиг песочницы: тот же, но root — песочница.
    text = (LIVE / "config" / "ragraf.yaml").read_text(encoding="utf-8")
    lines = []
    for line in text.splitlines():
        if line.startswith("root:"):
            lines.append(f"root: {SANDBOX.as_posix()}")
        else:
            lines.append(line)
    CONFIG.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"конфиг песочницы: {CONFIG}")

    # 4. Контрольный скан песочницы тем же кодом.
    peer = config_mod.load(str(CONFIG))
    peer_scan = corpus.scan(peer)
    peer_files = [item.path for item in peer_scan.files]
    same = set(peer_files) == set(files)
    print(f"скан песочницы: {len(peer_files)} файлов, множество совпадает: {same}")
    if not same:
        extra = sorted(set(peer_files) - set(files))[:5]
        missing = sorted(set(files) - set(peer_files))[:5]
        print(f"  лишние: {extra}")
        print(f"  пропущены: {missing}")
        return 1
    print(f"сумма корпуса песочницы: {peer_scan.corpus_hash[:16]}… "
          f"(у живой ревизии {str(cfg and '') or ''})")
    size = sum(f.stat().st_size for f in SANDBOX.rglob("*") if f.is_file())
    print(f"размер песочницы: {round(size / 1_048_576, 1)} МБ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
