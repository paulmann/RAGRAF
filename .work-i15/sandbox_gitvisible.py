"""Песочница проверки «файл поставки виден git».

Проверка обязана быть красной на измеренном дефекте и зелёной после исключения —
иначе она ничего не проверяет. Сценарии:

  1. `.gitignore` с правилом `config/` скрывает файл поставки → находка с правилом
     и строкой, код 1;
  2. правило с объявленным исключением (`!путь`) → находок нет, код 0;
  3. приманка: файл, которого в поставке НЕТ, игнорируется — на результат не
     влияет (проверяется поставка, а не всё дерево).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOL = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\tools\check_delivery_visible_to_git.py")
SANDBOX = Path(tempfile.mkdtemp(prefix="ragraf-gitvisible-"))

MANIFEST = """[release]
product = "sandbox"

[[include]]
from = "app.txt"
to = "app.txt"
kind = "file"

[[include]]
from = "tests/fixtures/proj/config/app.local.php"
to = "tests/fixtures/proj/config/app.local.php"
kind = "file"
"""


def build(name: str, gitignore: str) -> Path:
    root = SANDBOX / name
    (root / "tools/release").mkdir(parents=True)
    (root / "tests/fixtures/proj/config").mkdir(parents=True)
    (root / "app.txt").write_bytes(b"app\n")
    (root / "tests/fixtures/proj/config/app.local.php").write_bytes(b"<?php\n")
    (root / "decoy.txt").write_bytes(b"ne postavlyaetsya\n")
    (root / "tools/release/manifest.toml").write_text(MANIFEST, encoding="utf-8")
    (root / ".gitignore").write_text(gitignore, encoding="utf-8")
    return root


def run_tool(root: Path) -> tuple[int, dict]:
    proc = subprocess.run([sys.executable, str(TOOL), "--root", str(root), "--json"],
                          capture_output=True, text=True, encoding="utf-8")
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        payload = {"raw": proc.stdout, "err": proc.stderr}
    return proc.returncode, payload


def main() -> int:
    checks: list[tuple[str, bool, str]] = []

    root1 = build("case1", "config/\n")
    code1, payload1 = run_tool(root1)
    paths1 = [item["path"] for item in payload1.get("failures", [])]
    checks.append(("скрытый файл поставки — находка",
                   code1 == 1 and "tests/fixtures/proj/config/app.local.php" in paths1,
                   f"код {code1}, находки {paths1}"))
    checks.append(("правило названо с файлом и строкой",
                   any(".gitignore:" in item.get("rule", "")
                       for item in payload1.get("failures", [])),
                   str([item.get("rule") for item in payload1.get("failures", [])])))
    checks.append(("видимый файл поставки не в находках",
                   "app.txt" not in paths1, str(paths1)))
    checks.append(("приманка вне поставки не проверяется",
                   "decoy.txt" not in paths1, str(paths1)))

    root2 = build("case2", "config/\n!tests/fixtures/proj/config/\n"
                           "!tests/fixtures/proj/config/app.local.php\n")
    code2, payload2 = run_tool(root2)
    checks.append(("объявленное исключение — зелено",
                   code2 == 0 and payload2.get("ignored") == 0,
                   f"код {code2}, находки {payload2.get('failures')}"))
    checks.append(("осмотрено файлов поставки 2",
                   payload2.get("delivered") == 2, str(payload2.get("delivered"))))

    for label, ok, detail in checks:
        print(f"  [{'OK ' if ok else 'FAIL'}] {label} — {detail}")
    failed = [label for label, ok, _ in checks if not ok]
    print(f"\nпесочница: проверок {len(checks)}, провалов {len(failed)}")
    if failed:
        print("ПРОВАЛЫ:", failed)
        return 1
    shutil.rmtree(SANDBOX, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
