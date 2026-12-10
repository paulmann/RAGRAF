# -*- coding: utf-8 -*-
"""Документы этапа 4: контекст агента, журнал плана и навык.

Три места, каждое со своей ролью:

  * `docs/AGENTS-context.md` — раздел этапа: что сделано, чем измерено, где границы;
  * `docs/00_plan/PLAN.md` — журнал этапов, §22;
  * `docs/skills/ragraf-core/reference/operations.md` — строка `search` в таблице
    «что спросить», потому что навык обязан знать про `mode`, иначе агент будет
    спрашивать код там, где нужна тема.

`AGENTS.md` не трогается: файл у предела бюджета (63 520 б при 65 536, чекер
требует запас ≥ 2 000).

Числа поверхности (64 операции, 71 инструмент, 45 проверок) не меняются: режим не
создаёт новой операции. Поэтому `registry_line` пересчитывать не нужно, но итоговая
проверка чисел всё равно выполняется после реиндексации.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = Path.home() / "AppData" / "Local" / "Temp" / "ragraf-docgraph-backups" / "docs4"

CONTEXT_ANCHOR = "\n## Состояние на конец этапа"

CONTEXT_SECTION = """
## Dual-level поиск: два уровня одного запроса (этап 4, 01.11.2026)

`search` получил поле `mode`: `auto` (прежнее поведение), `code` (только материал
кода), `docs` (dual-level), `themes` (темы слоя). Значения закрыты перечнем
(`OP_CHOICES` в фасаде, `MODE_CHOICES` в CLI): опечатка — отказ вызова, а не
подмена `auto`.

**Зачем.** Запрос почти всегда состоит из темы и конкретики. «Как устроена выдача
лицензий» — тема; `licence_file` — термин. Лексика ловит второе и не видит первого:
чанк без слова «лицензирование» всё равно может быть про лицензирование. Замер
регулярного разбора: «слова длиннее трёх символов» давали в `low_level` служебные
слова, и совпадений по ним было больше, чем по делу. Поэтому ключи извлекает модель
(`duallevel.INSTRUCTION`, строгий JSON), а без модели dual-level не включается.

**Что делает уровень «тема».** Сопоставляет ключи с сущностями слоя
(`duallevel.match_entities`), берёт адреса упоминаний из `entity_mention`
(`entity_chunks`) — второго способа адресовать упоминание в проекте нет. Хиты:

| Поле | Значение |
|---|---|
| `match_kind` | `lexical`, `vector`, `entity` — закрытый перечень |
| `match_channels` | какие каналы сработали |
| `matched_entities` | сущности с их собственными адресами и `matched_on` |
| `locator` | `path:start-конец`, только из таблицы упоминаний |

Лексическая выдача не меняется: уровень только ДОБАВЛЯЕТ хиты, порядок прежних
сохраняется (проверено поэлементным сравнением списка). Частичное совпадение имени
требует ключа не короче 4 символов: «api» в «capital» — случайность, а не тема.

**Деградация названа, а не скрыта.** Поле `degraded` = `{code, reason, text}` плюс
строка в `limits`. Коды: `edition` (нужна возможность `doc-graph`, издание pro),
`llm_unavailable` (не настроены `llm_*`), `layer_empty` (слой создан, сущностей нет),
`no_keys` (модель не нашла ни темы, ни терминов), `themes_not_built` (слой тем — этап 5).
Под Community `mode=docs` НЕ отказывает целиком: базовая выдача остаётся, недоступен
только уровень темы (правило «базовая безопасность и поиск бесплатны»).

**Кэш ключей.** Тот же `llm.ResponseCache`; ключ = нормализованный промпт + вход +
модель + версия промпта. Замер: второй запрос отвечен кэшем, обращений к провайдеру —
одно (счётчик транспорта, не время).

**Файлы.** `src/ragraf/duallevel.py` (ключи, сопоставление, адреса, причины);
`src/ragraf/facade.py` (`_apply_levels`, ветви режимов); MCP — `ragraf_search.mode`.
Документ — `docs/03_implementation/DOCGRAPH-SEARCH.md`. Проверки —
`tests/test_docgraph_search.py` (41), подсадки — `stage-docgraph/mutations4.py` (6,
все ловятся).

**Находка процесса.** Первая редакция набора проверяла только функции `duallevel`, и
подсадка «адрес хита заменён на пустую строку» прошла с 0 провалов: набор охранял
библиотеку, а не собранный фасадом ответ. Добавлен раздел 3.5 — фасадный путь с
подменой транспорта клиента; после этого подсадка ловится 1 провалом.

"""

PLAN_ANCHOR = "\n## 22."

PLAN_SECTION = """
## 22. Этап 4 плана «Агентские интеграции»: dual-level поиск (01.11.2026)

Закрыт этап 4 `docs/00_plan/PLAN-AGENT-INTEGRATIONS.md` (§3.4): `search` получает
`mode` = `auto` | `code` | `docs` | `themes`, уровень «тема» строится по сущностям
документного графа, деградация названа полем.

Сделано: `src/ragraf/duallevel.py` (ключи запроса промптом и кэшем, сопоставление с
сущностями, адреса упоминаний, пять кодов деградации); фасад — `_apply_levels` и ветви
режимов (`code` фильтрует материал, `docs`/`themes` включают уровни); CLI `--mode`;
MCP `ragraf_search.mode`; документ `docs/03_implementation/DOCGRAPH-SEARCH.md`;
набор `tests/test_docgraph_search.py` (41 проверка) в группе `core`.

Главное свойство, которое закреплено: **уровень «тема» только добавляет**. Лексическая
выдача, её оценки и порядок остаются прежними — иначе `search` перестал бы быть
сравним с замерами пользы, на которых держатся числа проекта.

Находка: первая редакция набора охраняла функции модуля, а не собранный ответ —
подсадка «пустой адрес» прошла с 0 провалов. Добавлен фасадный раздел с подменой
транспорта; после этого все 6 подсадок ловятся (1, 8, 1, 2, 2, 1 провалов).

Числа поверхности не изменились: 64 операции, 71 инструмент, 24 подкоманды.

"""

SKILL_OLD = ("| Поиск по смыслу и словам | `search` | чанки с путями и строками | "
             "доказательство связи, это поиск, а не граф |")

SKILL_NEW = ("| Поиск по смыслу и словам | `search` | чанки с путями и строками | "
             "доказательство связи, это поиск, а не граф |\n"
             "| Поиск по теме, а не по слову | `search` с `mode=docs` | уровень темы: "
             "сущности графа документов с адресами упоминаний, `match_kind=entity`; "
             "лексическая выдача не меняется | смысл найденного: адрес упоминания — "
             "факт, тема — совпадение имени |\n"
             "| Только код, без документов | `search` с `mode=code` | материал кода и "
             "число скрытых хитов | ничего о документации |")


def patch(path: Path, pairs: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{path.name}: вхождений {count} (нужно одно): {old[:70]}")
        text = text.replace(old, new, 1)
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"  {path.relative_to(LIVE)}")


def append_section(path: Path, marker: str, section: str, *, before: bool) -> None:
    text = path.read_text(encoding="utf-8")
    if section.strip().splitlines()[0] in text:
        print(f"  {path.name}: раздел уже есть — пропуск")
        return
    if marker != "\x00" and marker not in text:
        raise SystemExit(f"{path.name}: не найден якорь {marker!r}")
    if marker == "\x00":
        # Пустой якорь — «дописать в конец»: файл не обязан иметь хвостовой маркер.
        position = len(text)
    if before:
        position = text.find(marker)
        text = text[:position] + section + text[position:]
    else:
        text = text.rstrip("\n") + "\n" + section
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / path.name)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"  {path.relative_to(LIVE)}: раздел добавлен")


def main() -> int:
    context = LIVE / "docs" / "AGENTS-context.md"
    # Разделы этапов дописываются в конец: там уже лежит история этапов 1–3.1, и
    # вставка выше ломала бы порядок чтения.
    append_section(context, "\x00", CONTEXT_SECTION, before=False)

    plan = LIVE / "docs" / "00_plan" / "PLAN.md"
    text = plan.read_text(encoding="utf-8")
    tail_number = 22
    while f"\n## {tail_number}." in text:
        tail_number += 1
    append_section(plan, "\x00", PLAN_SECTION.replace("## 22.", f"## {tail_number}."),
                   before=False)

    skill = LIVE / "docs" / "skills" / "ragraf-core" / "reference" / "operations.md"
    patch(skill, [(SKILL_OLD, SKILL_NEW)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
