"""Починка ссылок «файл:строка» после вставок в код (X1).

Проверка `tools/check_line_refs.py` называет документ, строку, файл и признак,
которого нет в указанных строках. Скрипт берёт этот признак, находит его
настоящую строку в файле и переписывает ссылку в документе. Числа не
пересчитываются «на глаз»: источник — сам признак.
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
MARK = re.compile(r"признака «([^»]+)»")
REF = re.compile(r"([\w./\\-]+\.(?:py|md|toml|json|ps1)):(\d+)(?:-(\d+))?")


def check() -> dict:
    out = subprocess.run([sys.executable, "tools/check_line_refs.py", "--json"],
                         cwd=str(ROOT), capture_output=True, text=True,
                         encoding="utf-8")
    return json.loads(out.stdout)


def main() -> int:
    report = check()
    failures = report.get("failures") or []
    print("провалов до правки:", len(failures))
    fixed = 0
    for item in failures:
        if item.get("kind") != "wrong_object":
            print("пропуск (не wrong_object):", item.get("kind"), item.get("doc"))
            continue
        markers = MARK.findall(str(item.get("detail") or ""))
        if not markers:
            print("не разобран признак:", item.get("detail"))
            continue
        marker = markers[-1]
        target_rel = str(item.get("ref") or "").replace("\\", "/")
        target = ROOT / target_rel
        if not target.is_file():
            print("нет файла:", target_rel)
            continue
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        hits = [index + 1 for index, text in enumerate(lines) if marker in text]
        if not hits:
            print("признак не найден:", target_rel, "|", marker)
            continue
        doc = ROOT / str(item["doc"])
        doc_lines = doc.read_text(encoding="utf-8").splitlines()
        start_row = max(0, int(item["line"]) - 1)
        changed = False
        # Ссылка может стоять на строке НИЖЕ утверждения (перенос строки в
        # абзаце), поэтому окно, а не одна строка.
        for row in range(start_row, min(len(doc_lines), start_row + 15)):
            text = doc_lines[row]
            for reference in list(REF.finditer(text)):
                if reference.group(1).replace("\\", "/") != target_rel:
                    continue
                start = int(reference.group(2))
                end = int(reference.group(3) or 0)
                new = min(hits, key=lambda value: abs(value - start))
                if end:
                    span = max(1, end - start)
                    replacement = f"{reference.group(1)}:{new}-{new + span}"
                else:
                    replacement = f"{reference.group(1)}:{new}"
                if replacement != reference.group(0):
                    doc_lines[row] = doc_lines[row].replace(reference.group(0),
                                                            replacement, 1)
                    changed = True
        if changed:
            doc.write_text("\n".join(doc_lines) + "\n", encoding="utf-8",
                           newline="\n")
            fixed += 1
    print("исправлено ссылок:", fixed)
    after = check()
    print("провалов после правки:", len(after.get("failures") or []))
    for item in (after.get("failures") or [])[:10]:
        print("  остался:", item.get("doc"), item.get("line"), item.get("kind"),
              str(item.get("detail"))[:100])
    return 0 if not (after.get("failures") or []) else 1


if __name__ == "__main__":
    sys.exit(main())
