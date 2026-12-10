# -*- coding: utf-8 -*-
"""Подсадки этапа 4: сломать по очереди dual-level и его честность.

Каждая подсадка — класс дефекта, который набор `tests/test_docgraph_search.py`
обязан ловить: тихая подмена режима, хиты без адреса, пустота вместо причины,
платный вызов без кэша, уровень «тема» без издания, `auto`, переставший быть
прежним поведением.

Запуск: python mutations4.py [--only M3]
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = Path(tempfile.gettempdir()) / "ragraf-docgraph-backups" / "mutations4"
TEST = "tests/test_docgraph_search.py"

MUTATIONS: dict[str, dict] = {
    "M1": {
        "property": "уровень «тема» закрыт изданием",
        "files": {
            "src/ragraf/facade.py": [(
                '        denial = edition_mod.feature_denial("doc-graph")\n'
                "        if denial:\n"
                "            degrade(duallevel.DEGRADE_EDITION, denial)\n"
                "            return\n",
                '        denial = edition_mod.feature_denial("doc-graph")\n'
                "        if False:\n"
                "            degrade(duallevel.DEGRADE_EDITION, denial)\n"
                "            return\n",
            )],
        },
    },
    "M2": {
        "property": "деградация названа, а не скрыта",
        "files": {
            "src/ragraf/facade.py": [(
                '            env.extra["degraded"] = {"code": code, "reason": reason, "text": text}\n'
                "            env.limits.append(text)\n",
                "            env.extra[\"degraded\"] = {}\n",
            )],
        },
    },
    "M3": {
        "property": "хит уровня «тема» без адреса не выдаётся",
        "files": {
            "src/ragraf/facade.py": [(
                '                    "locator": first["locator"],\n',
                '                    "locator": "",\n',
            )],
        },
    },
    "M4": {
        "property": "ключи запроса кэшируются (второй запрос не платит)",
        "files": {
            "src/ragraf/llm.py": [(
                "        if self.config.cache_enabled:\n"
                "            hit = self.cache.get(key)\n",
                "        if False:\n"
                "            hit = self.cache.get(key)\n",
            )],
        },
    },
    "M5": {
        "property": "auto остаётся прежним поведением",
        "files": {
            "src/ragraf/facade.py": [(
                '        if mode in ("docs", "themes"):\n'
                "            self._apply_levels(env, rev, query, out, mode=mode, limit=int(limit))\n",
                "        self._apply_levels(env, rev, query, out, mode=mode, limit=int(limit))\n",
            )],
        },
    },
    "M6": {
        "property": "неизвестный режим отклоняется, а не подменяется auto",
        "files": {
            "src/ragraf/facade.py": [(
                '        if not _require_choice(env, "search", "mode", (mode or "auto")):\n'
                "            return env.to_dict()\n",
                "",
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
    print("СВОДКА ПОДСАДОК ЭТАПА 4")
    print("=" * 78)
    for name, prop, failed in rows:
        verdict = "ловится" if failed > 0 else "НЕ ЛОВИТСЯ"
        print(f"  {name}: провалов {failed} — {verdict}; {prop}")
    return 0 if all(failed > 0 for _n, _p, failed in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
