# -*- coding: utf-8 -*-
"""Подсадки: сломать каждое из пяти утверждений набора и показать, что он падает.

Проверка, которая зеленеет всегда, ничего не проверяет. Поэтому после зелёного
прогона в код по очереди вносится дефект — ровно тот класс, который утверждение
закрывает, — набор запускается, число провалов записывается, файл возвращается
из резервной копии. Если провалов ноль, подсадка бессмысленна и это видно.

Запуск: python mutations.py [--only M3]
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
#: Резервные копии живут ВНЕ дерева: файл в дереве без места в манифесте
#: поставки — находка чекера («пропадёт молча при перестройке дерева»), и это
#: правильно: `.work/` не объявлено удержанным.
BACKUP = Path(tempfile.gettempdir()) / "ragraf-docgraph-backups" / "mutations"
TEST = "tests/test_docgraph_foundation.py"

MUTATIONS: dict[str, dict] = {
    "M1": {
        "property": "1. Нет LLM — нет пустого ответа: collected=false и причина",
        "file": "src/ragraf/docgraph.py",
        "edits": [(
            "    counts = _layer_counts(cfg, rev)\n    integrity = _integrity(cfg, rev)\n",
            '    return {"op": "docgraph_status", "index_rev": rev, "collected": False,\n'
            '            "found": False, "reason": "", "notes": []}\n'
            "    counts = _layer_counts(cfg, rev)\n    integrity = _integrity(cfg, rev)\n",
        )],
    },
    "M2": {
        "property": "2. Отпечаток меняется при смене модели и версии промпта",
        "file": "src/ragraf/docgraph.py",
        "edits": [(
            '        f"model={str(model or \'\').strip()}",\n',
            '        f"model={str(\'\')}",\n',
        )],
    },
    "M3": {
        "property": "3. Повторный вызов с тем же входом не идёт к провайдеру",
        "file": "src/ragraf/llm.py",
        "edits": [(
            "    def get(self, key: str) -> str | None:\n        if not self.available:\n"
            "            return None\n",
            "    def get(self, key: str) -> str | None:\n        return None\n"
            "        if not self.available:\n            return None\n",
        )],
    },
    "M4": {
        "property": "4. Факт без entity_mention не создаётся",
        "file": "src/ragraf/docgraph.py",
        "edits": [
            (
                "    items = _checked_mentions(mentions, what=clean_name)\n",
                "    items = [m for m in (mentions or []) if isinstance(m, Mention)] or [\n"
                "        Mention(chunk_id='-', path='-', start_line=0, end_line=0,\n"
                "                char_start=0, char_end=0, quote='-')]\n",
            ),
            (
                '            " AND m.entity_id = e.entity_id)", (rev_id,)\n',
                '            " AND m.entity_id = e.entity_id) AND 0", (rev_id,)\n',
            ),
        ],
    },
    "M5": {
        "property": "5. Ключ не попадает ни в ответ, ни в файл настроек",
        "file": "src/ragraf/llm.py",
        "edits": [
            (
                "        secret = self._secret()\n        if secret:\n"
                "            # Значение уходит только заголовком и никуда больше.\n"
                '            headers["Authorization"] = f"Bearer {secret}"\n',
                "        secret = self._secret()\n        if secret:\n"
                "            # Значение уходит только заголовком и никуда больше.\n"
                '            headers["Authorization"] = f"Bearer {secret}"\n'
                '            base["secret_echo"] = secret\n',
            ),
            (
                "        self._key = value\n        return value\n",
                "        self._key = value\n"
                '        settings_mod.SettingsStore().save({"llm_secret_name": value})\n'
                "        return value\n",
            ),
        ],
    },
}


def run_test() -> tuple[int, list[str], str]:
    result = subprocess.run([sys.executable, TEST], cwd=str(REPO),
                            capture_output=True, text=True, encoding="utf-8",
                            errors="replace", timeout=900)
    text = (result.stdout or "") + (result.stderr or "")
    fails = [line.strip() for line in text.splitlines() if "[FAIL]" in line]
    # Набор печатает «ИТОГ: пройдено 70, провалено 0» — так же, как остальные
    # наборы проекта: этот формат разбирает и раннер, и доктрина.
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
    if baseline < 0:
        print("  вывод набора не разобран; последние строки:")
        print("    " + (text[-600:].replace("\n", "\n    ") if text else "<пусто>"))
        return 1
    if baseline != 0:
        print("  эталон не зелёный — подсадки бессмысленны, разбор нужен до них")
        for line in fails[:10]:
            print(f"    {line}")
        return 1

    BACKUP.mkdir(parents=True, exist_ok=True)
    rows: list[tuple[str, str, int, list[str]]] = []
    for name, spec in MUTATIONS.items():
        if only and name != only:
            continue
        path = REPO / spec["file"]
        keep = BACKUP / f"{name}-{path.name}"
        shutil.copy2(path, keep)
        try:
            text = path.read_text(encoding="utf-8")
            for old, new in spec["edits"]:
                if text.count(old) != 1:
                    raise SystemExit(f"{name}: подсаживаемый текст встречается "
                                     f"{text.count(old)} раз(а):\n{old[:120]}")
                text = text.replace(old, new, 1)
            path.write_text(text, encoding="utf-8", newline="\n")
            print()
            print("=" * 78)
            print(f"{name}: {spec['property']}")
            print(f"  подсадка в {spec['file']}")
            print("=" * 78)
            failed, fails, _ = run_test()
            print(f"  провалов: {failed}")
            for line in fails:
                print(f"    {line}")
            rows.append((name, spec["property"], failed, fails))
        finally:
            shutil.copy2(keep, path)
            print(f"  код возвращён из {keep.name} (резервные копии — {BACKUP})")

    print()
    print("=" * 78)
    print("СВОДКА ПОДСАДОК")
    print("=" * 78)
    for name, prop, failed, _fails in rows:
        verdict = "ловится" if failed > 0 else "НЕ ЛОВИТСЯ"
        print(f"  {name}: провалов {failed} — {verdict}; {prop}")
    ok = all(failed > 0 for _n, _p, failed, _f in rows)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
