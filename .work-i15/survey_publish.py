"""Разведка публикации: что добавится, что изменится, что УДАЛИТСЯ.

Ничего не отправляет и не меняет: клон читается, сравнение считается по байтам.
Нужна потому, что публикация заменяет дерево ветки целиком, а удаление файлов
владельца без прямого указания запрещено (§10.9). Список удаляемого печатается
целиком — по нему принимается решение, а не по числу.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BYTE_SAFE = ["-c", "core.autocrlf=false", "-c", "core.eol=lf"]


def hashes(root: Path) -> dict[str, str]:
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*") if path.is_file() and ".git" not in path.parts}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tree", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--branch", default="main")
    parser.add_argument("--show", type=int, default=30)
    args = parser.parse_args()

    tree = Path(args.tree)
    work = Path(tempfile.mkdtemp(prefix="ragraf-survey-"))
    clone = work / "repo"
    try:
        subprocess.run(["git", *BYTE_SAFE, "clone", "--branch", args.branch,
                        "--single-branch", args.repo, str(clone)],
                       check=True, capture_output=True, text=True)
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(clone),
                              capture_output=True, text=True).stdout.strip()[:12]
        repo_files = hashes(clone)
        build_files = hashes(tree)
        added = sorted(set(build_files) - set(repo_files))
        removed = sorted(set(repo_files) - set(build_files))
        changed = sorted(name for name in set(build_files) & set(repo_files)
                         if build_files[name] != repo_files[name])
        print(f"{args.repo} @ {head}: в ветке {len(repo_files)} файлов, в сборке {len(build_files)}")
        print(f"  добавится: {len(added)}; изменится: {len(changed)}; УДАЛИТСЯ: {len(removed)}")
        for label, items in (("УДАЛИТСЯ", removed), ("ДОБАВИТСЯ", added), ("ИЗМЕНИТСЯ", changed)):
            if not items:
                continue
            print(f"\n{label} ({len(items)}):")
            for name in items[: args.show]:
                print(f"  {name}")
            if len(items) > args.show:
                print(f"  … ещё {len(items) - args.show}")
        if removed:
            print("\nВНИМАНИЕ: удаление файлов ветки требует согласия владельца (§10.9)")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
