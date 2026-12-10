"""Проверка: какая запись хранилища действительно подходит к локальному MySQL.

Печатаются только имена записей и вердикт. Значения не выводятся ни в stdout,
ни в сообщения об ошибке: они передаются драйверу через переменную окружения
MYSQL_PWD (так значение не попадает ни в список процессов, ни в историю).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

RAGRAF = Path(r"C:\AutoClaw\RAGRAF")
PY = RAGRAF / ".venv" / "Scripts" / "python.exe"
MYSQL = Path(r"C:\tools\mysql\current\bin\mysql.exe")
NAMES = ["MySQL root @127.0.0.1:3306", "MySQL root локальный (стенд AutoClaw)"]


def reveal(name: str) -> str:
    result = subprocess.run(
        [str(PY), str(RAGRAF / "tools" / "ragraf.py"), "secrets", "reveal", name,
         "--reason", "сверка указателя в ~/.dsh/AGENTS.md: какой пароль подходит к MySQL"],
        cwd=RAGRAF, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in ((result.stdout or "") + "\n" + (result.stderr or "")).splitlines():
        stripped = line.strip()
        if stripped and " " not in stripped and len(stripped) >= 8:
            return stripped
    return ""


def works(value: str) -> bool:
    env = dict(os.environ)
    env["MYSQL_PWD"] = value
    try:
        result = subprocess.run([str(MYSQL), "-u", "root", "-h", "127.0.0.1", "-P", "3306",
                                 "--default-character-set=utf8mb4", "-N", "-B", "-e", "SELECT 1"],
                                capture_output=True, text=True, env=env, timeout=30)
    except Exception:  # noqa: BLE001
        return False
    return result.returncode == 0 and (result.stdout or "").strip().startswith("1")


def from_backup(backup: Path) -> str:
    text = backup.read_text(encoding="utf-8")
    match = re.search(r"MySQL 9\.7\.2 \(`root`/([^)\s]+)", text)
    return match.group(1).strip() if match else ""


def main() -> int:
    backup = Path(sys.argv[1])
    documented = from_backup(backup)
    print(f"пароль из прежнего AGENTS.md подходит к MySQL: {works(documented)}")
    for name in NAMES:
        value = reveal(name)
        print(f"  запись «{name}»: получена={bool(value)}, подходит к MySQL={works(value)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
