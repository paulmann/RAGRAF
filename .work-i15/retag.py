"""Тег v0.3.1 переносится на новую голову (выпуск менялся после первой отправки).

Тег в git неизменяем: чтобы он указывал на опубликованное состояние, старый тег
удаляется на сервере и ставится заново. Это безопасно для этого выпуска: тег
существовал минуты, и ссылаться на него было нечему. Перед удалением печатается,
куда тег указывал, — действие видно, а не молчаливое.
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
TAG = "v0.3.1"
REPOS = ["https://github.com/paulmann/RAGRAF.git",
         "https://github.com/paulmann/ragraf-enterprise.git"]
BYTE_SAFE = ["-c", "core.autocrlf=false", "-c", "core.eol=lf"]


def git(args, cwd=None, env=None, check=True):
    proc = subprocess.run(["git", *args], cwd=None if cwd is None else str(cwd),
                          env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} → {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
    return proc


def main() -> int:
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    env.update({"GIT_AUTHOR_NAME": OWNER_NAME, "GIT_AUTHOR_EMAIL": OWNER_EMAIL,
                "GIT_COMMITTER_NAME": OWNER_NAME, "GIT_COMMITTER_EMAIL": OWNER_EMAIL,
                "GIT_TERMINAL_PROMPT": "0"})
    for repo in REPOS:
        work = Path(tempfile.mkdtemp(prefix="ragraf-retag-"))
        clone = work / "repo"
        try:
            git([*BYTE_SAFE, "clone", "--branch", "main", "--single-branch", repo, str(clone)], env=env)
            head = git(["rev-parse", "HEAD"], clone).stdout.strip()
            remote_tag = git(["ls-remote", "--tags", repo, f"refs/tags/{TAG}^{{}}"],
                             env=env).stdout.split()
            if remote_tag and remote_tag[0] == head:
                print(f"  {repo}: тег {TAG} уже на голове {head[:12]}")
                continue
            if remote_tag:
                print(f"  {repo}: тег указывал на {remote_tag[0][:12]}, голова {head[:12]} — перенос")
                git(["push", "origin", f":refs/tags/{TAG}"], clone, env)
            # Клон приносит теги, указывающие в историю ветки: локальный тег надо
            # снять, иначе создание отказывает «already exists». Затем он ставится
            # заново на голову и отправляется с --force: имя то же, объект новый.
            git(["tag", "-d", TAG], clone, env, check=False)
            git([*BYTE_SAFE, "tag", "-a", TAG, "-m", "RAGRAF 0.3.1 — одна закрытая поставка"], clone, env)
            pushed = git(["push", "--force", "origin", TAG], clone, env, check=False)
            if pushed.returncode != 0:
                print(f"  ОТКАЗ отправки тега: {pushed.stderr.strip()[:200]}")
                return 1
            check = git(["ls-remote", "--tags", repo, f"refs/tags/{TAG}^{{}}"], env=env).stdout.split()
            ok = bool(check) and check[0] == head
            print(f"  {repo}: тег {TAG} → {head[:12]}; на сервере "
                  f"{check[0][:12] if check else '—'} {'OK' if ok else 'РАСХОЖДЕНИЕ'}")
            if not ok:
                return 1
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
