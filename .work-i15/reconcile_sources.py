"""Таблица источников сверяется с НОВОЙ головой публикации.

После публикации 0.3.1 публичный `main` перестал быть `59ec261`: файлы обвязки
обновлены. Таблица, оставленная на прежней голове, описывает прошлое — это ровно
тот класс расхождения, который проект ловит проверками. Здесь:

  * шапка получает новую голову `main`;
  * для каждой строки хэш «в публичном main» заменяется фактическим, признак
    совпадения выставляется по факту, а не по прежнему тексту;
  * файл, которого в публикации нет, помечается «нет» с причиной в отдельном
    столбце — так его видно, а не спрятано.

Клон публикации читается, ничего не пишется в сеть.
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
ROW = re.compile(r"^\| (community/[^ |]+) \| ([^|]+) \| ([0-9a-f]{64}) \| ([0-9a-f]{64}) \| (да|нет) \| ([^|]+) \|$")
HEADER = re.compile(r"(Публичный\s+`main`\s+на\s+момент\s+сверки:\**\s*`?)([0-9a-f]{40})(`?)")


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
        updated = missing = 0
        for index, line in enumerate(lines):
            match = ROW.match(line)
            if not match:
                continue
            relative, url, published, tree_hash, flag, target = match.groups()
            name = relative.split("/", 1)[1]
            source = clone / name
            if not source.is_file():
                # файла в публикации нет: это факт, а не ошибка записи
                note = "нет в публикации" if "нет в публикации" not in url else url
                lines[index] = f"| {relative} | {note} | {'—':>0}{'0' * 64} | {tree_hash} | нет | {target} |"
                missing += 1
                continue
            actual = hashlib.sha256(source.read_bytes()).hexdigest()
            same = "да" if actual == tree_hash else "нет"
            source_url = f"https://github.com/paulmann/RAGRAF/blob/{head}/{name}"
            lines[index] = f"| {relative} | {source_url} | {actual} | {tree_hash} | {same} | {target} |"
            updated += 1
        text = "\n".join(lines) + "\n"
        text = HEADER.sub(lambda m: f"{m.group(1)}{head}{m.group(3)}", text, count=1)
        TABLE.write_bytes(text.encode("utf-8"))
        print(f"  голова публикации: {head[:12]}")
        print(f"  строк пересчитано: {updated}, отсутствует в публикации: {missing}")
        return 0 if missing == 0 else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
