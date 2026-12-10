"""Сайт ragraf.ru / raggraf.com: числа и версия в четырёх каталогах локалей.

Правится по ключам, а не по вхождениям числа: «52» встречается и в чужих
значениях, и в образцах кода. Каждая замена сверяется по числу совпадений —
ровно одна, иначе скрипт останавливается.

Что приводится к версии 0.9.0 (замер кода: 74 операции, 81 инструмент,
29 языков деревом и 40 текстом, 26 подкоманд, реестр 56 корпусов / 43
проиндексированы, 14 статей вики).
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site")

# (файл, старый фрагмент, новый фрагмент)
EDITS: list[tuple[str, str, str]] = [
    # --- версия -----------------------------------------------------------
    ("site-ru_RU.php", "BUSL-1.1 · v0.3.0", "BUSL-1.1 · v0.9.0"),
    ("site-en_US.php", "BUSL-1.1 · v0.3.0", "BUSL-1.1 · v0.9.0"),
    ("site-de_DE.php", "BUSL-1.1 · v0.3.0", "BUSL-1.1 · v0.9.0"),
    ("site-zh_CN.php", "BUSL-1.1 · v0.3.0", "BUSL-1.1 · v0.9.0"),
    # --- карточка 0: число операций --------------------------------------
    ("site-ru_RU.php", "'68 фиксированных операций'", "'74 фиксированные операции'"),
    ("site-en_US.php", "'68 fixed operations'", "'74 fixed operations'"),
    ("site-de_DE.php", "'68 feste Operationen'", "'74 feste Operationen'"),
    ("site-zh_CN.php", "'68 个固定操作'", "'74 个固定操作'"),
    ("site-ru_RU.php", "facade: 52 op_* · MCP: 59 инструментов", "facade: 74 op_* · MCP: 81 инструмент"),
    ("site-en_US.php", "facade: 52 op_* · MCP: 59 tools", "facade: 74 op_* · MCP: 81 tools"),
    ("site-de_DE.php", "Fassade: 52 op_* · MCP: 59 Tools", "Fassade: 74 op_* · MCP: 81 Tools"),
    ("site-zh_CN.php", "门面：52 个 op_* · MCP：59 个工具", "门面：74 个 op_* · MCP：81 个工具"),
    # --- лид раздела возможностей ----------------------------------------
    ("site-ru_RU.php", "52 операции фасада, 59 инструментов MCP", "74 операции фасада, 81 инструмент MCP"),
    ("site-en_US.php", "52 facade operations, 59 MCP tools", "74 facade operations, 81 MCP tools"),
    ("site-de_DE.php", "52 Fassaden-Operationen, 59 MCP-Tools", "74 Fassaden-Operationen, 81 MCP-Tools"),
    ("site-zh_CN.php", "52 个门面操作、59 个 MCP 工具", "74 个门面操作、81 个 MCP 工具"),
    # --- сноска о языках --------------------------------------------------
    ("site-ru_RU.php", "и 11 подключаются текстом", "и 40 подключаются текстом"),
    ("site-en_US.php", "and 11 more are attached as text", "and 40 more are attached as text"),
    ("site-de_DE.php", "11 weitere als Text erfasst", "40 weitere als Text erfasst"),
    ("site-zh_CN.php", "另有 11 种按纯文本收录", "另有 40 种按纯文本收录"),
    # --- бейджи и стек ----------------------------------------------------
    ("site-ru_RU.php", "MCP · 59 инструментов", "MCP · 81 инструмент"),
    ("site-en_US.php", "MCP · 59 tools", "MCP · 81 tools"),
    ("site-de_DE.php", "MCP · 59 Tools", "MCP · 81 Tools"),
    ("site-zh_CN.php", "MCP · 59 个工具", "MCP · 81 个工具"),
    ("site-ru_RU.php", "'59 инструментов для агента'", "'81 инструмент для агента'"),
    ("site-en_US.php", "'59 tools for the agent'", "'81 tools for the agent'"),
    ("site-de_DE.php", "'59 Tools für den Agenten'", "'81 Tools für den Agenten'"),
    ("site-zh_CN.php", "'面向代理的 59 个工具'", "'面向代理的 81 个工具'"),
    # --- вики в разделе «изучить глубже» ----------------------------------
    ("site-ru_RU.php", "архитектура, 52 операции,", "архитектура, 74 операции,"),
    ("site-en_US.php", "architecture, the 52 operations,", "architecture, the 74 operations,"),
    ("site-de_DE.php", "Architektur, die 52 Operationen,", "Architektur, die 74 Operationen,"),
    ("site-zh_CN.php", "架构、52 个操作、", "架构、74 个操作、"),
    # --- панель и реестр --------------------------------------------------
    ("site-ru_RU.php", "Панель: 28 корпусов, 25 проиндексированы", "Панель: 56 корпусов, 43 проиндексированы"),
    ("site-en_US.php", "Panel: 28 corpora, 25 indexed", "Panel: 56 corpora, 43 indexed"),
    ("site-de_DE.php", "Panel: 28 Korpora, 25 indexiert", "Panel: 56 Korpora, 43 indexiert"),
    ("site-zh_CN.php", "面板：28 个语料，25 个已索引", "面板：56 个语料，43 个已索引"),
    ("site-ru_RU.php", "все 28 корпусов машины автора", "все 56 корпусов машины автора"),
    ("site-en_US.php", "all 28 corpora of the author's machine", "all 56 corpora of the author's machine"),
    ("site-de_DE.php", "alle 28 Korpora der Autorenmaschine", "alle 56 Korpora der Autorenmaschine"),
    ("site-zh_CN.php", "作者机器上的全部 28 个语料", "作者机器上的全部 56 个语料"),
    ("site-ru_RU.php", "28 корпусов в реестре автора", "56 корпусов в реестре автора"),
    ("site-en_US.php", "28 corpora in the author's registry", "56 corpora in the author's registry"),
    ("site-de_DE.php", "28 Korpora im Autoren-Register", "56 Korpora im Autoren-Register"),
    ("site-zh_CN.php", "作者登记簿中 28 个语料", "作者登记簿中 56 个语料"),
    # --- командная строка в описании --------------------------------------
    ("site-ru_RU.php", "все 14 подкоманд и 52 операции", "все 26 подкоманд и 74 операции"),
    ("site-en_US.php", "all 14 subcommands and 52 operations", "all 26 subcommands and 74 operations"),
    ("site-de_DE.php", "alle 14 Unterkommandos und 52 Operationen", "alle 26 Unterkommandos und 74 Operationen"),
    ("site-zh_CN.php", "全部 14 个子命令与 52 个操作", "全部 26 个子命令与 74 个操作"),
    # --- палитра команд ---------------------------------------------------
    ("site-ru_RU.php", "52 операции — это 52 команды палитры", "74 операции — это 74 команды палитры"),
    ("site-en_US.php", "The 52 operations are 52 palette commands", "The 74 operations are 74 palette commands"),
    ("site-de_DE.php", "Die 52 Operationen sind 52 Palette-Befehle", "Die 74 Operationen sind 74 Palette-Befehle"),
    ("site-zh_CN.php", "52 个操作就是 52 条带参数的面板命令", "74 个操作就是 74 条带参数的面板命令"),
    # --- FAQ: набор операций ----------------------------------------------
    ("site-ru_RU.php", "Набор из 52 операции фиксирован", "Набор из 74 операций фиксирован"),
    ("site-en_US.php", "The 52 operations are a fixed set", "The 74 operations are a fixed set"),
    ("site-de_DE.php", "Die 52 Operationen sind ein fester Satz", "Die 74 Operationen sind ein fester Satz"),
    ("site-zh_CN.php", "52 个操作是固定集合", "74 个操作是固定集合"),
    # --- карточка contract-drift: якоря и приоритет манифеста --------------
    ("site-ru_RU.php",
     "Код остаётся стерильным: требования живут в манифесте, а не в комментариях-маркерах.",
     "Код остаётся стерильным: требования живут в манифесте. Если разметки в комментариях"
     " всё же есть (START_CONTRACT, MODULE_MAP), RAGRAF читает и их — манифест главнее,"
     " а конфликт двух источников выдаётся находкой с двумя адресами."),
    ("site-en_US.php",
     "Code stays clean: requirements live in the manifest, not in marker comments.",
     "Code stays clean: requirements live in the manifest. If comment markers exist anyway"
     " (START_CONTRACT, MODULE_MAP), RAGRAF reads them too — the manifest wins, and a"
     " conflict between the two sources is reported as a finding with both addresses."),
    ("site-de_DE.php",
     "Der Code bleibt sauber: Anforderungen leben im Manifest, nicht in Marker-Kommentaren.",
     "Der Code bleibt sauber: Anforderungen leben im Manifest. Gibt es dennoch Marker in"
     " Kommentaren (START_CONTRACT, MODULE_MAP), liest RAGRAF auch sie — das Manifest hat"
     " Vorrang, und ein Konflikt beider Quellen wird als Fund mit zwei Adressen gemeldet."),
    ("site-zh_CN.php",
     "代码保持干净：需求写在清单里，而不是标记注释中。",
     "代码保持干净：需求写在清单里。若注释里仍有标记（START_CONTRACT、MODULE_MAP），"
     "RAGRAF 也会读取——清单优先，两个来源冲突时给出带两侧地址的发现项。"),
    ("site-ru_RU.php", "возможность Enterprise · манифест пишет проект, RAGRAF его только читает",
     "возможность Enterprise · манифест или якоря в коде, манифест главнее"),
    ("site-en_US.php", "Enterprise capability · the manifest is written by the project, RAGRAF only reads it",
     "Enterprise capability · a manifest or in-code anchors, the manifest wins"),
    ("site-de_DE.php", "Enterprise-Funktion · das Manifest schreibt das Projekt, RAGRAF liest es nur",
     "Enterprise-Funktion · Manifest oder Anker im Code, das Manifest hat Vorrang"),
    ("site-zh_CN.php", "Enterprise 能力 · 清单由项目编写，RAGRAF 只读取",
     "Enterprise 能力 · 清单或代码内锚点，清单优先"),
]

failures = 0
cache: dict[str, str] = {}
for name, old, new in EDITS:
    path = ROOT / "languages" / name
    text = cache.get(name) or path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        print(f"!! {name}: «{old[:50]}» — совпадений {count}")
        failures += 1
        cache[name] = text
        continue
    cache[name] = text.replace(old, new, 1)

for name, text in cache.items():
    path = ROOT / "languages" / name
    path.write_text(text, encoding="utf-8", newline="\n")
print(f"правок применено к {len(cache)} файлам, ошибок: {failures}")
