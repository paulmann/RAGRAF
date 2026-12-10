# -*- coding: utf-8 -*-
"""Проверка публикации этапа И25: байты, головы, таблица, состояние переводов.

Проверяется факт, а не сообщение публикатора:
  1. голова `main` равна ожидаемой, и оба коммита этапа существуют в истории;
  2. каждый файл опубликованного дерева побайтово равен сборке (перенос без правки);
  3. опубликованный `README.hi.md` побайтово равен файлу живого дерева;
  4. в опубликованной таблице источников все 23 строки «да», а голова сверки —
     коммит содержания этапа;
  5. состояния переводов в опубликованном `translations.json`: четыре полных, один
     частичный.

Запуск: python verify_published_i25.py <клон main> <сборка>
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
EXPECT_HEAD = "8a84608d8d3992326c04afb02369501e237dfab2"
CONTENT_COMMIT = "9ca6ff422d07705889584316d91b402ba4b3de75"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(args: list[str], cwd: Path) -> str:
    done = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)
    return (done.stdout or "").strip()


def main() -> int:
    clone = Path(sys.argv[1])
    build = Path(sys.argv[2])
    problems = 0

    head = git(["rev-parse", "origin/main"], clone)
    print(f"1. origin/main = {head} (ожидалось {EXPECT_HEAD}) — {'совпадает' if head == EXPECT_HEAD else 'РАСХОЖДЕНИЕ'}")
    problems += 0 if head == EXPECT_HEAD else 1
    for commit, what in ((CONTENT_COMMIT, "содержание"), (EXPECT_HEAD, "таблица на новой голове")):
        kind = git(["cat-file", "-t", commit], clone)
        print(f"   коммит {what}: {commit[:12]}… тип {kind or 'нет'}")
        problems += 0 if kind == "commit" else 1

    published = Path(clone)
    built = {p.relative_to(build).as_posix(): digest(p) for p in build.rglob("*") if p.is_file()}
    wrong = []
    for name, sha in built.items():
        path = published / name
        if not path.is_file() or digest(path) != sha:
            wrong.append(name)
    print(f"2. файлов в сборке {len(built)}, расхождений с опубликованным деревом {len(wrong)}")
    for name in wrong[:10]:
        print(f"   ≠ {name}")
    problems += len(wrong)

    live_hi = digest(LIVE / "community" / "README.hi.md")
    pub_hi = digest(published / "README.hi.md")
    print(f"3. README.hi.md: живое {live_hi[:12]}…, опубликованное {pub_hi[:12]}… — "
          f"{'равны' if live_hi == pub_hi else 'РАСХОЖДЕНИЕ'}")
    problems += 0 if live_hi == pub_hi else 1

    doc = (published / "docs/03_implementation/RELEASE-SOURCES.md").read_text(encoding="utf-8")
    rows = [l for l in doc.splitlines() if l.startswith("| community/")]
    yes = [l for l in rows if l.rstrip().endswith("| " + l.split("|")[-2].strip() + " |") and "| да |" in l]
    print(f"4. строк community/ в опубликованной таблице {len(rows)}, из них «да» {len(yes)}")
    problems += 0 if len(rows) == 23 and len(yes) == 23 else 1
    header_ok = CONTENT_COMMIT in doc
    print(f"   голова сверки {CONTENT_COMMIT[:12]}… в документе: {header_ok}")
    problems += 0 if header_ok else 1

    states = json.loads((published / "docs/03_implementation/translations.json").read_text(encoding="utf-8"))
    full = [s["path"] for s in states["states"] if s["state"] == "full"]
    partial = [s["path"] for s in states["states"] if s["state"] == "partial"]
    print(f"5. полных переводов {len(full)}: {', '.join(Path(p).name for p in full)}")
    print(f"   частичных {len(partial)}: {', '.join(Path(p).name for p in partial)}")
    hi = next(s for s in states["states"] if s["path"] == "community/README.hi.md")
    print(f"   hi: {hi['state']} (версия {hi.get('version')}), образец чисел: {hi['numbers_pattern'][:48]}…")
    problems += 0 if len(full) == 4 and partial == ["community/README.zh.md"] else 1

    print(f"\nотклонений: {problems}")
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
