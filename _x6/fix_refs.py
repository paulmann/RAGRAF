"""Починка ссылок «файл:строка» по замеру, а не по признаку.

Метод: для каждой неудачной пары берётся ЗАМЕТКА из отчёта (`признака «X» в
указанных строках нет`); на строке документа находятся ВСЕ адреса в целевой
файл; правится только тот, где признака действительно нет. Адрес, который уже
верен, не трогается — на одной строке документа бывает несколько адресов, и
правка «первого подходящего» однажды переставила их между утверждениями.

Если неверных адресов на строке больше одного, строка пропускается и печатается:
выбор между ними — решение по смыслу, а не по номеру.
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

out = subprocess.run([sys.executable, str(ROOT / "tools" / "check_line_refs.py"),
                      "--root", str(ROOT), "--json"],
                     capture_output=True, text=True, encoding="utf-8")
data = json.loads(out.stdout)
failures = data.get("failures") or []
print(f"неверных ссылок: {len(failures)}\n")

ADDRESS = re.compile(r"(?P<path>[\w./\\-]+\.(?:py|md|json|toml|rsc)):(?P<line>\d+)(?:-(?P<end>\d+))?")


def target_line(path: str, line: int) -> str:
    full = ROOT / path
    if not full.exists():
        return ""
    lines = full.read_text(encoding="utf-8").splitlines()
    if 1 <= line <= len(lines):
        return lines[line - 1]
    return ""


edits: dict[str, dict[int, str]] = {}
skipped = []

for problem in failures:
    doc = str(problem.get("doc") or "")
    doc_line = int(problem.get("line") or 0)
    target = str(problem.get("ref") or "")
    detail = str(problem.get("detail") or "")
    match = re.search(r"признака «(.+?)»", detail)
    marker = match.group(1) if match else ""
    if not (doc and doc_line and target and marker):
        skipped.append((doc, doc_line, "не разобрано: " + detail[:60]))
        continue
    doc_path = ROOT / doc
    text = doc_path.read_text(encoding="utf-8").split("\n")[doc_line - 1]
    candidates = [m for m in ADDRESS.finditer(text) if m.group("path").replace("\\", "/") == target]
    if not candidates:
        skipped.append((doc, doc_line, f"нет адреса в {target}"))
        continue
    bad = []
    for m in candidates:
        line = int(m.group("line"))
        if marker not in target_line(target, line):
            bad.append(m)
    if len(bad) != 1:
        skipped.append((doc, doc_line, f"кандидатов {len(candidates)}, неверных {len(bad)}"))
        continue
    need = marker
    full = ROOT / target
    hits = [index + 1 for index, line_text in enumerate(
        full.read_text(encoding="utf-8").splitlines()) if need in line_text]
    if not hits:
        skipped.append((doc, doc_line, f"признака нет в файле: {need[:40]}"))
        continue
    old = int(bad[0].group("line"))
    new = min(hits, key=lambda number: abs(number - old))
    new_text = text[:bad[0].start("line")] + str(new) + text[bad[0].end("line"):]
    edits.setdefault(doc, {})[doc_line] = new_text
    print(f"  {doc}:{doc_line}  {target}:{old} → {new}  "
          f"(совпадений признака {len(hits)})")

for doc, per_line in edits.items():
    path = ROOT / doc
    lines = path.read_text(encoding="utf-8").split("\n")
    for number, new_text in per_line.items():
        lines[number - 1] = new_text
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"{doc}: строк исправлено {len(per_line)}")

if skipped:
    print("\nпропущено (решение по смыслу):")
    for doc, line, why in skipped:
        print(f"  {doc}:{line} — {why}")
