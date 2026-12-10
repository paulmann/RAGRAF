"""Заморозка репозитория ragraf-pro и теги выпуска.

Решение владельца: публиковать Community и Enterprise, а Pro заморозить. Заморозка
аддитивна — файлы владельца не удаляются (§10.9), добавляется `SUPERSEDED.md` и
шапка в README, чтобы репозиторий не продавал прежнюю раскладку.

Тег `v0.3.1` ставится на ОПУБЛИКОВАННЫЙ коммит (не на локальный): иначе тег
указывал бы на объект, которого на сервере нет.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

OWNER_NAME = "Mikhail Deynekin"
OWNER_EMAIL = "Mikhail@Deynekin.com"
BYTE_SAFE = ["-c", "core.autocrlf=false", "-c", "core.eol=lf"]

SUPERSEDED = """# Репозиторий заморожен: издание Pro сведено с Enterprise

С 26.10.2026 коммерческая поставка **одна** — `RAGRAF Enterprise`. Издание Pro не
исчезло: оно стало **уровнем лицензии** внутри этой поставки.

* переход с Pro на Enterprise **не требует установки**: активируется новый файл
  лицензии, и открытые функции расширяются;
* код платных возможностей в обоих случаях один и тот же — он лежит в пакете
  Enterprise и закрыт подписанной лицензией;
* уровни лицензии: `pro` открывает `quality-loop` и `shared-index`; `enterprise` —
  их же плюс `sso`, `siem-export`, `offline-license`, `attestation`.

Куда идти за пакетом: https://github.com/paulmann/ragraf-enterprise

Этот репозиторий сохраняется как история и не обновляется. Ни один файл из него
не удалён: содержимое ветки остаётся на месте, чтобы ссылки и прежние сборки
продолжали работать.
"""

BANNER = """> **Репозиторий заморожен с 26.10.2026.** Издание Pro сведено с Enterprise и стало
> уровнем лицензии внутри единственной коммерческой поставки — активация лицензии
> расширяет функции без установки. Актуальный пакет:
> https://github.com/paulmann/ragraf-enterprise — подробности в `SUPERSEDED.md`.
"""


def git(args: list[str], cwd: Path | None = None, env: dict | None = None,
        check: bool = True) -> subprocess.CompletedProcess:
    proc = subprocess.run(["git", *args], cwd=None if cwd is None else str(cwd),
                          env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} → {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
    return proc


def owner_env() -> dict:
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    env.update({"GIT_AUTHOR_NAME": OWNER_NAME, "GIT_AUTHOR_EMAIL": OWNER_EMAIL,
                "GIT_COMMITTER_NAME": OWNER_NAME, "GIT_COMMITTER_EMAIL": OWNER_EMAIL,
                "GIT_TERMINAL_PROMPT": "0"})
    return env


def freeze_pro(repo: str) -> int:
    work = Path(tempfile.mkdtemp(prefix="ragraf-freeze-"))
    clone = work / "repo"
    env = owner_env()
    try:
        git([*BYTE_SAFE, "clone", "--branch", "main", "--single-branch", repo, str(clone)], env=env)
        before = git(["rev-parse", "HEAD"], clone).stdout.strip()
        (clone / "SUPERSEDED.md").write_bytes(SUPERSEDED.encode("utf-8"))
        readme = clone / "README.md"
        if readme.is_file():
            text = readme.read_text(encoding="utf-8")
            if "Репозиторий заморожен" not in text:
                readme.write_bytes((BANNER + "\n" + text).encode("utf-8"))
                print("  README.md: добавлена шапка о заморозке (прежний текст ниже)")
            else:
                print("  README.md: шапка уже есть")
        git([*BYTE_SAFE, "add", "-A"], clone, env=env)
        git([*BYTE_SAFE, "commit", "-m",
             "docs: репозиторий заморожен — издание Pro стало уровнем лицензии Enterprise"],
            clone, env)
        signature = git(["log", "-1", "--format=%an <%ae>"], clone).stdout.strip()
        if OWNER_NAME not in signature:
            print(f"ОТКАЗ: подпись {signature}")
            return 1
        head = git(["rev-parse", "HEAD"], clone).stdout.strip()
        pushed = git(["push", "origin", "main"], clone, env, check=False)
        if pushed.returncode != 0:
            print(f"ОТКАЗ отправки: {pushed.stderr.strip()[:300]}")
            return 1
        print(f"  {repo}: {head[:12]} (было {before[:12]}), подпись владельца")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


def tag_release(repo: str, tag: str, message: str) -> int:
    """Тег ставится на опубликованную голову ветки, затем отправляется."""
    work = Path(tempfile.mkdtemp(prefix="ragraf-tag-"))
    clone = work / "repo"
    env = owner_env()
    try:
        git([*BYTE_SAFE, "clone", "--depth", "1", "--branch", "main", repo, str(clone)], env=env)
        head = git(["rev-parse", "HEAD"], clone).stdout.strip()
        existing = git(["ls-remote", "--tags", repo, f"refs/tags/{tag}"], env=env).stdout.strip()
        if existing:
            print(f"  {repo}: тег {tag} уже есть на сервере ({existing.split()[0][:12]})")
            return 0
        git([*BYTE_SAFE, "tag", "-a", tag, "-m", message], clone, env)
        pointed = git(["rev-list", "-n", "1", tag], clone).stdout.strip()
        if pointed != head:
            print(f"ОТКАЗ: тег {tag} указывает на {pointed[:12]}, а голова {head[:12]}")
            return 1
        git(["push", "origin", tag], clone, env)
        remote = git(["ls-remote", "--tags", repo, f"refs/tags/{tag}^{{}}"], env=env).stdout.split()
        print(f"  {repo}: тег {tag} → {head[:12]}; на сервере "
              f"{remote[0][:12] if remote else '—'}")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    if freeze_pro("https://github.com/paulmann/ragraf-pro.git") != 0:
        return 1
    for repo in ("https://github.com/paulmann/RAGRAF.git",
                 "https://github.com/paulmann/ragraf-enterprise.git"):
        if tag_release(repo, "v0.3.1", "RAGRAF 0.3.1 — одна закрытая поставка") != 0:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
