# -*- coding: utf-8 -*-
"""X21: проверяльщик на синтетической поставке с отчётом — не считает его мусором."""
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(".").resolve()
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools" / "release"))
from ragraf import store, pin as pin_mod  # noqa: E402

work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x21-verify-"))
source = work / "src-root"
(source / "community").mkdir(parents=True)
(source / "community" / "README.md").write_text("# demo\n", encoding="utf-8")
(source / "src" / "ragraf").mkdir(parents=True)
(source / "src" / "ragraf" / "__init__.py").write_text('__version__ = "0.11.0"\n', encoding="utf-8")
(source / "src" / "ragraf" / "facade.py").write_text(
    'class Facade:\n    """Фасад."""\n\n'
    '    def op_catalog(self):\n        """Каталог корпусов."""\n\n'
    '    def op_route(self):\n        """Маршрут по материалу."""\n', encoding="utf-8")
(source / ".ragraf").mkdir()
conn = store.connect(source / ".ragraf" / "control.sqlite")
store.init_control(conn)
pin_mod.ensure_schema(conn)
conn.close()

manifest = work / "manifest.toml"
manifest.write_text(
    '[release]\nproduct = "DEMO"\nversion = "0.11.0"\n'
    'artifacts = ["checksums.sha256", "ops_pins.json", "RELEASE-REPORT.md"]\n\n'
    '[[include]]\nfrom = "community/README.md"\nto = "README.md"\nkind = "file"\n'
    'why = "проверка сквозной сборки"\n', encoding="utf-8", newline="\n")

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
print("проверяльщик:", check.returncode)
text = (check.stdout or "") + (check.stderr or "")
for line in text.splitlines():
    if "отчёт" in line or "RELEASE" in line or "мусор" in line or "ИТОГ" in line or "FAIL" in line:
        print(" ", line.strip()[:160])
print("последние строки:")
print("\n".join(text.strip().splitlines()[-6:]))
shutil.rmtree(work, ignore_errors=True)
