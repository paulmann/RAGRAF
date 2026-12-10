"""Сверка: указатель в AGENTS.md ведёт на ТОТ ЖЕ пароль, что был в файле.

Печатается только вердикт: значения никуда не выводятся (ни в stdout, ни в текст
ошибки). Секрет из старого файла сравнивается с записью хранилища RAGRAF,
которую теперь называет правило.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

RAGRAF = Path(r"C:\AutoClaw\RAGRAF")
PY = RAGRAF / ".venv" / "Scripts" / "python.exe"
NAME = "MySQL root @127.0.0.1:3306"


def old_value(backup: Path) -> str:
    text = backup.read_text(encoding="utf-8")
    match = re.search(r"MySQL 9\.7\.2 \(`root`/([^)\s]+)", text)
    return match.group(1).strip() if match else ""


def vault_value() -> str:
    result = subprocess.run(
        [str(PY), str(RAGRAF / "tools" / "ragraf.py"), "secrets", "reveal", NAME,
         "--reason", "проверка указателя из ~/.dsh/AGENTS.md (пароль вынесен в хранилище)"],
        cwd=RAGRAF, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (result.stdout or "") + "\n" + (result.stderr or "")
    for line in out.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("секрет", "причина", "аудит", "выдан")):
            continue
        if len(stripped) >= 8 and " " not in stripped:
            return stripped
    try:  # на случай JSON-ответа
        data = json.loads(out)
        for key in ("value", "secret", "plaintext"):
            if isinstance(data, dict) and data.get(key):
                return str(data[key])
    except Exception:  # noqa: BLE001
        pass
    return ""


def main() -> int:
    backup = Path(sys.argv[1])
    old = old_value(backup)
    new = vault_value()
    print(f"  [{'OK ' if old else 'FAIL'}] пароль извлечён из копии прежнего файла")
    print(f"  [{'OK ' if new else 'FAIL'}] значение получено из хранилища по имени записи")
    same = bool(old) and old == new
    print(f"  [{'OK ' if same else 'FAIL'}] значения совпадают (печатать их не нужно)")
    if not same:
        print("      ВНИМАНИЕ: правило указывает на запись с другим значением — "
              "нужно указать другую запись хранилища")
    return 0 if same else 1


if __name__ == "__main__":
    raise SystemExit(main())
