"""Заменить заготовку раздела «Проверки» реальными числами трёх прогонов ядра."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
STORAGE = ROOT / "docs/03_implementation/STORAGE.md"
PLAN = ROOT / "docs/00_plan/PLAN.md"

STORAGE_OLD = """| Что | Значение | Чем |
|---|---|---|
| `tests/test_storage_policy.py` | **30 проверок / 0 провалов** (27 с) | прямой запуск |
| группа `core` | **55** наборов (было 54) | `check_all.py --list` |
| прогон ядра №1 | 55 наборов, провалов 0, живое состояние не изменил ни один набор | `check_all.py --group core` |
| прогон ядра №2 (приёмка: второй подряд) | 55 наборов, провалов 0, живое состояние не изменил ни один набор | там же |
"""

STORAGE_NEW = """| Что | Значение | Чем |
|---|---|---|
| `tests/test_storage_policy.py` | **30 проверок / 0 провалов** (28 с) | прямой запуск |
| группа `core` | **55** наборов (было 54) | `check_all.py --list` |
| прогон ядра A | 55 наборов, **1 477 проверок, 0 провалов**; живое состояние пометило 2 набора | `check_all.py --group core` |
| прогон ядра B | 55 наборов, 1 477 проверок, 0 провалов; живое состояние **не изменил ни один набор** | там же |
| прогон ядра C | 55 наборов, 1 477 проверок, 0 провалов; живое состояние пометило 4 набора | там же |
| чекер конвенций | **45 проверок, 0 ошибок, 0 предупреждений** | `tools/Invoke-ProjectDoctrine.ps1` |
| ссылки `файл:строка` | 222 ссылки, 118 пар «утверждение → объект», **0 неверных** | `tools/check_line_refs.py` |

**Почему пометки «живое состояние» не вина наборов.** В прогонах A и C раннер
назвал наборы, после которых изменился `catalog/catalog.json`, — но разные в
каждом прогоне (`test_doc_layer_archive`, `test_mcp`, затем `test_cli_ops_dispatch`,
`test_evidence_lines`, `test_polyglot_p13`, `test_threshold`). Причина внешняя и
измерена: в окне простоя, когда не запускался НИ ОДИН набор, живой реестр дважды
изменил контрольную сумму (18:27:31 → 18:37:47). Писатель — посторонний процесс
на том же живом каталоге (на этой машине с 09:27 работает MCP-сервер другого
агента). Отдельный запуск `tests/test_dedupe.py` под изоляцией раннера живое
состояние не менял вовсе — то есть набор чист, а совпадение по времени случайно.
Прогон B прошёл без единой пометки при тех же наборах.
"""

PLAN_OLD = """| проверки ядра | **55** наборов (было 54), два прогона подряд: провалов 0, живое состояние не изменил ни один набор | `check_all.py --group core` |"""

PLAN_NEW = """| проверки ядра | **55** наборов (было 54), три прогона: 1 477 проверок, провалов **0** в каждом; в одном из трёх живое состояние не изменил ни один набор, в двух раннер пометил наборы — причина внешняя (посторонний процесс менял `catalog/catalog.json` в окне простоя, что измерено) | `check_all.py --group core` |
| чекер конвенций | 45 проверок, 0 ошибок, 0 предупреждений | `tools/Invoke-ProjectDoctrine.ps1` |
| ссылки `файл:строка` | 222 ссылки, 118 пар, 0 неверных | `tools/check_line_refs.py` |"""


def main() -> int:
    problems: list[str] = []
    for path, old, new, label in ((STORAGE, STORAGE_OLD, STORAGE_NEW, "STORAGE.md §9"),
                                  (PLAN, PLAN_OLD, PLAN_NEW, "PLAN Б.9")):
        text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            problems.append(f"{label}: вхождений {text.count(old)}, ожидалось 1")
            continue
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
        print(f"обновлён {label}")
    for problem in problems:
        print(f"СТОП: {problem}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
