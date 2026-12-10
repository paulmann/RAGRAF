# -*- coding: utf-8 -*-
"""X21: проверяльщик принимает поставку с отчётом (без ложного «мусора»)."""
import pathlib
import shutil
import subprocess
import sys
import tempfile

NL = chr(10)
REPO = pathlib.Path(".").resolve()
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools" / "release"))
from ragraf import store, pin as pin_mod  # noqa: E402

work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x21-verify2-"))
source = work / "src-root"
(source / "community" / "docs" / "03_implementation").mkdir(parents=True)
(source / "src" / "ragraf").mkdir(parents=True)
(source / ".ragraf").mkdir()
(source / "community" / "README.md").write_text("# demo" + NL, encoding="utf-8", newline=NL)
(source / "community" / "tool.ps1").write_text("#Requires -Version 7.6" + NL + "param()" + NL,
                                               encoding="utf-8", newline=NL)
(source / "community" / "docs" / "03_implementation" / "RELEASE-SOURCES.md").write_text(
    "# Источники" + NL + NL + "Синтетическая поставка для проверки отчёта." + NL,
    encoding="utf-8", newline=NL)
(source / "src" / "ragraf" / "__init__.py").write_text('__version__ = "0.11.0"' + NL,
                                                      encoding="utf-8", newline=NL)
(source / "src" / "ragraf" / "facade.py").write_text(
    'class Facade:' + NL + '    """Фасад."""' + NL + NL
    + '    def op_catalog(self):' + NL + '        """Каталог корпусов."""' + NL + NL
    + '    def op_route(self):' + NL + '        """Маршрут по материалу."""' + NL,
    encoding="utf-8", newline=NL)
conn = store.connect(source / ".ragraf" / "control.sqlite")
store.init_control(conn)
pin_mod.ensure_schema(conn)
conn.close()

manifest = work / "manifest.toml"
manifest.write_text(NL.join([
    '[release]', 'product = "DEMO"', 'version = "0.11.0"',
    'artifacts = ["checksums.sha256", "ops_pins.json", "RELEASE-REPORT.md"]', '',
    '[[include]]', 'from = "community/README.md"', 'to = "README.md"', 'kind = "file"',
    'why = "проверка сквозной сборки"', '',
    '[[include]]', 'from = "community/tool.ps1"', 'to = "tools/tool.ps1"', 'kind = "file"',
    'why = "проверяльщик требует хотя бы один PowerShell-скрипт"', '',
    '[[include]]', 'from = "community/docs/03_implementation/RELEASE-SOURCES.md"',
    'to = "docs/03_implementation/RELEASE-SOURCES.md"', 'kind = "file"',
    'why = "проверяльщик сверяет поставку с описанием источников"', '']),
    encoding="utf-8", newline=NL)

out = work / "out"
build = subprocess.run([sys.executable, str(REPO / "tools/release/build_release.py"),
                        "--out", str(out), "--source", str(source),
                        "--manifest", str(manifest)], capture_output=True, text=True,
                       encoding="utf-8")
print("сборка:", build.returncode)
check = subprocess.run([sys.executable, str(REPO / "tools/release/verify_release.py"),
                        "--tree", str(out), "--source", str(source),
                        "--manifest", str(manifest)], capture_output=True, text=True,
                       encoding="utf-8")
text = (check.stdout or "") + (check.stderr or "")
print("проверяльщик:", check.returncode)
for line in text.splitlines():
    if "FAIL" in line or "нарушений" in line or "файлов в сборке" in line:
        print("  ", line.strip()[:160])
sums = (out / "checksums.sha256").read_text(encoding="utf-8").splitlines()
print("суммы:", len(sums), "| отчёт покрыт:", any("RELEASE-REPORT.md" in line for line in sums))
shutil.rmtree(work, ignore_errors=True)
