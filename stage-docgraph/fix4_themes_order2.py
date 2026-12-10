# -*- coding: utf-8 -*-
"""`themes` решается ДО проверки модели: темам модель не нужна.

Первый заход перенёс ветвь только выше проверки слоя, а проверка модели осталась
выше — и `--mode themes` по-прежнему отвечал «LLM не настроен». Замер это и показал.
Теперь ветвь стоит сразу после гейта издания и сама открывает слой.

Порядок для `docs` НЕ меняется: модель проверяется раньше слоя намеренно — без
модели слой никогда не наполнится, и это первопричина, а не следствие.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = Path.home() / "AppData" / "Local" / "Temp" / "ragraf-docgraph-backups" / "stage4"

#: Ветвь, стоящая сейчас внутри блока слоя (для `docs` она лишняя).
INSIDE_OLD = '''            ready, reason = duallevel.layer_ready(conn, rev)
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

            if not ready:
'''

INSIDE_NEW = '''            ready, reason = duallevel.layer_ready(conn, rev)
            if not ready:
'''

#: Куда ветвь переезжает: сразу после гейта издания.
EDITION_ANCHOR = '''        # 2. Настройка модели: без неё ключи запроса не извлечь.
'''

THEMES_BLOCK = '''        # 2. Темы: читаются из слоя, модель для них не нужна. Поэтому режим `themes`
        # решается ДО проверки модели: иначе он упирался бы в настройку, которая ему
        # не требуется, и называл бы не тот ресурс (замер: `--mode themes` отвечал
        # «LLM не настроен» при живом слое).
        if mode == "themes":
            themes_conn = duallevel.open_layer(self.cfg)
            try:
                ready, reason = duallevel.layer_ready(themes_conn, rev)
                if not ready:
                    degrade(duallevel.DEGRADE_LAYER, reason)
                    return
                themes = duallevel.themes_of(themes_conn, rev, limit=limit)
                env.extra["themes"] = themes
                if not themes:
                    degrade("themes_not_built",
                            "слой тем не собран: темы и сводки появляются этапом 5 "
                            "плана «Агентские интеграции и документный граф»")
                return
            finally:
                if themes_conn is not None:
                    themes_conn.close()

        # 3. Настройка модели: без неё ключи запроса не извлечь.
'''


def main() -> int:
    path = LIVE / "src" / "ragraf" / "facade.py"
    text = path.read_text(encoding="utf-8")
    for label, needle in (("внутренняя ветвь themes", INSIDE_OLD),
                          ("якорь «2. Настройка модели»", EDITION_ANCHOR)):
        if text.count(needle) != 1:
            raise SystemExit(f"{label}: вхождений {text.count(needle)} (нужно одно)")

    text = text.replace(INSIDE_OLD, INSIDE_NEW, 1)
    text = text.replace(EDITION_ANCHOR, THEMES_BLOCK, 1)
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)
    path.write_text(text, encoding="utf-8", newline="\n")
    print("  facade.py: themes решается до проверки модели")
    return 0


if __name__ == "__main__":
    sys.exit(main())
