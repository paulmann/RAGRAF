# -*- coding: utf-8 -*-
"""X21: release.py — --previous в сборку и единый tree_state вместо копии."""
import pathlib

NL = chr(10)


def patch(path: str, pairs: list[tuple[str, str]]) -> None:
    file = pathlib.Path(path)
    text = file.read_text(encoding="utf-8")
    for old, new in pairs:
        if text.count(old) != 1:
            raise SystemExit(f"{path}: якорь не найден один раз: {old.splitlines()[0][:70]}")
        text = text.replace(old, new)
    file.write_text(text, encoding="utf-8", newline=NL)
    print("обновлён", path)


patch("tools/release/release.py", [
    ('''def build(out: Path, source: Path, manifest: Path | None) -> tuple[int, str]:
    """Шаг 1: собрать поставку в `out`."""
    args = ["--out", str(out), "--source", str(source)]
    if manifest is not None:
        args += ["--manifest", str(manifest)]
    return _run("build_release.py", *args)''',
     '''def build(out: Path, source: Path, manifest: Path | None,
          previous: str | None = None) -> tuple[int, str]:
    """Шаг 1: собрать поставку в `out`.

    Прошлый выпуск передаётся сборщику: отчёт в поставке должен знать, что
    изменилось (X21), иначе раздел «изменения» исчез бы из поставки молча.
    """
    args = ["--out", str(out), "--source", str(source)]
    if manifest is not None:
        args += ["--manifest", str(manifest)]
    if previous:
        args += ["--previous", str(previous)]
    return _run("build_release.py", *args)'''),
    ('''    code, output = build(out, source, manifest)
    if code != 0:''',
     '''    code, output = build(out, source, manifest, previous=previous)
    if code != 0:'''),
])
