"""Разовая проверка нормализации команд хука (не входит в поставку)."""
import importlib.util
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF")
spec = importlib.util.spec_from_file_location("inst", REPO / "tools" / "install_dsh_plugin.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

cases = [
    '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -NoLogo -File x.ps1',
    'C:\\AutoClaw\\RAGRAF\\.venv\\Scripts\\python.exe C:\\x.py hook stop',
    '"npm" run x',
    "plain command without quotes",
]
for case in cases:
    print(f"{case!r}\n  -> {module.normalize_command(case)!r}")
