"""Публикация: проверка по КОММИТУ, а не по диску, и запрет молчаливой потери.

Измеренный дефект первого боевого прогона: файл сборки
`tests/fixtures/proj/config/app.local.php` попадал в клон, но `.gitignore`
(правило `config/`) не давал ему войти в коммит. Проверка сравнивала файлы на
диске, поэтому сказала «байты совпадают» — и опубликованное дерево отличалось от
сборки на один файл. Ложный «проверено» хуже отказа.

Что изменено:
  * сравнение идёт с содержимым КОММИТА (`git ls-tree` + `git cat-file`), а не с
    рабочим каталогом;
  * перед коммитом перечисляются файлы сборки, которых git не увидел (игнор или
    пустой каталог), и публикация ОТКАЗЫВАЕТ: молча потерять файл нельзя;
  * добавление идёт с `-A`, а перечисленные файлы — отдельным сообщением, чтобы
    причина была видна оператору, а не скрыта в недрах git.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

OWNER_NAME = "Mikhail Deynekin"
OWNER_EMAIL = "Mikhail@Deynekin.com"
GIT_KEEP = {".git"}
GIT_BYTE_SAFE = ["-c", "core.autocrlf=false", "-c", "core.eol=lf", "-c", "core.safecrlf=false"]


def git(args: list[str], cwd: Path | None = None, env: dict | None = None,
        check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=None if cwd is None else str(cwd),
                          env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} → код {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
    return proc


def disk_hashes(root: Path) -> dict[str, str]:
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*") if path.is_file() and ".git" not in path.parts}


def commit_hashes(clone: Path, env: dict) -> dict[str, str]:
    """Путь → sha256 содержимого КОММИТА (blob читается из хранилища)."""
    listing = git(["ls-tree", "-r", "--name-only", "HEAD"], clone, env).stdout.splitlines()
    result: dict[str, str] = {}
    for name in listing:
        blob = subprocess.run(["git", "cat-file", "blob", f"HEAD:{name}"], cwd=str(clone),
                              env=env, capture_output=True).stdout
        result[name] = hashlib.sha256(blob).hexdigest()
    return result


def replace_tree(clone: Path, source: Path) -> tuple[int, int]:
    removed = copied = 0
    for entry in clone.iterdir():
        if entry.name in GIT_KEEP:
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()
        removed += 1
    for entry in source.iterdir():
        target = clone / entry.name
        if entry.is_dir():
            shutil.copytree(entry, target)
        else:
            shutil.copy2(entry, target)
        copied += 1
    return removed, copied


def publish(tree: Path, repo: str, branch: str, message: str, dry_run: bool) -> int:
    expected = disk_hashes(tree)
    workdir = Path(tempfile.mkdtemp(prefix="ragraf-publish-"))
    clone = workdir / "repo"
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        git([*GIT_BYTE_SAFE, "clone", "--branch", branch, "--single-branch", repo, str(clone)], env=env)
        before = git(["rev-parse", "HEAD"], clone).stdout.strip()
        removed, copied = replace_tree(clone, tree)
        print(f"  замена дерева: удалено {removed}, перенесено {copied}")

        git([*GIT_BYTE_SAFE, "add", "-A"], clone, env=env)
        # Файлы сборки, которых git не увидел: игнор или пустой каталог.
        staged = set(git(["ls-files"], clone, env).stdout.splitlines())
        lost = sorted(set(expected) - staged)
        if lost:
            print(f"ОТКАЗ: {len(lost)} файл(ов) сборки не войдут в коммит — git их не видит.")
            print("  первыми: " + ", ".join(lost[:5]))
            print("  причина обычно в .gitignore публикуемого дерева; правило надо либо "
                  "ослабить объявленным исключением, либо файл убрать из сборки")
            return 1

        if not git(["status", "--porcelain"], clone).stdout.strip():
            print("  изменений нет: публиковать нечего")
            return 0

        commit_env = dict(env)
        commit_env.update({"GIT_AUTHOR_NAME": OWNER_NAME, "GIT_AUTHOR_EMAIL": OWNER_EMAIL,
                           "GIT_COMMITTER_NAME": OWNER_NAME, "GIT_COMMITTER_EMAIL": OWNER_EMAIL})
        git([*GIT_BYTE_SAFE, "commit", "-m", message], clone, commit_env)

        signature = git(["log", "-1", "--format=%an <%ae>"], clone).stdout.strip()
        if OWNER_NAME not in signature:
            print(f"ОТКАЗ: коммит подписан {signature}, а обязан быть подписан владельцем")
            return 1
        parent = git(["log", "-1", "--format=%P"], clone).stdout.strip()
        if parent != before:
            print(f"ОТКАЗ: родитель {parent[:12]} не равен прежней голове {before[:12]}")
            return 1

        committed = commit_hashes(clone, env)
        if committed != expected:
            missing = sorted(set(expected) - set(committed))[:5]
            extra = sorted(set(committed) - set(expected))[:5]
            differ = sorted(n for n in set(expected) & set(committed)
                            if expected[n] != committed[n])[:5]
            print(f"ОТКАЗ: содержимое коммита не равно сборке; нет {missing}, "
                  f"лишнее {extra}, различается {differ}")
            return 1
        print(f"  коммит совпадает со сборкой: {len(committed)} файлов")
        print(f"  подпись: {signature}")
        head = git(["rev-parse", "HEAD"], clone).stdout.strip()
        print(f"  коммит: {head[:12]} (родитель {before[:12]})")

        if dry_run:
            print("  прогон без отправки: --dry-run")
            return 0

        pushed = git(["push", "origin", branch], clone, env, check=False)
        if pushed.returncode != 0:
            print(f"ОТКАЗ отправки (код {pushed.returncode}): {pushed.stderr.strip()[:400]}")
            return 1
        remote = git(["ls-remote", repo, f"refs/heads/{branch}"], env=env).stdout.split()
        print(f"  отправлено: {head[:12]}; на сервере {remote[0][:12] if remote else '—'}")
        if not remote or remote[0] != head:
            print("ОТКАЗ: ветка на сервере не совпала с отправленным коммитом")
            return 1
        return 0
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tree", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--branch", default="main")
    parser.add_argument("--message", required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    return publish(Path(args.tree), args.repo, args.branch, args.message, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
