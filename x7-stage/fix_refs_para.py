"""Автоперенос адресов: адрес ищется в АБЗАЦЕ утверждения, а не в одной строке.

Проверка привязывает ссылку к абзацу: утверждение — строка с текстом, адреса
могут стоять двумя-тремя строками ниже. Поэтому перенос идёт по абзацу: все
ссылки на целевой путь собираются из абзаца, признаки ищутся в целевом файле,
номера переносятся по порядку (адреса и объекты растут вместе).
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
TOOL = ROOT / "tools" / "check_line_refs.py"
REF = re.compile(r"(?P<path>(?:src|tools|tests|docs|community|enterprise|plugin)/"
                 r"[\w./-]+?\.(?:py|md|toml|json|ps1)):(?P<start>\d+)"
                 r"(?:-(?P<end>\d+))?")
MARKER = re.compile(r"признака «(?P<marker>.+?)» в указанных строках")


def run_check() -> dict:
    result = subprocess.run([sys.executable, str(TOOL), "--json"],
                            cwd=str(ROOT), capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    return json.loads(result.stdout)


def find_line(lines: list[str], marker: str, hint: int) -> int:
    hits = [index + 1 for index, line in enumerate(lines) if marker in line]
    if not hits:
        return 0
    return min(hits, key=lambda item: abs(item - hint))


def paragraph(lines: list[str], anchor: int) -> tuple[int, int]:
    """Границы абзаца вокруг строки `anchor` (1-based, конец не включается)."""
    start = anchor - 1
    while start > 0 and lines[start - 1].strip():
        start -= 1
    end = anchor
    while end < len(lines) and lines[end].strip():
        end += 1
    return start, end


def main() -> int:
    for attempt in range(1, 5):
        data = run_check()
        failures = [item for item in data.get("failures") or []
                    if item.get("kind") == "wrong_object"]
        print(f"[{attempt}] находок: {len(failures)}")
        if not failures:
            return 0
        groups: dict[tuple[str, int, str], list[str]] = {}
        for item in failures:
            match = MARKER.search(str(item.get("detail") or ""))
            path = str(item.get("ref") or "").split(":")[0]
            if not match or not path:
                print(f"[warn] не разобрано: {item}")
                continue
            groups.setdefault((str(item["doc"]), int(item["line"]), path),
                              []).append(match.group("marker"))

        touched = 0
        for (doc, anchor, path), markers in groups.items():
            doc_path = ROOT / doc
            lines = doc_path.read_bytes().decode("utf-8").split("\n")
            target = (ROOT / path).read_bytes().decode("utf-8").split("\n")
            start, end = paragraph(lines, anchor)
            refs: list[tuple[int, re.Match]] = []
            for index in range(start, end):
                for match in REF.finditer(lines[index]):
                    if match.group("path") == path:
                        refs.append((index, match))
            if not refs:
                print(f"[warn] {doc}:{anchor} ссылки на {path} в абзаце нет")
                continue
            numbers = sorted(int(match.group("start")) for _, match in refs)
            resolved = sorted(find_line(target, marker, 1)
                              for marker in markers)
            if len(resolved) < len(numbers):
                resolved = (resolved + numbers)[:len(numbers)]
                resolved = sorted(resolved)
            for (index, match), old_number, new_number in zip(refs, numbers,
                                                              resolved):
                if not new_number or new_number == old_number:
                    continue
                lines[index] = lines[index].replace(
                    match.group(0), f"{path}:{new_number}", 1)
                touched += 1
                print(f"[ok ] {doc}:{index + 1} {match.group(0)} -> "
                      f"{path}:{new_number}")
            doc_path.write_bytes("\n".join(lines).encode("utf-8"))
        print(f"[{attempt}] перенесено: {touched}")
        if not touched:
            print("дальше не переносится: нужен разбор человеком")
            return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
