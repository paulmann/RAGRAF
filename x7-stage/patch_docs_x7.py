"""Документы X7: новые страницы, перечни операций, CHANGELOG, контекст."""

from __future__ import annotations

import pathlib
import shutil
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
STAGE = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\x7-stage")


def patch(rel: str, pairs: list[tuple[str, str, str]]) -> None:
    target = ROOT / rel
    text = target.read_bytes().decode("utf-8")
    for old, new, label in pairs:
        count = text.count(old)
        if count != 1:
            print(f"[FAIL] {rel}: {label}: вхождений {count}, нужно 1")
            sys.exit(1)
        text = text.replace(old, new)
        print(f"[ok ] {rel}: {label}")
    target.write_bytes(text.encode("utf-8"))


for name in ("STALE-CASCADE.md", "QUALITY-TRACES.md"):
    shutil.copyfile(STAGE / name, ROOT / "docs" / "03_implementation" / name)
    print(f"[ok ] docs/03_implementation/{name}")

patch("docs/skills/ragraf-core/reference/operations.md", [
    ("Фасад объявляет **74 операции** вида `op_*` (`src/ragraf/facade.py`). Поверхность\n"
     "инструментов агента — **81 инструмент** с префиксом `ragraf_`",
     "Фасад объявляет **76 операций** вида `op_*` (`src/ragraf/facade.py`). Поверхность\n"
     "инструментов агента — **83 инструмента** с префиксом `ragraf_`",
     "числа поверхности"),
    ("| Что опиралось на утверждение | `dependents` (издание pro) |",
     "| Что пересчитать после изменения | `stale_cascade` (издание pro) | каскад по "
     "рёбрам факт → факт от изменённых входов до `depth`: адрес, расстояние, "
     "`cause_fact_id` и `input_fact_id`, `outside_cap` за глубиной; `apply` ставит "
     "пометки, `clear-marks` закрывает их после пересчёта | сам пересчёт: слой "
     "помечает и отдаёт список, повторный проход извлечения — решение человека |\n"
     "| Что опиралось на утверждение | `dependents` (издание pro) |",
     "строка stale_cascade"),
    ("| Стало ли хуже после правки индекса | `quality_suite`, `quality_diff` (издание pro) |",
     "| Чем именно падал кейс | `quality_trace` (издание pro) | `save` записывает сбой "
     "целиком: объявление кейса, шаги сеанса, решения гейта, ревизия; `list` показывает "
     "сохранённые; `replay` повторяет и называет вердикт `still_failing` / `fixed` / "
     "`other_rev` / `not_reproducible` | пройденный кейс не пишется; «исправлено» "
     "заявляется только на той же ревизии |\n"
     "| Стало ли хуже после правки индекса | `quality_suite`, `quality_diff` (издание pro) |",
     "строка quality_trace"),
])

patch("docs/03_implementation/EDITIONS-PRO.md", [
    ("операции `doc_asof` (редакция на дату) и `dependents` (что опиралось на факт: "
     "глубина, `outside_cap`, разделение «пересчитать» и «решение человека»); "
     "инструменты `ragraf_doc_asof`, `ragraf_dependents`; проверка "
     "`tests/test_provenance.py` (42 свойства) | — |",
     "операции `doc_asof` (редакция на дату), `dependents` (что опиралось на факт: "
     "глубина, `outside_cap`, разделение «пересчитать» и «решение человека») и "
     "`stale_cascade` (что пересчитать, если изменился набор входов: каскад по рёбрам "
     "факт → факт, пометки `apply` и их закрытие, автоматические пометки при "
     "индексации по `sha256` версии документа); инструменты `ragraf_doc_asof`, "
     "`ragraf_dependents`, `ragraf_stale_cascade`; проверка "
     "`tests/test_provenance.py` (66 свойств); подробности — "
     "[Каскад устаревания](STALE-CASCADE.md) | — |",
     "строка provenance"),
    ("`quality_pair` (парный прогон по ФИКСИРОВАННЫМ кейсам: шаги, запрет обхода, пин "
     "ревизии, блокирующая находка `regressions`); инструменты `ragraf_quality_suite`, "
     "`ragraf_quality_diff`, `ragraf_quality_prune`, `ragraf_quality_pair`; проверки "
     "`tests/test_quality_loop.py` и `tests/test_quality_cases.py`; подробности — "
     "[Кейсы поведения](QUALITY-CASES.md) | — |",
     "`quality_pair` (парный прогон по ФИКСИРОВАННЫМ кейсам: шаги, запрет обхода, пин "
     "ревизии, блокирующая находка `regressions`) и `quality_trace` (трасса "
     "подтверждённого сбоя: запись, список и повтор с вердиктом; пройденный кейс не "
     "пишется, «исправлено» заявляется только на той же ревизии); инструменты "
     "`ragraf_quality_suite`, `ragraf_quality_diff`, `ragraf_quality_prune`, "
     "`ragraf_quality_pair`, `ragraf_quality_trace`; проверки "
     "`tests/test_quality_loop.py`, `tests/test_quality_cases.py` и "
     "`tests/test_quality_traces.py`; подробности — "
     "[Кейсы поведения](QUALITY-CASES.md), [Трассы сбоев](QUALITY-TRACES.md) | — |",
     "строка quality-loop"),
])

patch("enterprise/PRO-TIER.md", [
    ("| `quality-loop` | pro | `quality_suite`, `quality_diff`, `quality_prune`, `quality_pair` | "
     "`src/ragraf/quality.py`, `src/ragraf/quality_loop.py`, `src/ragraf/quality_cases.py` | "
     "`tests/test_quality_loop.py` (158 свойств), `tests/test_quality_cases.py` (49 свойств) |",
     "| `quality-loop` | pro | `quality_suite`, `quality_diff`, `quality_prune`, "
     "`quality_pair`, `quality_trace` | `src/ragraf/quality.py`, "
     "`src/ragraf/quality_loop.py`, `src/ragraf/quality_cases.py`, "
     "`src/ragraf/quality_traces.py` | `tests/test_quality_loop.py` (158 свойств), "
     "`tests/test_quality_cases.py` (49 свойств), `tests/test_quality_traces.py` "
     "(42 свойства) |\n"
     "| `provenance` | pro | `doc_asof`, `dependents`, `stale_cascade` | "
     "`src/ragraf/provenance.py` | `tests/test_provenance.py` (66 свойств) |",
     "строки quality-loop и provenance"),
])

EULA_OLD = ("`provenance` (провенанс документа и вывода: `doc_asof` — редакция, "
            "действовавшая на дату, `dependents` — что опиралось на факт)")
EULA_NEW = ("`provenance` (провенанс документа и вывода: `doc_asof` — редакция, "
            "действовавшая на дату, `dependents` — что опиралось на факт, "
            "`stale_cascade` — что пересчитать, если изменился вход)")
for rel in ("community/EULA.md", "plugin/EULA.md"):
    patch(rel, [
        (EULA_OLD, EULA_NEW, "строка provenance"),
        ("`quality_prune`, `quality_pair` — парный прогон по фиксированным кейсам)",
         "`quality_prune`, `quality_pair` — парный прогон по фиксированным кейсам, "
         "`quality_trace` — трасса подтверждённого сбоя)",
         "строка quality-loop"),
    ])

patch("community/CHANGELOG.md", [(
    "## [0.9.0] — 2026-11-09\n",
    "## [Unreleased]\n"
    "\n"
    "Этап X7: закрыты три остатка девяти блоков плана. Числа поверхности:\n"
    "**76 операций**, **83 инструмента MCP**, **20 возможностей** (Pro 14).\n"
    "\n"
    "### Added — возможность `provenance` (Pro)\n"
    "\n"
    "- **Операция `stale_cascade`** (`src/ragraf/provenance.py`): каскад по рёбрам\n"
    "  факт → факт от изменённых входов, отчёт «что пересчитать» с адресом,\n"
    "  расстоянием и причиной (`cause_fact_id`, `input_fact_id`), `outside_cap` за\n"
    "  пределом глубины. `apply` ставит пометки в `fact_stale`, `clear-marks`\n"
    "  закрывает их после пересчёта. При индексации пометки ставятся автоматически:\n"
    "  изменение входа доказывается `sha256` версии документа в предыдущей ревизии.\n"
    "  Проверка — `tests/test_provenance.py` (66 свойств).\n"
    "\n"
    "### Added — возможность `quality-loop` (Pro)\n"
    "\n"
    "- **Операция `quality_trace`** (`src/ragraf/quality_traces.py`): подтверждённый\n"
    "  сбой сохраняется целиком — объявление кейса, шаги сеанса, решения гейта,\n"
    "  ревизия индекса, отпечаток содержимого. Повтор называет вердикт\n"
    "  `still_failing` / `fixed` / `other_rev` / `not_reproducible`; «исправлено»\n"
    "  заявляется только на той же ревизии. Пройденный кейс не пишется, повтор\n"
    "  сбоя не плодит записей. Проверка — `tests/test_quality_traces.py` (42 свойства).\n"
    "\n"
    "### Changed — контракт операций (Enterprise)\n"
    "\n"
    "- `pin_break` пишется не только для неизвестного имени, но и для ошибки\n"
    "  аргументов (`bad_arguments`): единая точка — разбор командной строки.\n"
    "  Причина берётся из закрытого списка, вне списка — отказ.\n"
    "\n"
    "## [0.9.0] — 2026-11-09\n",
    "раздел Unreleased",
)])

patch("docs/AGENTS-context.md", [(
    "**Старый код в живом процессе.**",
    "**Этап X7 — остатки девяти блоков.** По сводке частичными числились три блока;\n"
    "замер по коду показал, что утверждения по трассе (шаги, запреты, обход гейта) и\n"
    "`dependents(depth)` уже поставлены, и остались ровно три работы. Сделано:\n"
    "каскад устаревания по рёбрам факт → факт (`stale_cascade`, таблица `fact_stale`,\n"
    "автоматические пометки при индексации по `sha256` версии документа), трассы\n"
    "подтверждённых сбоев (`quality_trace`, вердикт повтора только на той же ревизии)\n"
    "и `pin_break(bad_arguments)`. Числа: **76 операций**, **83 инструмента MCP**,\n"
    "**20 возможностей** (Pro 14); наборы X1/X4/X6 выросли 42 → 66, 49, 30 → 42,\n"
    "плюс новый `tests/test_quality_traces.py` (42 свойства). Документы —\n"
    "`docs/03_implementation/STALE-CASCADE.md` и `QUALITY-TRACES.md`.\n"
    "\n"
    "**Старый код в живом процессе.**",
    "раздел X7",
)])

patch("enterprise/inventory.toml", [
    ('files = ["src/ragraf/provenance.py", "src/ragraf/docindex.py", "src/ragraf/indexer.py"]\n'
     'tests = ["tests/test_provenance.py"]\n',
     'files = ["src/ragraf/provenance.py", "src/ragraf/docindex.py", '
     '"src/ragraf/indexer.py"]\n'
     'tests = ["tests/test_provenance.py"]\n'
     '# Каскад устаревания (X7) живёт там же, где рёбра: второй модуль разошёлся бы\n'
     '# с первым на первой правке обхода. Файлы не менялись.\n',
     "заметка о каскаде"),
    ('files = ["src/ragraf/quality.py"]\ntests = ["tests/test_quality_loop.py"]\n',
     'files = ["src/ragraf/quality.py", "src/ragraf/quality_traces.py"]\n'
     'tests = ["tests/test_quality_loop.py", "tests/test_quality_traces.py"]\n'
     '# Трассы сбоев (X7) — отдельный модуль: журнал сбоев не должен тянуть за собой\n'
     '# весь контур качества, иначе его нельзя проверить отдельно.\n',
     "файлы и проверки quality-loop"),
])

patch("docs/03_implementation/CONTRACT-PIN.md", [(
    "| `pin_break` (уровень medium) | после расхождения пришёл вызов имени, которого "
    "уже нет в описании (`unknown_name`) | причина, `related_id` — ссылка на расхождение |",
    "| `pin_break` (уровень medium) | после расхождения пришёл вызов имени, которого "
    "уже нет в описании (`unknown_name`), или вызов отклонён по аргументам "
    "(`bad_arguments`, единая точка — разбор командной строки) | причина, `related_id` "
    "— ссылка на расхождение |",
    "вторая причина pin_break",
)])

print("[done]")
