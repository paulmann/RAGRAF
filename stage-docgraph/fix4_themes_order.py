# -*- coding: utf-8 -*-
"""Порядок проверок в `_apply_levels`: `themes` не требует модели.

Замер, из которого это выросло: `search --mode themes` на живом корпусе отвечал
«dual-level не включён: LLM не настроен», хотя режим тем читает слой и модель ему не
нужна вовсе. Деградация называла не тот ресурс: читатель пошёл бы настраивать
`llm_*`, а ему нужен проход извлечения.

Правило, которое теперь действует: порядок проверок — по ПЕРВОМУ необходимому
ресурсу режима. `docs` начинается с ключей (без них нет уровня темы) и только потом
смотрит слой; `themes` начинается со слоя, потому что модель для него не участвует.

Правка точная: ветвь `themes` переносится выше создания клиента LLM, тело её не
меняется.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = Path.home() / "AppData" / "Local" / "Temp" / "ragraf-docgraph-backups" / "stage4"

#: Ветвь `themes`, стоящая сейчас после проверки модели.
THEMES_OLD = '''            if mode == "themes":
                themes = duallevel.themes_of(conn, rev, limit=limit)
                env.extra["themes"] = themes
                if not themes:
                    degrade("themes_not_built",
                            "слой тем не собран: темы и сводки появляются этапом 5 "
                            "плана «Агентские интеграции и документный граф»")
                return

'''

#: Место, куда она переезжает: сразу после проверки слоя.
LAYER_ANCHOR = '''            if not ready:
                degrade(duallevel.DEGRADE_LAYER, reason)
                return

'''

THEMES_NEW = '''            # Темы читаются из слоя; модель для них не нужна. Поэтому `themes`
            # решается здесь, ДО создания клиента LLM: иначе режим, которому модель
            # не требуется, упирался бы в её настройку и называл не тот ресурс.
            if mode == "themes":
                if not ready:
                    degrade(duallevel.DEGRADE_LAYER, reason)
                    return
                themes = duallevel.themes_of(conn, rev, limit=limit)
                env.extra["themes"] = themes
                if not themes:
                    degrade("themes_not_built",
                            "слой тем не собран: темы и сводки появляются этапом 5 "
                            "плана «Агентские интеграции и документный граф»")
                return

'''

#: Проверка слоя для `docs` остаётся на месте — она обслуживает режим `docs`.
LIB_ANCHOR = '''        # 2. Настройка модели: без неё ключи запроса не извлечь.
'''


def main() -> int:
    path = LIVE / "src" / "ragraf" / "facade.py"
    text = path.read_text(encoding="utf-8")

    if text.count(THEMES_NEW) == 1:
        print("  facade.py: порядок уже исправлен — пропуск")
        return 0
    if text.count(THEMES_OLD) != 1:
        raise SystemExit(f"ветвь themes: вхождений {text.count(THEMES_OLD)} (нужно одно)")
    if text.count(LAYER_ANCHOR) != 1:
        raise SystemExit(f"якорь проверки слоя: вхождений "
                         f"{text.count(LAYER_ANCHOR)} (нужно одно)")
    if text.count(LIB_ANCHOR) != 1:
        raise SystemExit(f"якорь «2. Настройка модели»: вхождений "
                         f"{text.count(LIB_ANCHOR)} (нужно одно)")

    # 1. Убрать ветвь из старого места.
    text = text.replace(THEMES_OLD, "", 1)
    # 2. Поставить её в новое: перед проверкой слоя, которая остаётся для `docs`.
    text = text.replace(
        LAYER_ANCHOR,
        '''            if mode == "themes":
                if not ready:
                    degrade(duallevel.DEGRADE_LAYER, reason)
                    return
                themes = duallevel.themes_of(conn, rev, limit=limit)
                env.extra["themes"] = themes
                if not themes:
                    degrade("themes_not_built",
                            "слой тем не собран: темы и сводки появляются этапом 5 "
                            "плана «Агентские интеграции и документный граф»")
                return

''' + LAYER_ANCHOR,
        1,
    )

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)
    path.write_text(text, encoding="utf-8", newline="\n")
    print("  facade.py: ветвь themes перенесена выше клиента LLM")
    return 0


if __name__ == "__main__":
    sys.exit(main())
