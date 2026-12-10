# -*- coding: utf-8 -*-
"""X21: ворота сверяют отчёт с тем же источником, что и сборщик."""
import pathlib

NL = chr(10)
path = pathlib.Path("tools/release/gate_release.py")
text = path.read_text(encoding="utf-8")

pairs = [
    ('''def check_report_artifact(tree: Path, manifest=None,
                          previous: Path | None = None) -> tuple[int, str]:''',
     '''def check_report_artifact(tree: Path, manifest=None, previous: Path | None = None,
                          source: Path | None = None) -> tuple[int, str]:'''),
    ('''        expected = report_mod.render(tree, previous=previous).encode("utf-8")''',
     '''        expected = report_mod.render(tree, previous=previous,
                                     source=source).encode("utf-8")'''),
    ('''    report_code, report_message = check_report_artifact(
        tree, manifest, Path(args.previous).resolve() if args.previous else None)''',
     '''    report_code, report_message = check_report_artifact(
        tree, manifest, Path(args.previous).resolve() if args.previous else None, source)'''),
]
for old, new in pairs:
    if text.count(old) != 1:
        raise SystemExit("якорь не найден один раз: " + old.splitlines()[0][:70])
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline=NL)
print("gate: отчёт сверяется с тем же источником")
