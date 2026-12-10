import pathlib
import re

LIVE = pathlib.Path(r"C:\AutoClaw\RAGRAF")

FILES = {
    "README.md": {
        "unknown": "`unknown`",
        "section": """### Claude Code: a plugin instead of manual wiring

Claude Code 2.1.316 can install the whole integration — the MCP server, four hooks, the
`ragraf-core` skill and two slash commands — as one plugin. Add the marketplace once with
`/plugin marketplace add paulmann/RAGRAF`, then `/plugin install ragraf@ragraf`. The plugin
is the **Community** edition: search, the symbol graph, the schema from migrations, the live
database layer and audit work with no licence file; Pro features (`doc-ocr`, `doc-graph`, …)
refuse by name, and their terms are in `EULA.md` inside the plugin. What each hook does, what
it costs in context (about 120 always-on tokens) and what is out of scope are in
`docs/03_implementation/CLAUDE_PLUGIN.md`. The manual `.mcp.json` above still works and is
described in `docs/03_implementation/CLAUDE_CODE_INTEGRATION.md`.
""",
        "doc_row": "| `docs/03_implementation/CLAUDE_PLUGIN.md` | Claude Code plugin: marketplace, hooks, Community edition, catalogue submission |",
        "date_old": "checked on 01.11.2026",
        "date_new": "checked on 03.11.2026",
        "meas_old": "measured on 28–29.10.2026 against version 0.5.1",
        "meas_new": "measured on 03.11.2026 against version 0.5.6",
    },
    "community/README.ru.md": {
        "unknown": "`unknown`",
        "section": """### Claude Code: плагин вместо ручной сборки

Claude Code 2.1.316 ставит всю интеграцию — MCP-сервер, четыре хука, навык `ragraf-core` и
две слэш-команды — одним плагином. Маркетплейс добавляется один раз:
`/plugin marketplace add paulmann/RAGRAF`, затем `/plugin install ragraf@ragraf`. Плагин —
издание **Community**: поиск, граф символов, схема из миграций, живой слой баз и аудит
работают без файла лицензии; платные возможности (`doc-ocr`, `doc-graph`, …) отказывают с
названием издания, а их условия лежат в `EULA.md` внутри плагина. Что делает каждый хук,
сколько он стоит в контексте (около 120 постоянно занятых токенов) и что осталось за
границами — в `docs/03_implementation/CLAUDE_PLUGIN.md`. Ручной `.mcp.json` выше продолжает
работать и описан в `docs/03_implementation/CLAUDE_CODE_INTEGRATION.md`.
""",
        "doc_row": "| `docs/03_implementation/CLAUDE_PLUGIN.md` | Плагин для Claude Code: маркетплейс, хуки, издание Community, подача в каталог |",
        "date_old": "проверено 01.11.2026",
        "date_new": "проверено 03.11.2026",
        "meas_old": "замерено 28–29.10.2026 на версии 0.5.1",
        "meas_new": "замерено 03.11.2026 на версии 0.5.6",
    },
    "community/README.de.md": {
        "unknown": "`unknown`",
        "section": """### Claude Code: ein Plugin statt manueller Verdrahtung

Claude Code 2.1.316 installiert die gesamte Integration — MCP-Server, vier Hooks, den Skill
`ragraf-core` und zwei Slash-Befehle — als ein Plugin. Der Marktplatz wird einmal hinzugefügt:
`/plugin marketplace add paulmann/RAGRAF`, danach `/plugin install ragraf@ragraf`. Das Plugin
ist die **Community**-Edition: Suche, Symbolgraph, Schema aus Migrationen, Live-Datenbankebene
und Audit funktionieren ohne Lizenzdatei; Pro-Funktionen (`doc-ocr`, `doc-graph`, …) lehnen mit
Nennung der Edition ab, ihre Bedingungen stehen in `EULA.md` im Plugin. Was jeder Hook tut, was
er im Kontext kostet (etwa 120 dauerhaft belegte Token) und was außerhalb liegt, steht in
`docs/03_implementation/CLAUDE_PLUGIN.md`. Die manuelle `.mcp.json` oben funktioniert weiter und
ist in `docs/03_implementation/CLAUDE_CODE_INTEGRATION.md` beschrieben.
""",
        "doc_row": "| `docs/03_implementation/CLAUDE_PLUGIN.md` | Claude-Code-Plugin: Marktplatz, Hooks, Community-Edition, Katalogeinreichung |",
        "date_old": "geprüft am 01.11.2026",
        "date_new": "geprüft am 03.11.2026",
        "meas_old": "am 28.–29.10.2026 gegen Version 0.5.1 gemessen",
        "meas_new": "am 03.11.2026 gegen Version 0.5.6 gemessen",
    },
    "community/README.es.md": {
        "unknown": "`unknown`",
        "section": """### Claude Code: un plugin en lugar del montaje manual

Claude Code 2.1.316 instala toda la integración — servidor MCP, cuatro hooks, la habilidad
`ragraf-core` y dos comandos de barra — como un solo plugin. El marketplace se añade una vez:
`/plugin marketplace add paulmann/RAGRAF`, después `/plugin install ragraf@ragraf`. El plugin es
la edición **Community**: búsqueda, grafo de símbolos, esquema de las migraciones, capa viva de
base de datos y auditoría funcionan sin archivo de licencia; las funciones Pro (`doc-ocr`,
`doc-graph`, …) se niegan nombrando la edición y sus términos están en `EULA.md` dentro del
plugin. Qué hace cada hook, cuánto cuesta en contexto (unos 120 tokens siempre ocupados) y qué
queda fuera está en `docs/03_implementation/CLAUDE_PLUGIN.md`. El `.mcp.json` manual de arriba
sigue funcionando y se describe en `docs/03_implementation/CLAUDE_CODE_INTEGRATION.md`.
""",
        "doc_row": "| `docs/03_implementation/CLAUDE_PLUGIN.md` | Plugin de Claude Code: marketplace, hooks, edición Community, envío al catálogo |",
        "date_old": "comprobado el 01.11.2026",
        "date_new": "comprobado el 03.11.2026",
        "meas_old": "medido el 28–29.10.2026 contra la versión 0.5.1",
        "meas_new": "medido el 03.11.2026 contra la versión 0.5.6",
    },
    "community/README.hi.md": {
        "unknown": "`unknown`",
        "section": """### Claude Code: मैन्युअल वायरिंग के बजाय एक प्लगइन

Claude Code 2.1.316 पूरा एकीकरण — MCP सर्वर, चार हुक, `ragraf-core` स्किल और दो स्लैश कमांड — एक ही
प्लगइन के रूप में इंस्टॉल करता है। मार्केटप्लेस एक बार जोड़ें: `/plugin marketplace add
paulmann/RAGRAF`, फिर `/plugin install ragraf@ragraf`। प्लगइन **Community** संस्करण है: खोज, सिंबल
ग्राफ़, माइग्रेशन से स्कीमा, लाइव डेटाबेस परत और ऑडिट बिना लाइसेंस फ़ाइल काम करते हैं; Pro
सुविधाएँ (`doc-ocr`, `doc-graph`, …) संस्करण का नाम लेकर मना करती हैं, और उनकी शर्तें प्लगइन के
अंदर `EULA.md` में हैं। हर हुक क्या करता है, संदर्भ में कितना लेता है (लगभग 120 स्थायी टोकन) और
क्या सीमा से बाहर है — `docs/03_implementation/CLAUDE_PLUGIN.md` में। ऊपर दिया मैन्युअल `.mcp.json`
अब भी काम करता है और `docs/03_implementation/CLAUDE_CODE_INTEGRATION.md` में वर्णित है।
""",
        "doc_row": "| `docs/03_implementation/CLAUDE_PLUGIN.md` | Claude Code प्लगइन: मार्केटप्लेस, हुक, Community संस्करण, कैटलॉग सबमिशन |",
        "date_old": "01.11.2026 को जाँचा गया",
        "date_new": "03.11.2026 को जाँचा गया",
        "meas_old": "28–29.10.2026 को संस्करण 0.5.1 पर मापा गया",
        "meas_new": "03.11.2026 को संस्करण 0.5.6 पर मापा गया",
    },
    "community/README.zh.md": {
        "unknown": "`unknown`",
        "section": """### Claude Code：用插件代替手工接线

Claude Code 2.1.316 可以把整套集成——MCP 服务器、四个钩子、`ragraf-core` 技能和两个斜杠命令——作为
一个插件安装。只需添加一次市场：`/plugin marketplace add paulmann/RAGRAF`，然后
`/plugin install ragraf@ragraf`。该插件是 **Community** 版本：搜索、符号图、来自迁移的数据库模式、实时数
据库层与审计无需许可文件即可使用；Pro 功能（`doc-ocr`、`doc-graph` 等）会说明所属版本并拒绝，其条款在插件
内的 `EULA.md`。每个钩子做什么、在上下文中占多少（常驻约 120 个 token）以及边界在哪里，见
`docs/03_implementation/CLAUDE_PLUGIN.md`。上面的手工 `.mcp.json` 仍然有效，见
`docs/03_implementation/CLAUDE_CODE_INTEGRATION.md`。
""",
        "doc_row": "| `docs/03_implementation/CLAUDE_PLUGIN.md` | Claude Code 插件：市场、钩子、Community 版本、目录提交 |",
        "date_old": "2026-11-01 核对",
        "date_new": "2026-11-03 核对",
        "meas_old": "2026-10-28–29 针对 0.5.1 版测量",
        "meas_new": "2026-11-03 针对 0.5.6 版测量",
    },
}

OLD_NUMBERS = ("1\u202f012", "6\u202f374", "88\u202f756")
NEW_NUMBERS = ("1\u202f037", "6\u202f524", "90\u202f852")

for rel, spec in FILES.items():
    path = LIVE / rel
    text = path.read_text(encoding="utf-8")
    original = text

    for old, new in zip(OLD_NUMBERS, NEW_NUMBERS):
        text = text.replace(old, new)
    text = text.replace(spec["date_old"], spec["date_new"])
    text = text.replace(spec["meas_old"], spec["meas_new"])

    if "CLAUDE_PLUGIN.md" not in text:
        # 1) новый подраздел — после абзаца, где говорится про журнал `unknown`
        index = text.rfind(spec["unknown"])
        assert index != -1, f"{rel}: не найден абзац MCP"
        end = text.find("\n", index + len(spec["unknown"]))
        assert end != -1, f"{rel}: не найден конец абзаца"
        text = text[:end + 1] + "\n" + spec["section"] + text[end + 1:]

        # 2) строка в таблице документации — после строки про HARNESS
        anchor = "HARNESS_INTEGRATION.md`"
        row_index = text.find(anchor)
        assert row_index != -1, f"{rel}: не найдена строка HARNESS в таблице"
        row_end = text.find("\n", row_index)
        text = text[:row_end + 1] + spec["doc_row"] + "\n" + text[row_end + 1:]

    if text != original:
        path.write_text(text, encoding="utf-8")
        print(f"{rel}: обновлён ({len(text) - len(original):+d} символов)")
    else:
        print(f"{rel}: без изменений")
