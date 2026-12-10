"""Пересчёт объявленных пар «утверждение → объект» и подключение новых документов.

Что делает, по шагам:

1. читает PAIRS из tools/check_line_refs.py;
2. для каждой пары, у которой признак не найден по указанному адресу, ищет
   настоящую строку признака в целевом файле и переносит адрес — И в документе,
   и в объявлении (иначе объявление «протухает» и проверка валит живое дерево);
3. добавляет новые документы в SCOPE и объявляет их ссылки парами: признак
   берётся из целевого файла по адресу (это и есть объект ссылки), поэтому
   следующая правка кода без переноса адреса будет поймана.

Скрипт идемпотентен: второй прогон ничего не меняет и это печатает.
"""

from __future__ import annotations

import importlib.util
import pathlib
import re
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
TOOL = ROOT / "tools" / "check_line_refs.py"
NEW_DOCS = ("docs/03_implementation/STALE-CASCADE.md",
            "docs/03_implementation/QUALITY-TRACES.md",
            "docs/03_implementation/DELIVERY-MAP.md")

REF = re.compile(r"(?P<path>(?:src|tools|tests|docs|community|enterprise|plugin)/"
                 r"[\w./-]+?\.(?:py|md|toml|json|ps1)):(?P<start>\d+)"
                 r"(?:-(?P<end>\d+))?")


def load_tool():
    spec = importlib.util.spec_from_file_location("cline", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def marker_found(lines: list[str], start: int, end: int, marker: str) -> bool:
    if start < 1 or start > len(lines):
        return False
    window = lines[start - 1:max(start, end)]
    return any(marker in line for line in window)


def find_line(lines: list[str], marker: str, hint: int) -> int:
    hits = [index + 1 for index, line in enumerate(lines) if marker in line]
    if not hits:
        return 0
    return min(hits, key=lambda item: abs(item - hint))


def main() -> int:
    module = load_tool()
    pairs = list(module.PAIRS)
    scope = list(module.SCOPE)
    text = TOOL.read_bytes().decode("utf-8")
    docs, tool = {}, {"text": text}
    fixed = 0

    def doc_lines(rel: str) -> list[str]:
        if rel not in docs:
            docs[rel] = (ROOT / rel).read_bytes().decode("utf-8").split("\n")
        return docs[rel]

    def target_lines(rel: str) -> list[str]:
        key = "t:" + rel
        if key not in docs:
            path = ROOT / rel
            docs[key] = (path.read_bytes().decode("utf-8").split("\n")
                         if path.exists() else [])
        return docs[key]

    for pair in pairs:
        doc, anchor = str(pair.get("doc") or ""), str(pair.get("anchor") or "")
        path, marker = str(pair.get("path") or ""), str(pair.get("marker") or "")
        if not (doc and path and marker and anchor):
            continue
        lines = doc_lines(doc)
        index = next((number for number, line in enumerate(lines)
                      if anchor in line), -1)
        if index < 0:
            print(f"[skip] {doc}: утверждение не найдено (проверится отдельно)")
            continue
        line = lines[index]
        target = target_lines(path)
        changed = False
        for match in REF.finditer(line):
            if match.group("path") != path:
                continue
            start = int(match.group("start"))
            end = int(match.group("end") or start)
            if marker_found(target, start, end, marker):
                continue
            true = find_line(target, marker, start)
            if not true:
                print(f"[warn] {doc}:{index + 1} признак «{marker}» в {path} не найден")
                continue
            replacement = f"{path}:{true}"
            old_ref = match.group(0)
            lines[index] = line.replace(old_ref, replacement)
            new_anchor = anchor.replace(old_ref, replacement)
            if tool["text"].count(anchor) == 1:
                tool["text"] = tool["text"].replace(anchor, new_anchor)
            elif tool["text"].count(old_ref) == 1:
                tool["text"] = tool["text"].replace(old_ref, replacement)
            print(f"[ok ] {doc}:{index + 1} {old_ref} -> {replacement}")
            anchor, line = new_anchor, lines[index]
            fixed += 1
            changed = True
        if changed:
            docs[doc] = lines

    # Новые документы: в SCOPE и в объявления.
    additions: list[str] = []
    known_anchors = {(str(item.get('doc')), str(item.get('anchor')),
                      str(item.get('path')), str(item.get('marker')))
                     for item in pairs}
    for rel in NEW_DOCS:
        if rel not in scope:
            scope.append(rel)
        lines = doc_lines(rel)
        for number, line in enumerate(lines, start=1):
            for match in REF.finditer(line):
                path = match.group("path")
                start = int(match.group("start"))
                end = int(match.group("end") or start)
                target = target_lines(path)
                if start < 1 or start > len(target):
                    print(f"[warn] {rel}:{number} адрес вне файла: {match.group(0)}")
                    continue
                marker = target[start - 1].strip()
                if not marker:
                    marker = next((item.strip() for item in target[start - 1:
                                                                  start + 3]
                                   if item.strip()), "")
                if not marker:
                    print(f"[warn] {rel}:{number} пустая строка по адресу")
                    continue
                anchor = line.strip()
                key = (rel, anchor, path, marker[:120])
                if key in known_anchors:
                    continue
                known_anchors.add(key)
                entry = (f'    dict(doc="{rel}",\n'
                         f'         anchor={anchor!r},\n'
                         f'         path="{path}", marker={marker[:120]!r}),\n')
                additions.append(entry)
                print(f"[new] {rel}:{number} -> {path}:{start} "
                      f"({marker[:40]}…)")

    if additions:
        marker = "\n# --- X7: каскад устаревания и трассы сбоев ------------------\nPAIRS = PAIRS + (\n"
        block = marker + "".join(additions) + ")\n"
        tool["text"] = tool["text"].rstrip("\n") + "\n" + block

    if scope != list(module.SCOPE):
        text_scope = tool["text"]
        head = text_scope.split("SCOPE = (", 1)[0]
        tail = text_scope.split(")\n", 1)[1] if ")\n" in text_scope else ""
        body = "SCOPE = (\n" + "".join(f'    "{item}",\n' for item in scope) + ")"
        tool["text"] = head + body + "\n" + tail
        print(f"[ok ] SCOPE: документов {len(scope)}")

    if tool["text"] != text:
        TOOL.write_bytes(tool["text"].encode("utf-8"))
    for rel, lines in docs.items():
        if rel.startswith("t:"):
            continue
        (ROOT / rel).write_bytes("\n".join(lines).encode("utf-8"))

    print(f"[done] перенесено адресов: {fixed}, объявлений добавлено: "
          f"{len(additions)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
