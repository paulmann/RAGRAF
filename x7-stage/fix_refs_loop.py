"""Автоперенос адресов по находкам проверки: «номер живой, объект чужой».

Для каждой находки `wrong_object` берётся признак из текста находки, ищется
настоящая строка признака в целевом файле, адрес в документе переносится.
Несколько ссылок одной строки разбираются по порядку номеров, а не на угад.
Цикл повторяется, пока находки не кончатся: перенос одной ссылки сдвигает
разбор следующей.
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
            ref_path = str(item.get("ref") or "").split(":")[0]
            if not match or not ref_path:
                print(f"[warn] не разобрано: {item}")
                continue
            key = (str(item["doc"]), int(item["line"]), ref_path)
            groups.setdefault(key, []).append(match.group("marker"))

        touched = 0
        for (doc, line_number, path), markers in groups.items():
            doc_path = ROOT / doc
            lines = doc_path.read_bytes().decode("utf-8").split("\n")
            line = lines[line_number - 1]
            target = (ROOT / path).read_bytes().decode("utf-8").split("\n")
            refs = [match for match in REF.finditer(line)
                    if match.group("path") == path]
            resolved = sorted((find_line(target, marker, 1) for marker in markers))
            numbers = sorted(int(match.group("start")) for match in refs)
            tasks: list[tuple[int, int]] = []
            if len(refs) == len(markers):
                # Парность по порядку: адреса и объекты растут вместе.
                tasks = list(zip(numbers, resolved))
            else:
                # Числа не совпали: каждый адрес тянем к ближайшему признаку.
                for number in numbers:
                    near = min(resolved, key=lambda item: abs(item - number))
                    tasks.append((number, near))
            new_line = line
            for old_number, new_number in tasks:
                if not new_number or new_number == old_number:
                    continue
                old_ref = f"{path}:{old_number}"
                new_line = new_line.replace(old_ref, f"{path}:{new_number}", 1)
                touched += 1
                print(f"[ok ] {doc}:{line_number} {old_ref} -> "
                      f"{path}:{new_number}")
            if new_line != line:
                lines[line_number - 1] = new_line
                doc_path.write_bytes("\n".join(lines).encode("utf-8"))
        print(f"[{attempt}] перенесено: {touched}")
        if not touched:
            print("дальше не переносится: нужен разбор человеком")
            return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
