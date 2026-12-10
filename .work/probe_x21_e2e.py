# -*- coding: utf-8 -*-
"""X21: сквозная сборка на синтетическом дереве — отчёт, суммы, сверка ворот."""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(".").resolve()
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools" / "release"))
from ragraf import store, pin as pin_mod  # noqa: E402

work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x21-e2e-"))
source = work / "src-root"
(source / "community").mkdir(parents=True)
(source / "community" / "README.md").write_text("# demo\n", encoding="utf-8")
(source / "src" / "ragraf").mkdir(parents=True)
(source / "src" / "ragraf" / "__init__.py").write_text('__version__ = "0.11.0"\n',
                                                      encoding="utf-8")
(source / "src" / "ragraf" / "facade.py").write_text(
    'class Facade:\n'
    '    """Фасад для сквозной проверки."""\n\n'
    '    def op_catalog(self):\n'
    '        """Каталог корпусов."""\n\n'
    '    def op_route(self):\n'
    '        """Маршрут по материалу."""\n', encoding="utf-8")
(source / ".ragraf").mkdir()
conn = store.connect(source / ".ragraf" / "control.sqlite")
store.init_control(conn)
pin_mod.ensure_schema(conn)
conn.close()

manifest = work / "manifest.toml"
manifest.write_text(
    '[release]\n'
    'product = "DEMO"\n'
    'version = "0.11.0"\n'
    'artifacts = ["checksums.sha256", "ops_pins.json", "RELEASE-REPORT.md"]\n\n'
    '[[include]]\nfrom = "community/README.md"\nto = "README.md"\nkind = "file"\n'
    'why = "проверка сквозной сборки"\n',
    encoding="utf-8", newline="\n")

out = work / "out"
cmd = [sys.executable, str(REPO / "tools" / "release" / "build_release.py"),
       "--out", str(out), "--source", str(source), "--manifest", str(manifest)]
run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
print("код сборки:", run.returncode)
print("\n".join(line for line in run.stdout.splitlines()
               if "отчёт" in line or "описания" in line or "суммы" in line or "FAIL" in line))
if run.returncode != 0:
    print("STDERR:", run.stderr[-800:])
    print("STDOUT:", run.stdout[-1500:])
else:
    print("файлы:", sorted(item.name for item in out.iterdir()))
    sums = (out / "checksums.sha256").read_text(encoding="utf-8").splitlines()
    print("строк в суммах:", len(sums), "| есть отчёт:", any("RELEASE-REPORT" in s for s in sums))
    print("отчёт:\n" + (out / "RELEASE-REPORT.md").read_text(encoding="utf-8"))
    sys.path.insert(0, str(REPO / "tools" / "release"))
    import gate_release as gate  # noqa: E402
    import relcommon as rel  # noqa: E402
    man = rel.load_manifest(manifest, source)
    print("ворота:", gate.check_report_artifact(out, man, None, source))
shutil.rmtree(work, ignore_errors=True)
