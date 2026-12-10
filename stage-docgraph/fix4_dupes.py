# -*- coding: utf-8 -*-
"""Уборка двойной вставки после неидемпотентного прогона.

Что случилось (замер, а не предположение): скрипт `docs_patch4b.py` проверял
наличие раздела по ПЕРВОЙ строке, а номер раздела вычислялся заново — на втором
прогоне он стал 23, первая строка не совпала, и раздел добавился ещё раз. Строка
навыка вела себя так же: заменяемый текст входит в заменяющий, поэтому проверка
«уже есть» не срабатывала.

Уборка точная: удаляется ровно один лишний раздел плана (строки §23) и ровно одна
пара лишних строк навыка (строки 29–30). Приманки — раздел §22 и исходные строки —
обязаны остаться; это проверяется после правки.
"""

from __future__ import annotations

import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")

PLAN = LIVE / "docs" / "00_plan" / "PLAN.md"
SKILL = LIVE / "docs" / "skills" / "ragraf-core" / "reference" / "operations.md"

SKILL_DUP = (
    "| Поиск по теме, а не по слову | `search` с `mode=docs` | уровень темы: сущности "
    "графа документов с адресами упоминаний, `match_kind=entity`; лексическая выдача не "
    "меняется | смысл найденного: адрес упоминания — факт, тема — совпадение имени |\n"
    "| Только код, без документов | `search` с `mode=code` | материал кода и число "
    "скрытых хитов | ничего о документации |\n"
)


def main() -> int:
    plan_text = PLAN.read_text(encoding="utf-8")
    marker = "\n## 23. Этап 4 плана «Агентские интеграции»: dual-level поиск (01.11.2026)\n"
    count = plan_text.count(marker)
    print(f"PLAN.md: лишних разделов §23 — {count}")
    if count == 1:
        start = plan_text.find(marker)
        plan_text = plan_text[:start].rstrip("\n") + "\n"
        PLAN.write_text(plan_text, encoding="utf-8", newline="\n")
        print("  PLAN.md: §23 удалён, §22 на месте")
    elif count != 0:
        raise SystemExit(f"PLAN.md: ожидалось 0 или 1, найдено {count}")

    skill_text = SKILL.read_text(encoding="utf-8")
    dup = skill_text.count(SKILL_DUP)
    print(f"operations.md: повторов пары строк — {dup}")
    if dup == 2:
        # Удаляется ВТОРОЕ вхождение: первое стоит на своём месте (строки 27–28).
        first = skill_text.find(SKILL_DUP)
        second = skill_text.find(SKILL_DUP, first + len(SKILL_DUP))
        skill_text = skill_text[:second] + skill_text[second + len(SKILL_DUP):]
        SKILL.write_text(skill_text, encoding="utf-8", newline="\n")
        print("  operations.md: вторая пара строк удалена")
    elif dup != 1:
        raise SystemExit(f"operations.md: ожидалось 1 или 2, найдено {dup}")

    # Пост-проверка: приманки целы.
    plan_after = PLAN.read_text(encoding="utf-8")
    skill_after = SKILL.read_text(encoding="utf-8")
    ok = ("## 22. Этап 4 плана" in plan_after
          and "## 23. Этап 4 плана" not in plan_after
          and "| Поиск по смыслу и словам |" in skill_after
          and skill_after.count(SKILL_DUP) == 1)
    print(f"пост-проверка: {'целы' if ok else 'НАРУШЕНО'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
