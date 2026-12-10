"""Перенести адреса по ЗАМЕРУ после сдвига кода в X5.

Читает отчёт `tools/check_line_refs.py --json`, для каждой находки берёт из
описания ожидаемый признак, находит его фактическую строку в целевом файле и
правит в документе ровно тот адрес, который в этот признак не попадает. Адрес
«на глаз» здесь невозможен: числа берутся из замера.
"""

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
MARKER = re.compile(r"признака «(.+?)»")


def load_failures() -> list[dict]:
    done = subprocess.run([sys.executable, "tools/check_line_refs.py", "--json"],
                          cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    try:
        data = json.loads(done.stdout or "{}")
    except json.JSONDecodeError:
        print("не удалось разобрать ответ проверки", done.stdout[:200])
        return []
    return list(data.get("failures") or [])


def marker_line(path: pathlib.Path, marker: str) -> int | None:
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if marker in line:
            return number
    return None


def fix(doc_rel: str, doc_line: int, target_rel: str, marker: str) -> bool:
    doc = ROOT / doc_rel
    target = ROOT / target_rel
    correct = marker_line(target, marker)
    if correct is None:
        print(f"!! {doc_rel}: признак {marker!r} не найден в {target_rel}")
        return False
    lines = doc.read_text(encoding="utf-8").splitlines()
    text = lines[doc_line - 1]
    # Адреса в этой строке: полный путь или продолжение «:NNN».
    pattern = re.compile(
        r"(?P<path>(?:[\w.\-]+/)*[\w.\-]+\.(?:py|md|json|toml|ps1|sql|yaml)):(?P<first>\d+)(?:-(?P<last>\d+))?"
        r"|`:(?P<cont>\d+)(?:-(?P<cont_last>\d+))?`")
    last_path = ""
    changed = False
    pieces = []
    index = 0
    for match in pattern.finditer(text):
        if match.group("path"):
            last_path = match.group("path")
            first = int(match.group("first"))
            last = int(match.group("last") or 0) or first
        else:
            first = int(match.group("cont"))
            last = int(match.group("cont_last") or 0) or first
        if last_path != target_rel:
            continue
        body = target.read_text(encoding="utf-8").splitlines()
        inside = first <= correct <= last and first <= len(body)
        if inside:
            continue
        old = match.group(0)
        new = (f"{last_path}:{correct}" if match.group("path")
               else f"`:{correct}`")
        pieces.append((match.start(), match.end(), old, new))
    for start, end, old, new in reversed(pieces):
        text = text[:start] + new + text[end:]
        changed = True
        print(f"{doc_rel}:{doc_line}  {old} -> {new}  (признак {marker[:40]})")
    if changed:
        lines[doc_line - 1] = text
        doc.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return changed


failures = load_failures()
print(f"находок: {len(failures)}")
for item in failures:
    found = MARKER.search(str(item.get("detail") or ""))
    if not found:
        print(f"!! без признака: {item}")
        continue
    fix(str(item["doc"]), int(item["line"]), str(item["ref"]), found.group(1))
