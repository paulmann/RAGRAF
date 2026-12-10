"""Диагностика: почему git не считает фикстуру игнорируемой без строки 129.

Вход в `git check-ignore` подаётся из Python (без CR), иначе PowerShell добавляет
`\\r` к пути и ответ всегда «не игнорируется».
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
TARGET = "tests/fixtures/proj/config/app.local.php"


def check(work: Path, pattern_sets: dict[str, str]) -> None:
    meta = work / "meta"
    meta.mkdir()
    for label, content in pattern_sets.items():
        sub = work / "wt"
        if sub.exists():
            for item in sorted(sub.rglob("*"), reverse=True):
                item.unlink() if item.is_file() else item.rmdir()
        else:
            sub.mkdir(parents=True)
        # .gitignore обязан лежать ВНУТРИ рабочего дерева: иначе git его не читает,
        # и проверка выдаёт «ничего не игнорируется» при любом шаблоне.
        (sub / ".gitignore").write_bytes(content.encode("utf-8"))
        (sub / TARGET).parent.mkdir(parents=True, exist_ok=True)
        (sub / TARGET).write_bytes(b"x\n")
        env = {"GIT_DIR": str(meta / "g"), "GIT_WORK_TREE": str(sub),
               "PATH": str(Path(sys.executable).parent) + ";" + (__import__("os").environ.get("PATH") or ""),
               "GIT_CONFIG_NOSYSTEM": "1"}
        subprocess.run(["git", "init", "-q"], cwd=str(sub), env=env, capture_output=True)
        proc = subprocess.run(["git", "check-ignore", "--stdin", "-v"], cwd=str(sub), env=env,
                              input=TARGET + "\n", capture_output=True, text=True)
        print(f"  {label}: код {proc.returncode} | {proc.stdout.strip() or '—'} "
              f"{proc.stderr.strip()[:80]}")


def main() -> int:
    live = (ROOT / ".gitignore").read_text(encoding="utf-8")
    without = "\n".join(line for line in live.splitlines()
                        if line.strip() != "!tests/fixtures/proj/config/app.local.php") + "\n"
    work = Path(tempfile.mkdtemp(prefix="ragraf-giag-"))
    check(work, {
        "только *.local.php": "*.local.php\n",
        "config/ + *.local.php": "config/\n*.local.php\n",
        "живой без строки 129": without,
        "живой целиком": live,
    })
    print(f"  песочница: {work}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
