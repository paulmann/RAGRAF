"""Сверка таблицы источников: любая строка, не только community/*.

Причина повторной правки: строка `scripts/install.ps1` осталась на прежней голове,
потому что скрипт сверки искал только префикс `community/`. Файл при этом УЖЕ
совпадает с публикацией (замерено: `f6cee5d8…` в дереве и в `main`) — то есть
таблица врала о расхождении, которого нет.

Правило соответствия: `community/<имя>` → `<имя>` в поставке, прочие пути — как
есть. Строка, которой файла в публикации нет, помечается прямо, а не молча.
"""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
TABLE = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
REPO = "https://github.com/paulmann/RAGRAF.git"
ROW = re.compile(r"^\| (`?[^ |]+`?) \| ([^|]+) \| ([0-9a-f]{64}) \| ([0-9a-f]{64}) \| (да|нет) \| ([^|]+) \|$")
HEADER = re.compile(r"(Публичный\s+`main`\s+на\s+момент\s+сверки:\**\s*`?)([0-9a-f]{40})(`?)")


def published_name(cell: str) -> str:
    name = cell.strip("` ")
    return name.split("/", 1)[1] if name.startswith("community/") else name


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="ragraf-sources-"))
    clone = work / "repo"
    try:
        subprocess.run(["git", "-c", "core.autocrlf=false", "clone", "--depth", "1",
                        "--branch", "main", REPO, str(clone)],
                       check=True, capture_output=True, text=True)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(clone),
                              capture_output=True, text=True).stdout.strip()
        text = TABLE.read_text(encoding="utf-8")
        lines = text.splitlines()
        same = differ = absent = 0
        for index, line in enumerate(lines):
            match = ROW.match(line)
            if not match:
                continue
            relative, _url, _published, tree_hash, _flag, target = match.groups()
            name = published_name(relative)
            source = clone / name
            if not source.is_file():
                lines[index] = (f"| {relative} | нет в публикации | {'0' * 64} | {tree_hash} "
                                f"| нет | {target} |")
                absent += 1
                continue
            actual = hashlib.sha256(source.read_bytes()).hexdigest()
            flag = "да" if actual == tree_hash else "нет"
            same += flag == "да"
            differ += flag == "нет"
            lines[index] = (f"| {relative} | https://github.com/paulmann/RAGRAF/blob/{head}/{name} "
                            f"| {actual} | {tree_hash} | {flag} | {target} |")
        text = "\n".join(lines) + "\n"
        text = HEADER.sub(lambda m: f"{m.group(1)}{head}{m.group(3)}", text, count=1)
        TABLE.write_bytes(text.encode("utf-8"))
        print(f"  голова публикации: {head[:12]}")
        print(f"  совпадает: {same}, расходится: {differ}, нет в публикации: {absent}")
        return 0 if differ == 0 and absent == 0 else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
