"""Проверка стража формы команды: старая форма с кавычками обязана не проходить."""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
sys.path.insert(0, str(REPO / "src"))

from ragraf import harness  # noqa: E402

QUOTED = ('"C:\\AutoClaw\\RAGRAF\\.venv\\Scripts\\python.exe" '
          '"C:\\AutoClaw\\RAGRAF\\tools\\harness_gate.py" session-start')
PLAIN = ('C:\\AutoClaw\\RAGRAF\\.venv\\Scripts\\python.exe '
         'C:\\AutoClaw\\RAGRAF\\tools\\harness_gate.py session-start')

old = harness.parse_only(QUOTED)
new = harness.parse_only(PLAIN)
print("старая форма (как в профиле до правки):", old)
print("новая форма (как собирает установщик):", new)
print("страж ловит старую форму:", not old["ok"])
print("новая форма проходит:", new["ok"])

built = harness.safe_command([r"C:\Program Files\PowerShell\7\pwsh.exe",
                              r"C:\AutoClaw\tools\xerj\session-hook.ps1"],
                             launcher_dir=REPO / "harness" / "bin")
print("путь с пробелом →", built["form"], "|", built["command"])
print("разбор:", harness.parse_only(built["command"]))
