"""Одноразовая правка чисел и текстов после этапа X1 (провенанс).

Зачем скрипт, а не ручная правка: чисел и файлов много, и каждое расхождение
надо либо найти, либо оно останется. Скрипт печатает, сколько раз заменил
каждый образец, и падает, если точной строки нет — молча пропустить правку
он не может.
"""

from __future__ import annotations

import os
import pathlib
import sys

ROOT = pathlib.Path(os.environ.get("RAGRAF_ROOT") or
                    pathlib.Path(__file__).resolve().parents[1])

# Точные строки: обязаны встретиться ровно один раз.
EXACT: list[tuple[str, str, str]] = [
    (
        "tests/test_editions.py",
        "    # (сверка замысла и кода по FQN, издание enterprise): действующее число — 68.\n",
        "    # (сверка замысла и кода по FQN, издание enterprise). 09.11.2026 —\n"
        "    # `doc_asof` и `dependents` (провенанс документа и вывода, издание pro):\n"
        "    # действующее число — 70.\n",
    ),
    (
        "tests/test_editions.py",
        'check(len(BUILD_OPS) == 68, "операций в сборке — 68 (как в документах текущего состояния)",',
        'check(len(BUILD_OPS) == 70, "операций в сборке — 70 (как в документах текущего состояния)",',
    ),
    (
        "tests/test_offline_attest.py",
        "            # сверка замысла и кода по FQN). Число берётся замером, а не по\n",
        "            # сверка замысла и кода по FQN). 09.11.2026 — восемнадцатая\n"
        "            # (`provenance`: `doc_asof` и `dependents`). Число берётся замером, а не по\n",
    ),
    (
        "tests/test_offline_attest.py",
        'check(len(env_payload.get("features") or []) == 17,',
        'check(len(env_payload.get("features") or []) == 18,',
    ),
    (
        "tests/test_offline_attest.py",
        '"у enterprise семнадцать возможностей (шесть базовых и одиннадцать платных)"',
        '"у enterprise восемнадцать возможностей (шесть базовых и двенадцать платных)"',
    ),
    (
        "docs/03_implementation/EDITIONS-PRO.md",
        "Итог по изданиям: у **enterprise** действуют **17 возможностей** (шесть базовых\n"
        "Community + `quality-loop` + `shared-index` + `secret-broker` + `exclude-management` + `doc-ocr` + `doc-graph` + пять enterprise).\n"
        "У **pro** действуют **12** (шесть базовых + `quality-loop` + `shared-index` +\n"
        "`secret-broker` + `exclude-management` + `doc-ocr` + `doc-graph`), в `missing` — пять enterprise.",
        "Итог по изданиям: у **enterprise** действуют **18 возможностей** (шесть базовых\n"
        "Community + `quality-loop` + `shared-index` + `secret-broker` + `exclude-management` + `doc-ocr` + `doc-graph` + `provenance` + пять enterprise).\n"
        "У **pro** действуют **13** (шесть базовых + `quality-loop` + `shared-index` +\n"
        "`secret-broker` + `exclude-management` + `doc-ocr` + `doc-graph` + `provenance`), в `missing` — пять enterprise.",
    ),
    (
        "docs/03_implementation/EDITIONS-PRO.md",
        "python tests\\test_offline_attest.py            # 78 свойств, enterprise = 17 возможностей",
        "python tests\\test_offline_attest.py            # 78 свойств, enterprise = 18 возможностей",
    ),
    (
        "enterprise/PRO-TIER.md",
        "| уровни лицензии | — | `pro` (6 написанных платных возможностей), `enterprise` (все 17) |",
        "| уровни лицензии | — | `pro` (7 написанных платных возможностей), `enterprise` (все 18) |",
    ),
    (
        "enterprise/PRO-TIER.md",
        "написано и включается лицензией Pro **12 возможностей** (шесть базовых Community,",
        "написано и включается лицензией Pro **13 возможностей** (шесть базовых Community,",
    ),
    (
        "README.md",
        "**68 operations** over a repository",
        "**70 operations** over a repository",
    ),
    (
        "README.md",
        "**75 MCP tools** (`ragraf_*`)",
        "**77 MCP tools** (`ragraf_*`)",
    ),
    (
        "README.md",
        "**68 operations** on the facade, **75 MCP tools**",
        "**70 operations** on the facade, **77 MCP tools**",
    ),
    (
        "README.md",
        "75 MCP tools, verifiable facts",
        "77 MCP tools, verifiable facts",
    ),
    (
        "community/README.ru.md",
        "**68 операций** над репозиторием",
        "**70 операций** над репозиторием",
    ),
    (
        "community/README.ru.md",
        "**75 инструментов MCP** (`ragraf_*`)",
        "**77 инструментов MCP** (`ragraf_*`)",
    ),
    (
        "community/README.ru.md",
        "**68 операций** фасада, **75 инструмента MCP**, **25** подкоманды CLI",
        "**70 операций** фасада, **77 инструментов MCP**, **26** подкоманд CLI",
    ),
    (
        "community/README.ru.md",
        "75 инструментов MCP, проверяемые факты",
        "77 инструментов MCP, проверяемые факты",
    ),
    (
        "community/README.de.md",
        "**68 Operationen** auf dem Repository",
        "**70 Operationen** auf dem Repository",
    ),
    (
        "community/README.de.md",
        "**75 MCP-Werkzeuge** (`ragraf_*`)",
        "**77 MCP-Werkzeuge** (`ragraf_*`)",
    ),
    (
        "community/README.de.md",
        "**68 Operationen** der Fassade, **75 MCP-Werkzeuge**, **25** CLI-Unterbefehle",
        "**70 Operationen** der Fassade, **77 MCP-Werkzeuge**, **26** CLI-Unterbefehle",
    ),
    (
        "community/README.de.md",
        "75 MCP-Werkzeuge, überprüfbare Fakten",
        "77 MCP-Werkzeuge, überprüfbare Fakten",
    ),
    (
        "community/README.es.md",
        "**68 operaciones** sobre un repositorio",
        "**70 operaciones** sobre un repositorio",
    ),
    (
        "community/README.es.md",
        "**75 herramientas MCP** (`ragraf_*`)",
        "**77 herramientas MCP** (`ragraf_*`)",
    ),
    (
        "community/README.es.md",
        "**68 operaciones** en la fachada, **75 herramientas MCP**, **25** subcomandos de CLI",
        "**70 operaciones** en la fachada, **77 herramientas MCP**, **26** subcomandos de CLI",
    ),
    (
        "community/README.es.md",
        "75 herramientas MCP, hechos verificables",
        "77 herramientas MCP, hechos verificables",
    ),
    (
        "community/README.zh.md",
        "**68 个操作**作用于代码仓库",
        "**70 个操作**作用于代码仓库",
    ),
    (
        "community/README.zh.md",
        "**75 个 MCP 工具**（`ragraf_*`）",
        "**77 个 MCP 工具**（`ragraf_*`）",
    ),
    (
        "community/README.zh.md",
        "外观上的 **68 个操作**、**75 个 MCP 工具**、**25** 个 CLI 子命令",
        "外观上的 **70 个操作**、**77 个 MCP 工具**、**26** 个 CLI 子命令",
    ),
    (
        "community/README.zh.md",
        "75 个 MCP 工具、带 file:line 引用",
        "77 个 MCP 工具、带 file:line 引用",
    ),
    (
        "community/README.hi.md",
        "रिपॉज़िटरी पर **68 ऑपरेशन**",
        "रिपॉज़िटरी पर **70 ऑपरेशन**",
    ),
    (
        "community/README.hi.md",
        "**75 MCP टूल** (`ragraf_*`)",
        "**77 MCP टूल** (`ragraf_*`)",
    ),
    (
        "community/README.hi.md",
        "फ़साड पर **68 ऑपरेशन**, **75 MCP टूल**, **25** CLI उपकमांड",
        "फ़साड पर **70 ऑपरेशन**, **77 MCP टूल**, **26** CLI उपकमांड",
    ),
    (
        "community/README.hi.md",
        "75 MCP टूल, file:line संदर्भ",
        "77 MCP टूल, file:line संदर्भ",
    ),
    (
        "docs/skills/ragraf-core/reference/operations.md",
        "Фасад объявляет **68 операций** вида `op_*` (`src/ragraf/facade.py`). Поверхность\n"
        "инструментов агента — **75 инструментов** с префиксом `ragraf_`",
        "Фасад объявляет **70 операций** вида `op_*` (`src/ragraf/facade.py`). Поверхность\n"
        "инструментов агента — **77 инструментов** с префиксом `ragraf_`",
    ),
    (
        "docs/skills/ragraf-core/SKILL.md",
        "называли 18, 16 и 21. Действующие числа на 07.11.2026 — **75 инструментов**\n"
        "и **68 операций**",
        "называли 18, 16 и 21. Действующие числа на 09.11.2026 — **77 инструментов**\n"
        "и **70 операций**",
    ),
    (
        "docs/05_article/RAGRAF_ARTICLE.md",
        'subgraph FACADE["Фасад: 68 операций"]',
        'subgraph FACADE["Фасад: 70 операций"]',
    ),
    (
        "docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md",
        "`Test-DocumentedNumbers`: 75 инструментов MCP, 68 операций фасада, 26 подкоманд",
        "`Test-DocumentedNumbers`: 77 инструментов MCP, 70 операций фасада, 26 подкоманд",
    ),
    (
        "docs/03_implementation/AUTOCLAW_INTEGRATION.md",
        "| Что даёт | все 26 подкоманд и 68 операций | 75 инструментов как операции |",
        "| Что даёт | все 26 подкоманд и 70 операций | 77 инструментов как операции |",
    ),
    (
        "docs/03_implementation/AUTOCLAW_INTEGRATION.md",
        "(`Test-DocumentedNumbers`): сервер отдаёт **75 инструментов**, фасад —\n68 операций, CLI — 26 подкоманд.",
        "(`Test-DocumentedNumbers`): сервер отдаёт **77 инструментов**, фасад —\n70 операций, CLI — 26 подкоманд.",
    ),
    (
        "docs/03_implementation/HARNESS_INTEGRATION.md",
        "проверкой `Test-DocumentedNumbers`: сервер отдаёт **75 инструментов**,\nфасад — 68 операций, CLI — 26 подкоманд; чекер — 46 проверок.",
        "проверкой `Test-DocumentedNumbers`: сервер отдаёт **77 инструментов**,\nфасад — 70 операций, CLI — 26 подкоманд; чекер — 46 проверок.",
    ),
    (
        "docs/AGENTS-context.md",
        "**68 операций фасада, 75 инструментов MCP**",
        "**70 операций фасада, 77 инструментов MCP**",
    ),
    (
        "docs/AGENTS-context.md",
        "**Что измерено.** Все 68 операций фасада",
        "**Что измерено.** Все 70 операций фасада",
    ),
    (
        "docs/AGENTS-context.md",
        "`query` (68 операций)",
        "`query` (70 операций)",
    ),
    (
        "docs/AGENTS-context.md",
        "Действующие — 75 инструментов MCP\n   и 68 операций фасада",
        "Действующие — 77 инструментов MCP\n   и 70 операций фасада",
    ),
]

# Вставки блоков: (файл, якорь, текст перед якорем).
INSERT: list[tuple[str, str, str]] = [
    (
        "docs/03_implementation/EDITIONS-PRO.md",
        "| `quality-loop` | pro | `shipped` |",
        "| `provenance` | pro | `shipped` | `src/ragraf/provenance.py`: редакция документа с интервалом действия (`valid_from` / `valid_to`), провенанс каждого утверждения (`stated` — написано в документе, `derived` — выведено), рёбра деривации факт → факт и транзитивный обход зависимых; операции `doc_asof` (редакция на дату) и `dependents` (что опиралось на факт: глубина, `outside_cap`, разделение «пересчитать» и «решение человека»); инструменты `ragraf_doc_asof`, `ragraf_dependents`; проверка `tests/test_provenance.py` (42 свойства) | — |\n",
    ),
    (
        "docs/skills/ragraf-core/reference/operations.md",
        "| Разобран ли документ | `doc_status`, `doc_validate` |",
        "| Какая редакция документа действовала на дату | `doc_asof` (издание pro) | редакция с интервалом `valid_from`/`valid_to`, `version_id`, признак замены `superseded_by`; документ без реквизитов возвращается с `validity=unknown`, а не выбрасывается | даты, которых нет в метаданных: интервал не угадывается по имени файла |\n"
        "| Что опиралось на утверждение | `dependents` (издание pro) | прямые и транзитивные зависимости по рёбрам деривации до `depth` (по умолчанию 3), расстояние, `outside_cap` за глубиной, действие: «пересчитать» для `derived` и «решение человека» для `stated` | автоматического пересчёта: операция помечает и отдаёт список, а не правит факты |\n",
    ),
    (
        "README.md",
        "Three operations of the shared index (also pro)",
        "Provenance (pro) adds two tools — `ragraf_doc_asof` (the edition in force on a date, with its validity interval and version id) and `ragraf_dependents` (what rested on a fact: the transitive walk, `outside_cap`, and the split between recomputing a derivation and a human decision). ",
    ),
    (
        "community/README.ru.md",
        "Три операции общего индекса (тоже pro)",
        "Провенанс (pro) добавляет два инструмента — `ragraf_doc_asof` (редакция, действующая на дату, с интервалом действия и номером версии) и `ragraf_dependents` (что опиралось на факт: транзитивный обход, `outside_cap` и разделение «пересчитать вывод» и «решение человека»). ",
    ),
    (
        "community/README.de.md",
        "Drei Operationen des gemeinsamen Index (ebenfalls pro)",
        "Die Provenienz (pro) fügt zwei Werkzeuge hinzu — `ragraf_doc_asof` (die am Datum geltende Fassung mit Gültigkeitsintervall und Versionskennung) und `ragraf_dependents` (was auf einem Fakt beruhte: transitiver Durchlauf, `outside_cap` und die Trennung zwischen „Ableitung neu berechnen“ und „menschliche Entscheidung“). ",
    ),
    (
        "community/README.es.md",
        "Tres operaciones del índice compartido (también pro)",
        "La procedencia (pro) añade dos herramientas: `ragraf_doc_asof` (la versión vigente en una fecha, con su intervalo de validez y el identificador de versión) y `ragraf_dependents` (qué se apoyaba en un hecho: recorrido transitivo, `outside_cap` y separación entre «recalcular la derivación» y «decisión humana»). ",
    ),
    (
        "community/README.zh.md",
        "共享索引的三个操作（同样属于 pro）",
        "来源层（pro）新增两个工具——`ragraf_doc_asof`（某一日期生效的版本，含有效期区间与版本号）与 `ragraf_dependents`（哪些结论依赖某个事实：传递遍历、`outside_cap`，并区分「重新计算推导」与「人的决定」）。",
    ),
    (
        "community/README.hi.md",
        "साझा इंडेक्स के तीन ऑपरेशन (यह भी pro)",
        "प्रोवेनेंस (pro) दो टूल जोड़ता है — `ragraf_doc_asof` (किसी तारीख़ पर लागू संस्करण, वैधता अंतराल और संस्करण-आईडी के साथ) और `ragraf_dependents` (किसी तथ्य पर क्या निर्भर था: पारगमन यात्रा, `outside_cap`, और «व्युत्पन्न की पुनर्गणना» बनाम «मानवीय निर्णय» का अंतर)। ",
    ),
    (
        "docs/03_implementation/INTEGRATION.md",
        "— и три инструмента контура качества (издание pro):",
        "— и два инструмента провенанса (издание pro, возможность `provenance`): `doc_asof` (редакция документа, действовавшая на дату: интервал `valid_from`/`valid_to`, `version_id`, `superseded_by`) и `dependents` (зависимые факты по рёбрам деривации: расстояние, `outside_cap`, «пересчитать» или «решение человека») — и три инструмента контура качества (издание pro):",
    ),
]


def main() -> int:
    problems: list[str] = []
    changed: list[str] = []
    for relative, old, new in EXACT:
        path = ROOT / relative
        if not path.is_file():
            problems.append(f"нет файла: {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            problems.append(f"{relative}: образец встретился {count} раз(а), ожидался 1")
            continue
        path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
        changed.append(relative)
    for relative, anchor, insertion in INSERT:
        path = ROOT / relative
        if not path.is_file():
            problems.append(f"нет файла: {relative}")
            continue
        text = path.read_text(encoding="utf-8")
        count = text.count(anchor)
        if count != 1:
            problems.append(f"{relative}: якорь встретился {count} раз(а), ожидался 1")
            continue
        if insertion in text:
            changed.append(f"{relative} (уже есть)")
            continue
        path.write_text(text.replace(anchor, insertion + anchor, 1),
                        encoding="utf-8", newline="\n")
        changed.append(relative)
    print(f"изменено файлов: {len(set(changed))}")
    for item in sorted(set(changed)):
        print(f"  {item}")
    if problems:
        print("ПРОБЛЕМЫ:")
        for item in problems:
            print(f"  {item}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
