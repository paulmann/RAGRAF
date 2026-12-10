"""И33: сверить ссылки `файл:строка` с новым кодом — тексты и пары проверки."""
from __future__ import annotations

import shutil
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
STAMP = "bak-20261030-stage7"


def patch(rel: str, pairs: list[tuple[str, str]]) -> None:
    path = REPO / rel
    data = path.read_text(encoding="utf-8")
    before = data
    for old, new in pairs:
        count = data.count(old)
        if count != 1:
            raise SystemExit(f"{rel}: ожидалось 1 вхождение, найдено {count}:\n{old[:160]}")
        data = data.replace(old, new)
    if data == before:
        print(f"без изменений: {rel}")
        return
    shutil.copy2(path, path.with_name(path.name + "." + STAMP))
    path.write_text(data, encoding="utf-8", newline="\n")
    print(f"правлен: {rel}")


# 1. PLAN: ссылка на paths.py в строке закрытого этапа (пара «утверждение → объект»).
patch("docs/00_plan/PLAN.md", [
    ("путь состояния выбирает `paths`; живой `catalog/*` не меняется;",
     "путь состояния выбирает `paths` (`src/ragraf/paths.py:57`); живой `catalog/*` не меняется;"),
])

# 2. AGENTS-context: прежний вывод «правка пути настроек не нужна» исправлен замером.
OLD_PARAGRAPH = """**Отсюда важное следствие: правка пути настроек не нужна.** Дефект выглядел очевидным по
коду (`src/ragraf/settings.py:454`), но замером не подтвердился: для установленного пакета
«настройки рядом с установкой» — правильное поведение. Риск остаётся только у наборов
тестов, которые работают из ЖИВОГО дерева с песочными корпусами: они и правда пишут в живой
`catalog/settings.json` (`test_doc_layer_archive.py` меняет режим HTML и лимиты архива). Этот
риск закрыт в самих наборах: снимок файла до прогона и возврат после (`_restore`), плюс
`_drop_tmp` закрывает SQLite-соединения, иначе каталог не удаляется на Windows."""

NEW_PARAGRAPH = """**Отсюда важное следствие, которое пришлось исправить (30.10.2026, этап 7).** Для
установленного пакета «настройки рядом с установкой» — правильное поведение, и в СОБРАННОМ
дереве правка действительно не нужна. Риск оказался ровно там, где был назван: наборы,
работающие из ЖИВОГО дерева с песочными корпусами, писали в живой `catalog/`. Снимок файла до
прогона и возврат после (`_restore`) лечили последствие, а не причину: при падении процесса
след оставался, а `test_ensure` переиспользовал общий каталог `~/_ragraf_ensure_probe` и на
остатке давал 3 из 17 — и это не «12 провалов», а 12 НЕ ЗАПУЩЕННЫХ проверок (ветка `created`
не исполнялась). Теперь путь состояния выбирает `src/ragraf/paths.py:57`: `RAGRAF_CATALOG_DIR`
отводит весь каталог состояния, `RAGRAF_SETTINGS_PATH` — только файл настроек. Наборы работают
в своём каталоге, а `tools/check_all.py` называет набор, изменивший живой `catalog/*`. Разбор с
замерами — `docs/03_implementation/STATE-ISOLATION.md`."""
patch("docs/AGENTS-context.md", [(OLD_PARAGRAPH, NEW_PARAGRAPH)])

# 3. Пары проверки ссылок: два утверждения исчезли, признаки в коде изменились.
patch("tools/check_line_refs.py", [
    ('    dict(doc="docs/AGENTS-context.md",\n'
     '         anchor="**Отсюда важное следствие: правка пути настроек не нужна.**",\n'
     '         path="src/ragraf/settings.py", marker="self.path = path or"),',
     '    dict(doc="docs/AGENTS-context.md",\n'
     '         anchor="**Отсюда важное следствие, которое пришлось исправить (30.10.2026, этап 7).**",\n'
     '         path="src/ragraf/paths.py", marker="def settings_path"),'),
    ('    dict(doc="docs/00_plan/PLAN.md", anchor="| версия | **0.5.0**",',
     '    dict(doc="docs/00_plan/PLAN.md", anchor="| версия | **0.5.3**",'),
    ('    dict(doc="docs/00_plan/PLAN.md", anchor="`SettingsStore()` берёт путь от каталога установки",\n'
     '         path="src/ragraf/settings.py", marker="self.path = path or"),',
     '    dict(doc="docs/00_plan/PLAN.md", anchor="| **7** ✅ закрыт 30.10.2026 |",\n'
     '         path="src/ragraf/paths.py", marker="def settings_path"),'),
])
