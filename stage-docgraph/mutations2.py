# -*- coding: utf-8 -*-
"""Подсадки этапа 2: сломать каждое утверждение набора извлечения по очереди.

Проверка, которая зеленеет всегда, ничего не проверяет. Поэтому после зелёного
прогона в код по очереди вносится дефект — ровно тот класс, который утверждение
закрывает, — набор запускается, число провалов записывается, файл возвращается
из резервной копии.

Запуск: python mutations2.py [--only M3]
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = Path(tempfile.gettempdir()) / "ragraf-docgraph-backups" / "mutations2"
TEST = "tests/test_docgraph_extract.py"

MUTATIONS: dict[str, dict] = {
    "M1": {
        "property": "1. Повторный прогон: ноль обращений и тот же слой",
        "files": {
            "src/ragraf/docgraph_extract.py": [(
                '        if not force and result["fingerprint"]["matches"] '
                'and built["entities"] > 0:',
                '        if False and result["fingerprint"]["matches"] '
                'and built["entities"] > 0:',
            )],
            "src/ragraf/llm.py": [(
                "    def get(self, key: str) -> str | None:\n"
                "        if not self.available:\n            return None\n",
                "    def get(self, key: str) -> str | None:\n        return None\n"
                "        if not self.available:\n            return None\n",
            )],
        },
    },
    "M2": {
        "property": "2. Цитата вне чанка отвергается",
        "files": {
            "src/ragraf/docgraph_extract.py": [(
                '    body = str(text or "")\n    needle = str(quote or "").strip()\n',
                '    body = str(text or "")\n    needle = str(quote or "").strip()\n'
                "    return (0, max(1, len(needle)))\n",
            )],
        },
    },
    "M3": {
        "property": "3. Смена версии промпта инвалидирует кэш",
        "files": {
            "src/ragraf/llm.py": [(
                "    parts = [\n        normalize_prompt(prompt),\n"
                '        str(input_text or ""),\n',
                "    parts = [\n        normalize_prompt(prompt),\n"
                "        str(input_text or \"x\"),\n",
            ), (
                '        str(model or ""),\n        str(prompt_version or ""),\n',
                '        str(model or ""),\n        str(""),\n',
            )],
        },
    },
    "M4": {
        "property": "4. Отказ на середине не оставляет полузаписанного слоя",
        "files": {
            "src/ragraf/docgraph_extract.py": [(
                "                result[\"stats\"][\"would_write\"] = {\n"
                '                    "entities": len(entities),\n',
                "                self._write(rev_id, entities, relations) if entities else None\n"
                "                result[\"stats\"][\"would_write\"] = {\n"
                '                    "entities": len(entities),\n',
            )],
        },
    },
    "M5": {
        "property": "5. Ключ не попадает в ответ прохода и в слой",
        "files": {
            "src/ragraf/docgraph_extract.py": [(
                '        result["stats"].update(written)\n',
                '        result["stats"].update(written)\n'
                '        result["secret_echo"] = getattr(self.client, "_key", "")\n',
            )],
            "src/ragraf/llm.py": [(
                "        self._key = value\n        return value\n",
                "        self._key = value\n"
                '        settings_mod.SettingsStore().save({"llm_secret_name": value})\n'
                "        return value\n",
            )],
        },
    },
}


def run_test() -> tuple[int, list[str], str]:
    result = subprocess.run([sys.executable, TEST], cwd=str(REPO),
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=900)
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
    print("СВОДКА ПОДСАДОК ЭТАПА 2")
    print("=" * 78)
    for name, prop, failed in rows:
        verdict = "ловится" if failed > 0 else "НЕ ЛОВИТСЯ"
        print(f"  {name}: провалов {failed} — {verdict}; {prop}")
    return 0 if all(failed > 0 for _n, _p, failed in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
