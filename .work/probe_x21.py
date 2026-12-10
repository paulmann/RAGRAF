# -*- coding: utf-8 -*-
"""X21: замер — отчёт в поставке, сверка воротами, детерминизм, суммы."""
import json
import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(".").resolve()
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tools" / "release"))

import gate_release as gate  # noqa: E402
import relcommon as rel  # noqa: E402
import release_report as rep  # noqa: E402
import build_release as builder  # noqa: E402

work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-x21-"))
tree = work / "tree"
tree.mkdir()

pins = {
    "schema": 3, "version": "0.10.0", "ops_total": 1, "tools_total": 1,
    "pin_state": "agreed", "pin_state_ops": "agreed", "pin_state_tools": "agreed",
    "approved_at": "2026-11-01T00:00:00+00:00",
    "ops": {"catalog": "a"}, "tools": {"ragraf_catalog": "b"},
    "samples": {"probes": {}, "pin_state": "none", "changed": 0, "total": 0},
}
(tree / rep.PINS_ARTIFACT).write_text(
    json.dumps(pins, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

report = rep.write(tree)
first = report.read_bytes()
second = rep.write(tree).read_bytes()
print("отчёт:", report.name, len(first), "байт; два рендера равны:", first == second)
print("разбор:", rep.parse(first.decode("utf-8")))

manifest_path = REPO / "tools" / "release" / "manifest.toml"
manifest = rel.load_manifest(manifest_path, REPO)
print("объявлен артефактом:", rep.declared(manifest), "| artifacts:", manifest.artifacts)

print("сверка ворот (годно):", gate.check_report_artifact(tree, manifest, None, None))
report.write_text(report.read_text(encoding="utf-8").replace("0.10.0", "9.99.9"),
                  encoding="utf-8", newline="\n")
print("сверка ворот (подменена версия):", gate.check_report_artifact(tree, manifest, None, None)[0])
rep.write(tree)
report.unlink()
print("сверка ворот (отчёта нет):", gate.check_report_artifact(tree, manifest, None, None)[0])

rep.write(tree)
print("суммы:", builder.write_checksums(tree, sorted({rep.PINS_ARTIFACT, rep.REPORT_ARTIFACT}))
      .read_text(encoding="utf-8").replace("\n", " | ").strip())

shutil.rmtree(work, ignore_errors=True)
