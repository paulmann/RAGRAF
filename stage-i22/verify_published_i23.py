# -*- coding: utf-8 -*-
"""Сверка опубликованных байтов с живым деревом после публикации (этап И23).

Проверяется не «push прошёл», а СОДЕРЖИМОЕ: свежий клон публичного репозитория
сравнивается побайтово с живым деревом по списку файлов, которые этап менял, и
отдельно проверяется, что голова, названная в таблице источников, существует в
истории (иначе ссылки таблицы вели бы в 404).

Запуск: python verify_published_i23.py <живое дерево>
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REMOTE = "https://github.com/paulmann/RAGRAF.git"
FILES = [
    ("README.md", "README.md"),
    ("README.ru.md", "community/README.ru.md"),
    ("README.de.md", "community/README.de.md"),
    ("README.es.md", "community/README.es.md"),
    ("README.hi.md", "community/README.hi.md"),
    ("README.zh.md", "community/README.zh.md"),
    ("docs/03_implementation/translations.json", "docs/03_implementation/translations.json"),
    ("docs/03_implementation/RELEASE-SOURCES.md", "docs/03_implementation/RELEASE-SOURCES.md"),
    ("tools/check_translations.py", "tools/check_translations.py"),
    ("tools/Invoke-ProjectDoctrine.ps1", "tools/Invoke-ProjectDoctrine.ps1"),
    ("tools/release/gate_release.py", "tools/release/gate_release.py"),
    ("tools/check_bom_crlf.py", "tools/check_bom_crlf.py"),
]


def run(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    env["GIT_TERMINAL_PROMPT"] = "0"
    return subprocess.run(args, cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, check=False)


def force_rmtree(path: Path) -> None:
    """Удалить каталог, снимая атрибут «только чтение» (Windows: объекты .git)."""
    import stat

    def on_error(func, target, exc_info):
        try:
            os.chmod(target, stat.S_IWRITE)
            func(target)
        except OSError:
            pass

    shutil.rmtree(path, onerror=on_error)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — живое дерево")
        return 2
    live = Path(sys.argv[1])
    clone = Path(os.environ.get("TEMP", ".")) / "ragraf-verify-i23"
    if clone.exists():
        force_rmtree(clone)
    cloned = run(["git", "clone", "--depth", "50", REMOTE, str(clone)], Path.cwd())
    if cloned.returncode != 0:
        print(f"ОТКАЗ: клон не удался: {cloned.stderr[-300:]}")
        return 1
    head = run(["git", "rev-parse", "HEAD"], clone).stdout.strip()
    print(f"origin/main = {head}")

    problems = 0
    for published_name, live_name in FILES:
        published = clone / published_name
        source = live / live_name
        if not published.is_file() or not source.is_file():
            print(f"ОТКАЗ: {published_name} — нет в "
                  f"{'публикации' if not published.is_file() else 'дереве'}")
            problems += 1
            continue
        left, right = digest(published), digest(source)
        ok = left == right
        print(f"{'совпадает' if ok else 'РАСХОДИТСЯ'}  {published_name}  {left[:12]}  "
              f"{published.stat().st_size} б")
        if not ok:
            problems += 1

    table = (live / "docs/03_implementation/RELEASE-SOURCES.md").read_text(encoding="utf-8")
    named = sorted(set(re.findall(r"blob/([0-9a-f]{40})/", table)))
    print(f"головы в таблице источников: {len(named)}")
    for sha in named:
        exists = run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], clone).returncode == 0
        print(f"  {'есть в истории' if exists else 'НЕТ В ИСТОРИИ'}: {sha}")
        if not exists:
            problems += 1

    print("ИТОГ:", "всё сходится" if problems == 0 else f"расхождений {problems}")
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
