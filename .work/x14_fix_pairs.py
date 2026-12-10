# -*- coding: utf-8 -*-
"""X14 (шаг 3): адреса пар — по замеру, универсально.

Каждая объявленная пара говорит: строка документа (anchor) ведёт в path и там
должен быть marker. Здесь для каждой пары находится СВОЯ строка документа (по
anchor, а если его текст уже сдвинулся — по началу строки), номер заменяется на
измеренную строку marker, и якорь переписывается на новое содержимое.
"""
import importlib.util
import pathlib
import re

TOOL = pathlib.Path("tools/check_line_refs.py")
spec = importlib.util.spec_from_file_location("clr", TOOL)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
pairs = list(getattr(module, "PAIRS", ()))
print("пар объявлено:", len(pairs))

tool_text = TOOL.read_text(encoding="utf-8")
line_cache: dict[tuple[str, str], int] = {}


def marker_line(path: str, marker: str) -> int | None:
    key = (path, marker)
    if key in line_cache:
        return line_cache[key]
    target = pathlib.Path(path)
    if not target.is_file():
        return None
    body = target.read_text(encoding="utf-8", errors="replace").splitlines()
    found = [index + 1 for index, line in enumerate(body) if marker in line]
    if not found:
        return None
    line_cache[key] = found[0]
    return found[0]


changed = 0
for pair in pairs:
    doc = pathlib.Path(pair["doc"])
    if not doc.is_file():
        continue
    path = str(pair["path"])
    marker = str(pair["marker"])
    anchor = str(pair["anchor"])
    lines = doc.read_text(encoding="utf-8").splitlines()
    target_index = None
    if anchor in lines:
        target_index = lines.index(anchor)
    else:
        head = anchor[:28]
        hits = [index for index, line in enumerate(lines) if head in line]
        if len(hits) == 1:
            target_index = hits[0]
    if target_index is None:
        print(f"пропуск (строка не найдена): {pair['doc']} «{anchor[:40]}»")
        continue
    measured = marker_line(path, marker)
    if measured is None:
        print(f"пропуск (признак не найден): {path} «{marker}»")
        continue
    old_line = lines[target_index]
    slug = re.escape(path.replace("\\", "/"))
    found = re.search(slug + r":(\d+)", old_line)
    if not found:
        print(f"пропуск (адреса нет в строке): {pair['doc']}:{target_index + 1}")
        continue
    if int(found.group(1)) == measured:
        continue
    new_line = old_line[:found.start(1)] + str(measured) + old_line[found.end(1):]
    lines[target_index] = new_line
    doc.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    # Якорь пары — точный текст строки, поэтому он переписывается вместе с ней.
    for quote in ('"', "'"):
        old_anchor = f"anchor={quote}{old_line}{quote}"
        if old_anchor in tool_text:
            tool_text = tool_text.replace(old_anchor, f"anchor={quote}{new_line}{quote}")
    changed += 1
    print(f"{pair['doc']}:{target_index + 1} {path}:{found.group(1)} → {measured}")

TOOL.write_text(tool_text, encoding="utf-8", newline="\n")
print("перенесено адресов:", changed)
