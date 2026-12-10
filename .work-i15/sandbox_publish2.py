"""Репетиция: публикация обязана ОТКАЗАТЬ, если git не видит файл сборки.

Три сценария на одном механизме:
  1. в публикуемом дереве `.gitignore` исключает файл, который есть в сборке →
     ОТКАЗ, ничего не отправлено; приманки целы;
  2. тот же случай с объявленным исключением (`!путь`) → успех, файл в коммите;
  3. обычный случай → коммит побайтово равен сборке, приманки исчезли, сосед цел.

Сценарий 1 — тот самый дефект, который первый боевой прогон пропустил, потому что
проверка смотрела на диск.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(tempfile.mkdtemp(prefix="ragraf-publish-cases-"))
PUBLISH = str(Path(__file__).with_name("publish.py"))


def run(args, cwd=None, check=True):
    proc = subprocess.run(args, cwd=None if cwd is None else str(cwd),
                          capture_output=True, text=True, encoding="utf-8")
    if check and proc.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} → {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
    return proc


def digest(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and ".git" not in p.parts}


def make_case(name: str, gitignore: str) -> tuple[Path, Path, Path]:
    case = ROOT / name
    build, seed, neighbour = case / "build", case / "seed", case / "НЕ-ТРОГАТЬ"
    (build / "tests/fixtures/proj/config").mkdir(parents=True)
    (build / "README.md").write_bytes(b"# RAGRAF\n")
    (build / ".gitignore").write_bytes(gitignore.encode("utf-8"))
    (build / "tests/fixtures/proj/config/app.local.php").write_bytes(b"<?php return [];\n")
    seed.mkdir(parents=True)
    (seed / "README.md").write_bytes(b"# staryj\n")
    (seed / ".gitignore").write_bytes(b"config/\n")
    neighbour.mkdir(parents=True)
    (neighbour / "vazhnoe.txt").write_bytes(b"ne tronut\n")
    origin = case / "origin.git"
    run(["git", "init", "--bare", "-b", "main", str(origin)])
    run(["git", "init", "-b", "main"], seed)
    run(["git", "add", "-A"], seed)
    run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "seed"], seed)
    run(["git", "remote", "add", "origin", str(origin)], seed)
    run(["git", "push", "origin", "main"], seed)
    return build, origin, neighbour


def head(origin: Path) -> str:
    return run(["git", "--git-dir", str(origin), "rev-parse", "main"]).stdout.strip()


def main() -> int:
    report = []

    # 1. Отказ: правило `config/` съедает файл сборки
    build, origin, neighbour = make_case("case1", "config/\n")
    before = head(origin)
    nhash = digest(neighbour)
    refused = run([sys.executable, PUBLISH, "--tree", str(build), "--repo", str(origin),
                   "--message", "case1"], check=False)
    report.append(("игнорируемый файл сборки — ОТКАЗ",
                   refused.returncode == 1 and "не войдут в коммит" in refused.stdout,
                   refused.stdout.strip().splitlines()[-2:] if refused.stdout else ""))
    report.append(("после отказа ветка не изменилась", head(origin) == before, head(origin)[:12]))
    report.append(("приманка-сосед цела", digest(neighbour) == nhash, "—"))

    # 2. Успех при объявленном исключении
    build, origin, neighbour = make_case(
        "case2", "config/\n!tests/fixtures/proj/config/\n!tests/fixtures/proj/config/app.local.php\n")
    passed = run([sys.executable, PUBLISH, "--tree", str(build), "--repo", str(origin),
                  "--message", "case2"], check=False)
    clone = ROOT / "case2" / "check"
    run(["git", "clone", str(origin), str(clone)])
    committed = digest(clone)
    report.append(("объявленное исключение — публикация прошла", passed.returncode == 0,
                   passed.stdout.strip().splitlines()[-1:] or passed.stderr.strip()[:120]))
    report.append(("коммит побайтово равен сборке", committed == digest(build),
                   f"{len(committed)} файлов"))
    report.append(("фикстура в коммите",
                   "tests/fixtures/proj/config/app.local.php" in committed, "—"))

    # 3. Повторный прогон: публиковать нечего
    again = run([sys.executable, PUBLISH, "--tree", str(build), "--repo", str(origin),
                 "--message", "case3"], check=False)
    report.append(("повторный прогон не создаёт пустой коммит",
                   again.returncode == 0 and "публиковать нечего" in again.stdout,
                   again.stdout.strip().splitlines()[-1:]))

    for label, ok, detail in report:
        print(f"  [{'OK ' if ok else 'FAIL'}] {label} — {detail}")
    failed = [label for label, ok, _ in report if not ok]
    print(f"\nрепетиция: проверок {len(report)}, провалов {len(failed)}")
    if failed:
        print("ПРОВАЛЫ:", failed)
        return 1
    shutil.rmtree(ROOT, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
