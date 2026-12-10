# -*- coding: utf-8 -*-
"""Подсадки этапа 3: сломать каждое утверждение набора операций по очереди.

Проверка, которая зеленеет всегда, ничего не проверяет. После зелёного прогона в
код вносится дефект — ровно тот класс, который утверждение закрывает, — набор
запускается, число провалов записывается, файл возвращается из резервной копии.

Запуск: python mutations3.py [--only M2]
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = Path(tempfile.gettempdir()) / "ragraf-docgraph-backups" / "mutations3"
TEST = "tests/test_docgraph_ops.py"

MUTATIONS: dict[str, dict] = {
    "M1": {
        "property": "2. Адрес у каждого факта",
        "files": {
            # Адрес перестаёт требоваться: факт без адреса выдаётся как обычный.
            # Это и есть дефект «ответ без адреса», ради которого слой заведён.
            "src/ragraf/docgraph_ops.py": [(
                '                if not citation["path"] or not citation["start_line"]:\n'
                "                    rejected += 1\n                    continue\n",
                "                pass\n",
            )],
        },
    },
    "M2": {
        "property": "3. Пределы отклоняются с кодом",
        "files": {
            "src/ragraf/docgraph_ops.py": [(
                "    value = DEFAULT_LIMIT if limit is None else int(limit)\n"
                "    if value < 1 or value > MAX_LIMIT:\n",
                "    value = DEFAULT_LIMIT if limit is None else min(int(limit), MAX_LIMIT)\n"
                "    if False:\n",
            ), (
                "    value = DEFAULT_DEPTH if depth is None else int(depth)\n"
                "    if value < 1 or value > MAX_DEPTH:\n",
                "    value = DEFAULT_DEPTH if depth is None else min(int(depth), MAX_DEPTH)\n"
                "    if False:\n",
            )],
        },
    },
    "M3": {
        "property": "4. Гейт изданий",
        "files": {
            # Возможность переводится в community: гейт исчезает, и отказ под
            # Community перестаёт быть отказом — именно тот дефект, который
            # утверждение обязано ловить.
            "src/ragraf/edition_baseline.json": [(
                '      "name": "doc-graph",',
                '      "name": "doc-graph",'
            ), (
                '"edition": "pro",\n      "status": "shipped",\n      "operations": [\n'
                '        "entity_neighbors",',
                '"edition": "community",\n      "status": "shipped",\n'
                '      "operations": [\n        "entity_neighbors",',
            )],
        },
    },
    "M4": {
        "property": "5. Совпадение инструментов, описаний и обработчиков",
        "files": {
            "src/ragraf/mcp_server.py": [(
                '    "ragraf_doc_relations": {\n        "title": "Связи документов',
                '    "ragraf_doc_relations_hidden": {\n        "title": "Связи документов',
            )],
        },
    },
    "M5": {
        "property": "6. Проход закрыт той же возможностью, что и чтение",
        "files": {
            "src/ragraf/edition.py": [(
                "    if name in state.features:\n        return \"\"\n",
                "    if True:\n        return \"\"\n",
            )],
        },
    },
    "M6": {
        "property": "1. Пустой слой отвечает причиной, а не пустым списком",
        "files": {
            "src/ragraf/facade.py": [(
                '        if not state.get("built"):\n'
                '            env.found = False\n'
                '            env.error = str(state.get("reason") or "слой документного графа пуст")\n',
                '        if False:\n'
                '            env.found = False\n'
                '            env.error = str(state.get("reason") or "слой документного графа пуст")\n',
            )],
        },
    },
}


def run_test() -> tuple[int, list[str], str]:
    result = subprocess.run([sys.executable, TEST], cwd=str(REPO),
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=1800)
    text = (result.stdout or "") + (result.stderr or "")
    fails = [line.strip() for line in text.splitlines() if "[FAIL]" in line]
    match = re.search(r"провалено:?\s*(\d+)", text)
    return (int(match.group(1)) if match else -1), fails, text


def main() -> int:
    only = ""
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1]

    print("=" * 78)
    print("ЭТАЛОН: набор на неизменённом коде")
    print("=" * 78)
    baseline, fails, text = run_test()
    print(f"  провалов: {baseline}")
    if baseline != 0:
        print("  эталон не зелёный — разбор нужен до подсадок:")
        for line in (fails or text.strip().splitlines()[-5:]):
            print(f"    {line}")
        return 1

    BACKUP.mkdir(parents=True, exist_ok=True)
    rows: list[tuple[str, str, int]] = []
    for name, spec in MUTATIONS.items():
        if only and name != only:
            continue
        kept: list[tuple[Path, Path]] = []
        try:
            for relative, edits in spec["files"].items():
                path = REPO / relative
                keep = BACKUP / f"{name}-{path.name}"
                shutil.copy2(path, keep)
                kept.append((path, keep))
                content = path.read_text(encoding="utf-8")
                for old, new in edits:
                    if content.count(old) != 1:
                        raise SystemExit(f"{name}: {relative}: вхождений "
                                         f"{content.count(old)} (нужно одно)")
                    content = content.replace(old, new, 1)
                path.write_text(content, encoding="utf-8", newline="\n")
            print()
            print("=" * 78)
            print(f"{name}: {spec['property']}")
            print(f"  подсадка в {', '.join(spec['files'])}")
            print("=" * 78)
            failed, fails, _ = run_test()
            print(f"  провалов: {failed}")
            for line in fails:
                print(f"    {line}")
            rows.append((name, spec["property"], failed))
        finally:
            for path, keep in kept:
                shutil.copy2(keep, path)
            print(f"  код возвращён (копии — {BACKUP})")

    print()
    print("=" * 78)
    print("СВОДКА ПОДСАДОК ЭТАПА 3")
    print("=" * 78)
    for name, prop, failed in rows:
        verdict = "ловится" if failed > 0 else "НЕ ЛОВИТСЯ"
        print(f"  {name}: провалов {failed} — {verdict}; {prop}")
    return 0 if all(failed > 0 for _n, _p, failed in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
