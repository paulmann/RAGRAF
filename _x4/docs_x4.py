"""Документы X4: описание кейсов, строки возможностей, ссылка, changelog.

Правится по образцу с проверкой «ровно один раз»: числа и перечни операций живут
в нескольких документах, и молчаливая замена «по первому совпадению» уже портила
их (грабли X1).
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

EDITS = [
    # EDITIONS-PRO: строка возможности quality-loop — новая операция и её предмет.
    ("docs/03_implementation/EDITIONS-PRO.md",
     "| `quality-loop` | pro | `shipped` | `src/ragraf/quality.py`: набор проверок "
     "индекса, запись прогона в добавляющую таблицу `quality_run`, сравнение двух "
     "прогонов; операции `quality_suite`, `quality_diff`, `quality_prune` "
     "(прореживание журнала прогонов: сухой прогон по умолчанию, копия до удаления, "
     "подтверждение); инструменты `ragraf_quality_suite`, `ragraf_quality_diff`, "
     "`ragraf_quality_prune`; проверка `tests/test_quality_loop.py` | — |",
     "| `quality-loop` | pro | `shipped` | `src/ragraf/quality.py`, "
     "`src/ragraf/quality_loop.py`, `src/ragraf/quality_cases.py`: набор проверок "
     "индекса, запись прогона в добавляющую таблицу `quality_run`, сравнение двух "
     "прогонов; операции `quality_suite`, `quality_diff`, `quality_prune` "
     "(прореживание журнала прогонов: сухой прогон по умолчанию, копия до удаления, "
     "подтверждение) и `quality_pair` (парный прогон по ФИКСИРОВАННЫМ кейсам: шаги, "
     "запрет обхода, пин ревизии, блокирующая находка `regressions`); инструменты "
     "`ragraf_quality_suite`, `ragraf_quality_diff`, `ragraf_quality_prune`, "
     "`ragraf_quality_pair`; проверки `tests/test_quality_loop.py` и "
     "`tests/test_quality_cases.py`; подробности — "
     "[Кейсы поведения](QUALITY-CASES.md) | — |"),
    # PRO-TIER: таблица возможностей.
    ("enterprise/PRO-TIER.md",
     "| `quality-loop` | pro | `quality_suite`, `quality_diff`, `quality_prune` | "
     "`src/ragraf/quality.py` | `tests/test_quality_loop.py` (153 свойства) |",
     "| `quality-loop` | pro | `quality_suite`, `quality_diff`, `quality_prune`, "
     "`quality_pair` | `src/ragraf/quality.py`, `src/ragraf/quality_loop.py`, "
     "`src/ragraf/quality_cases.py` | `tests/test_quality_loop.py` (158 свойств), "
     "`tests/test_quality_cases.py` (49 свойств) |"),
    # EULA: перечень операций уровня Pro.
    ("community/EULA.md",
     "`quality-loop` (контур качества: `quality_suite`, `quality_diff`, `quality_prune`)",
     "`quality-loop` (контур качества: `quality_suite`, `quality_diff`, `quality_prune`, "
     "`quality_pair` — парный прогон по фиксированным кейсам)"),
]

for rel, old, new in EDITS:
    path = ROOT / rel
    body = path.read_text(encoding="utf-8")
    count = body.count(old)
    if count != 1:
        print(f"!! {rel}: образец встречается {count} раз")
        continue
    path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: обновлено")

# EULA плагина — копия; правится отдельно, чтобы не разошлась с community.
plugin = ROOT / "plugin" / "EULA.md"
if plugin.exists():
    body = plugin.read_text(encoding="utf-8")
    old = ("`quality-loop` (контур качества: `quality_suite`, `quality_diff`, "
           "`quality_prune`)")
    new = ("`quality-loop` (контур качества: `quality_suite`, `quality_diff`, "
           "`quality_prune`, `quality_pair` — парный прогон по фиксированным кейсам)")
    if body.count(old) == 1:
        plugin.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
        print("plugin/EULA.md: обновлено")
    else:
        print(f"!! plugin/EULA.md: образец {body.count(old)} раз")

# docs/index.md — ссылка на новый документ.
index = ROOT / "docs" / "index.md"
body = index.read_text(encoding="utf-8")
anchor = ("| Как проверяется замысел, записанный в коде | "
          "[Якоря замысла](03_implementation/CONTRACT-ANCHORS.md) |\n")
if anchor in body and "QUALITY-CASES.md" not in body:
    body = body.replace(anchor, anchor +
                        "| Чем измеряется поведение, а не индекс | "
                        "[Кейсы поведения](03_implementation/QUALITY-CASES.md) |\n", 1)
    index.write_text(body, encoding="utf-8", newline="\n")
    print("docs/index.md: ссылка добавлена")
else:
    print("docs/index.md: ссылка уже есть или якорь не найден")

# CHANGELOG — раздел Unreleased.
p = ROOT / "community" / "CHANGELOG.md"
body = p.read_text(encoding="utf-8")
if "quality_pair" not in body:
    anchor = "## [Unreleased]\n\n"
    block = (
        "## [Unreleased]\n\n"
        "### Added — кейсы поведения и парный прогон (этап X4, 2026-11-09)\n"
        "- **Формат кейса** `quality-cases.yaml` (закрытая схема): `id`, `kind`\n"
        "  (`index` | `trace` | `bench`), `expected`, `required_steps`, `forbidden`,\n"
        "  `rev`, `note`. Лишний ключ и дубль идентификатора — отказ с причиной.\n"
        "- **Трасса кейса** читается по фактам: шаги — из журнала вызовов\n"
        "  (`usage_call`), обход — из решений гейта (`GateState.decisions`, вердикты\n"
        "  `deny`/`ask`). Верный ответ, полученный обходным путём, кейс не проходит.\n"
        "- **`quality_pair`** (новая операция, инструмент `ragraf_quality_pair`):\n"
        "  сравнение двух прогонов по кейсам, `better`/`worse`/`not_sure`;\n"
        "  блокирующее правило — упавший ранее проходивший кейс не даёт вердикта\n"
        "  «не хуже». `quality_diff` не менялся: он по-прежнему не выносит вердикт\n"
        "  между ревизиями.\n"
        "- **Бенчмарк без модели:** задачи `bench/tasks.yaml` становятся машинной\n"
        "  проверкой путей при `machine: true`; задача без пути получает `unknown`\n"
        "  с причиной `not_machine_checkable`, а не «ok».\n"
        "- **Отпечаток индекса от кейсов не зависит** (C7): `digest` считается без\n"
        "  блока `cases`, поэтому правка файла кейсов не искажает сравнение прогонов.\n"
        "- Проверки: `tests/test_quality_cases.py` (49 свойств); документ —\n"
        "  `docs/03_implementation/QUALITY-CASES.md`.\n\n")
    assert body.count(anchor) >= 1
    p.write_text(body.replace(anchor, block, 1), encoding="utf-8", newline="\n")
    print("CHANGELOG: запись X4 добавлена")
else:
    print("CHANGELOG: запись уже есть")
