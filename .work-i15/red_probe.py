"""Красная проба 31-й проверки на живом дереве (обратимо, с восстановлением).

Причина, по которой проба нужна отдельным скриптом: PowerShell-конвейер добавляет
перевод строки в stdin `git check-ignore`, и путь получается с `\\r` на конце —
проверка «не видит» игнор там, где он есть. Python подаёт вход без CR, поэтому
проба делается им, а не строкой в оболочке.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
GITIGNORE = ROOT / ".gitignore"
BACKUP = ROOT / ".ragraf/backup-i15/.gitignore.red-probe"
LINE = "!tests/fixtures/proj/config/app.local.php"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    original = GITIGNORE.read_bytes()
    BACKUP.write_bytes(original)
    print(f"  бэкап: {sha(original)[:12]}")

    text = original.decode("utf-8")
    stripped = "\n".join(line for line in text.splitlines() if line.strip() != LINE) + "\n"
    if stripped == text:
        print("ОТКАЗ: правило-исключение не найдено — проба невозможна")
        return 1
    GITIGNORE.write_bytes(stripped.encode("utf-8"))
    print("  исключение временно снято")
    try:
        tool = ROOT / "tools/check_delivery_visible_to_git.py"
        run = subprocess.run([sys.executable, str(tool)], capture_output=True, text=True,
                             encoding="utf-8")
        print("  --- проверка без исключения ---")
        for line in run.stdout.strip().splitlines():
            print(f"    {line}")
        red = run.returncode == 1 and LINE.lstrip("!") in run.stdout
        print(f"    код {run.returncode}: {'КРАСНАЯ — дефект поймала' if red else 'ЗЕЛЁНАЯ — ложная зелень'}")

        check = subprocess.run(["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-File",
                                str(ROOT / "tools/Invoke-ProjectDoctrine.ps1"),
                                "-Only", "DeliveryVisibleToGit"],
                               capture_output=True, text=True, encoding="utf-8")
        verdict = [line.strip() for line in check.stdout.splitlines()
                   if "delivery files are visible" in line or "скрыт правилом" in line]
        for line in verdict:
            print(f"    чекер: {line}")
        checker_red = "FAIL" in check.stdout
        print(f"    чекер: {'КРАСНЫЙ — дефект пойман' if checker_red else 'ЗЕЛЁНЫЙ — ложная зелень'}")
    finally:
        GITIGNORE.write_bytes(original)
        restored = sha(GITIGNORE.read_bytes()) == sha(original)
        print(f"  восстановлено: {restored}")

    ok = red and checker_red and restored
    print(f"\nкрасная проба: {'OK' if ok else 'ПРОВАЛ'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
