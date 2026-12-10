# -*- coding: utf-8 -*-
"""Публикация собранного дерева в paulmann/RAGRAF: клон, замена, коммит, пуш, тег.

Порядок необратим, поэтому шаги разделены:
  1. клон во временный каталог (сеть, ничего не меняет);
  2. замена содержимого рабочего дерева клона на собранное (каталог `.git`
     сохраняется) — это ПЕСОЧНИЦА, пока не сделан push;
  3. сверка набора файлов с публичным `main`: удаления перечисляются, а не
     прощаются (правило §10.9: файлы владельца без указания не удаляются);
  4. коммит от имени владельца, проверка подписи и состава;
  5. только затем push (быстрая отправка, без --force) и тег.

Запуск:
  python publish_i19.py --work <каталог клона> --build <сборка> [--commit] [--push] [--tag v0.4.0]
Без --commit скрипт останавливается после сверки: это и есть репетиция.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REMOTE = "https://github.com/paulmann/RAGRAF.git"
BRANCH = "main"
OWNER_NAME = "Mikhail Deynekin"
OWNER_EMAIL = "Mikhail@Deynekin.com"
MESSAGE = (
    "release: 0.4.0 — брокер секретов в уровне Pro, connectors и fleet в план развития"
)
TAG_MESSAGE = (
    "RAGRAF 0.4.0 — secret-broker как написанная возможность уровня Pro; "
    "connectors и fleet сняты из предмета уровней и названы в плане развития"
)


def run(args: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    env["GIT_TERMINAL_PROMPT"] = "0"
    result = subprocess.run(args, cwd=str(cwd), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", env=env)
    if check and result.returncode != 0:
        print(f"ОТКАЗ: {' '.join(args)}\n{result.stdout}\n{result.stderr}")
        raise SystemExit(1)
    return result


def files_of(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True)
    parser.add_argument("--build", required=True)
    parser.add_argument("--commit", action="store_true")
    parser.add_argument("--push", action="store_true")
    parser.add_argument("--tag")
    parser.add_argument("--message", default=MESSAGE)
    parser.add_argument("--expect-ahead", type=int, default=1)
    args = parser.parse_args()

    work = Path(args.work)
    build = Path(args.build)

    print("=== 1. клон ===")
    if work.exists():
        shutil.rmtree(work)
    run(["git", "clone", REMOTE, str(work)], cwd=Path.cwd())
    head = run(["git", "rev-parse", "origin/main"], cwd=work).stdout.strip()
    print(f"  origin/main = {head}")
    published = files_of(work)
    print(f"  файлов в публичном main: {len(published)}")

    print("=== 2. замена рабочего дерева собранным ===")
    for entry in work.iterdir():
        if entry.name == ".git":
            continue
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()
    shutil.copytree(build, work, dirs_exist_ok=True)
    print(f"  скопировано из сборки: {len(files_of(build))} файлов")

    print("=== 3. сверка набора с публичным main ===")
    built = files_of(work)
    added = sorted(built - published)
    removed = sorted(published - built)
    print(f"  появляется: {len(added)}; исчезает: {len(removed)}")
    for name in added[:10]:
        print(f"    + {name}")
    for name in removed:
        print(f"    - {name}")
    if removed:
        print("  ВНИМАНИЕ: исчезающие файлы перечислены выше — удаление требует решения владельца")
    if (work / ".ragraf").exists():
        print("  ОТКАЗ: в дереве оказался .ragraf — правило .gitignore не сработало")
        return 1

    run(["git", "add", "-A"], cwd=work)
    staged = run(["git", "diff", "--cached", "--name-status"], cwd=work).stdout.splitlines()
    counts: dict[str, int] = {}
    for line in staged:
        counts[line[0]] = counts.get(line[0], 0) + 1
    print(f"  в индексе: {counts}")
    deletions = run(["git", "diff", "--cached", "--diff-filter=D", "--name-only"], cwd=work).stdout.split()
    print(f"  удалений в индексе: {len(deletions)}")
    for name in deletions:
        print(f"    - {name}")

    print("  изменения: " + "; ".join(
        f"{k}={v}" for k, v in sorted(counts.items())))
    if not args.commit:
        print("=== репетиция: коммит не делался ===")
        return 0

    print("=== 4. коммит от имени владельца ===")
    run(["git", "-c", f"user.name={OWNER_NAME}", "-c", f"user.email={OWNER_EMAIL}",
         "commit", "-m", args.message], cwd=work)
    signature = run(["git", "log", "-1", "--format=%an <%ae> | %cn <%ce>"], cwd=work).stdout.strip()
    print(f"  подпись: {signature}")
    if "zwork" in signature.lower() or OWNER_EMAIL not in signature:
        print("  ОТКАЗ: подпись не владельца — публикация остановлена")
        return 1
    new_head = run(["git", "rev-parse", "HEAD"], cwd=work).stdout.strip()
    print(f"  HEAD = {new_head}")
    counts_diff = run(["git", "rev-list", "--left-right", "--count", f"HEAD...origin/{BRANCH}"],
                      cwd=work).stdout.strip()
    print(f"  впереди/позади origin/{BRANCH}: {counts_diff}")
    ahead, behind = (int(x) for x in counts_diff.split())
    if behind:
        print("  ОТКАЗ: истории разошлись — силовая отправка запрещена, нужно решение владельца")
        return 1
    if ahead != args.expect_ahead:
        print(f"  ОТКАЗ: ожидалось {args.expect_ahead} коммитов впереди, а их {ahead}")
        return 1

    print("=== 5. отправка ===")
    if not args.push:
        print("  push не запрошен: остановка после коммита")
        return 0
    run(["git", "push", "origin", f"HEAD:refs/heads/{BRANCH}"], cwd=work)
    print("  push выполнен")
    if args.tag:
        run(["git", "-c", f"user.name={OWNER_NAME}", "-c", f"user.email={OWNER_EMAIL}",
             "tag", "-a", args.tag, "-m", TAG_MESSAGE], cwd=work)
        run(["git", "push", "origin", f"refs/tags/{args.tag}"], cwd=work)
        tag_head = run(["git", "rev-list", "-n", "1", args.tag], cwd=work).stdout.strip()
        print(f"  тег {args.tag} → {tag_head} (совпадает с головой: {tag_head == new_head})")
        if tag_head != new_head:
            print("  ОТКАЗ: тег стоит не на голове выпуска")
            return 1
    remote_head = run(["git", "ls-remote", REMOTE, f"refs/heads/{BRANCH}"], cwd=work).stdout.split()[0]
    print(f"  origin/{BRANCH} после отправки = {remote_head} (совпадает: {remote_head == new_head})")
    return 0 if remote_head == new_head else 1


if __name__ == "__main__":
    sys.exit(main())
