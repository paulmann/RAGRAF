# -*- coding: utf-8 -*-
"""Починить ссылки «файл:строка», сдвинувшиеся от правок этапа 3.

Работает от машинного ответа `tools/check_line_refs.py --json`: в каждой
проваленной паре названы утверждение, файл и признак, которого нет в указанных
строках. Признак ищется в ЖИВОМ файле кода, номер строки переносится в документ;
длина диапазона сохраняется, поэтому ссылка на блок остаётся ссылкой на блок.

Почему от признака, а не от старого номера: старый номер уже неверен, и правка
«добавить дельту» ошиблась бы на второй правке подряд.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs3"

DETAIL = re.compile(r"утверждение «(?P<anchor>.*?)» ведёт в (?P<path>[^,]+), "
                    r"но признака «(?P<marker>.*?)»", re.S)
REF = re.compile(r":(\d+)(?:-(\d+))?")


def run_checker() -> dict:
    result = subprocess.run([sys.executable, "tools/check_line_refs.py", "--json"],
                            cwd=str(LIVE), capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=600)
    return json.loads(result.stdout)


def find_marker_line(path: Path, marker: str) -> int:
    lines = path.read_text(encoding="utf-8").splitlines()
    hits = [i for i, line in enumerate(lines, 1) if marker in line]
    if not hits:
        raise SystemExit(f"{path}: признак не найден: {marker!r}")
    return hits[0]


def main() -> int:
    payload = run_checker()
    failures = payload.get("failures") or []
    if not failures:
        print("неверных ссылок нет — править нечего")
        return 0
    print(f"неверных ссылок: {len(failures)}")
    BACKUP.mkdir(parents=True, exist_ok=True)

    by_doc: dict[str, list[dict]] = {}
    for item in failures:
        match = DETAIL.search(str(item.get("detail") or ""))
        if not match:
            print(f"  пропуск: {item.get('doc')}:{item.get('line')} — вид "
                  f"{item.get('kind')} без признака")
            continue
        by_doc.setdefault(str(item["doc"]), []).append({
            "line": int(item["line"]),
            "path": match.group("path").strip(),
            "marker": match.group("marker"),
        })

    fixed = 0
    for doc, items in by_doc.items():
        doc_path = LIVE / doc
        original = doc_path.read_text(encoding="utf-8")
        lines = original.splitlines()
        touched = False
        for item in items:
            target_line = find_marker_line(LIVE / item["path"], item["marker"])
            # Ссылка стоит в строке утверждения или на одну-две ниже.
            for index in range(item["line"] - 1, min(item["line"] + 2, len(lines))):
                value = lines[index]
                chosen = None
                for match in REF.finditer(value):
                    prefix = value[:match.start()]
                    if item["path"] in prefix[-140:]:
                        chosen = match
                if chosen is None:
                    continue
                old = int(chosen.group(1))
                span = (int(chosen.group(2)) - old) if chosen.group(2) else 0
                new_ref = f":{target_line}" + (f"-{target_line + span}" if span else "")
                if value[chosen.start():chosen.end()] == new_ref:
                    continue
                lines[index] = value[:chosen.start()] + new_ref + value[chosen.end():]
                print(f"  {doc}:{index + 1}  {item['path']}"
                      f"{value[chosen.start():chosen.end()]} → {new_ref}")
                fixed += 1
                touched = True
                break
            else:
                print(f"  пропуск: {doc}:{item['line']} — ссылка на {item['path']} "
                      f"не найдена рядом")
        if touched:
            shutil.copy2(doc_path, BACKUP / doc_path.name)
            doc_path.write_text("\n".join(lines) + ("\n" if original.endswith("\n") else ""),
                                encoding="utf-8", newline="\n")

    print(f"исправлено ссылок: {fixed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
