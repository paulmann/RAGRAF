# -*- coding: utf-8 -*-
"""X15: адреса пар по замеру — с поиском адреса В ОКНЕ вокруг якоря.

Почему окно: у CONTRACT-PIN якорь пары — заголовок, а адрес стоит в тексте ниже.
Прежний перенос искал адрес только в строке якоря и такие места пропускал.
"""
import importlib.util
import json
import pathlib
import re
import subprocess
import sys

TOOL = pathlib.Path("tools/check_line_refs.py")


def load_pairs():
    spec = importlib.util.spec_from_file_location("clr", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(getattr(module, "PAIRS", ()))


def marker_line(path: str, marker: str) -> int | None:
    target = pathlib.Path(path)
    if not target.is_file():
        return None
    body = target.read_text(encoding="utf-8", errors="replace").splitlines()
    hits = [index + 1 for index, line in enumerate(body) if marker in line]
    return hits[0] if hits else None


def pass_once() -> int:
    pairs = load_pairs()
    tool_text = TOOL.read_text(encoding="utf-8")
    moved = 0
    for pair in pairs:
        doc = pathlib.Path(pair["doc"])
        if not doc.is_file():
            continue
        path = str(pair["path"])
        marker = str(pair["marker"])
        anchor = str(pair["anchor"])
        lines = doc.read_text(encoding="utf-8").splitlines()
        if anchor in lines:
            index = lines.index(anchor)
        else:
            head = anchor[:28]
            hits = [number for number, line in enumerate(lines) if head in line]
            if len(hits) != 1:
                continue
            index = hits[0]
        measured = marker_line(path, marker)
        if measured is None:
            continue
        slug = re.escape(path.replace("\\", "/"))
        target = None
        for offset in (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6, 7, -7, 8):
            number = index + offset
            if not 0 <= number < len(lines):
                continue
            if re.search(slug + r":(\d+)", lines[number]):
                target = number
                break
        if target is None:
            continue
        old_line = lines[target]
        found = re.search(slug + r":(\d+)", old_line)
        if int(found.group(1)) == measured:
            continue
        new_line = old_line[:found.start(1)] + str(measured) + old_line[found.end(1):]
        lines[target] = new_line
        doc.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        for quote in ('"', "'"):
            old_anchor = f"anchor={quote}{old_line}{quote}"
            if old_anchor in tool_text:
                tool_text = tool_text.replace(old_anchor, f"anchor={quote}{new_line}{quote}")
            if old_line == anchor:
                tool_text = tool_text.replace(f"anchor={quote}{anchor}{quote}",
                                              f"anchor={quote}{new_line}{quote}")
        moved += 1
    TOOL.write_text(tool_text, encoding="utf-8", newline="\n")
    return moved


for attempt in (1, 2, 3):
    changed = pass_once()
    result = subprocess.run([sys.executable, "tools/check_line_refs.py", "--json"],
                            capture_output=True, text=True, encoding="utf-8")
    data = json.loads(result.stdout)
    print(f"проход {attempt}: перенесено {changed}, провалов {data['failed']}, пар {data['pairs_failed']}")
    pathlib.Path(f".work/after_x15_{attempt}.json").write_text(result.stdout, encoding="utf-8")
    if not changed:
        break
