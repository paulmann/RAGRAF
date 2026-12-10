# -*- coding: utf-8 -*-
"""Документы этапа 4: `search` с полем `mode` (dual-level) в README и переводах.

Что правится в каждом из шести файлов:
  * строка операции `search` в таблице возможностей — называются режимы;
  * новый абзац перед перечнем инструментов MCP — что такое dual-level, что
    лексическая выдача не меняется и что деградация названа полем.

Почему в строку таблицы и абзац, а не в отдельный раздел: `search` — уже
объявленная операция, режим не создаёт новой поверхности (операций по-прежнему 64),
а отдельный раздел про одно поле раздул бы README сильнее, чем объясняет.

Почему абзац добавлен и в переводы: переводы объявлены полными, и разница в
содержании сделала бы их «полными наполовину». Числа при этом не появляются —
сверка чисел между версиями остаётся как была.

Прогон идемпотентен: файл, где правка уже есть, пропускается с сообщением, а не
падает. Это важно потому, что первый прогон остановился на неверном якоре
русского файла, успев записать README.md.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
BACKUP = Path.home() / "AppData" / "Local" / "Temp" / "ragraf-docgraph-backups" / "docs4"

ROWS = {
    "README.md": (
        "| `search` | where this is written about (hybrid: BM25 lexis + vectors) |",
        "| `search` | where this is written about (hybrid: BM25 lexis + vectors); "
        "`mode=code` narrows to code, `mode=docs` adds a theme level |",
    ),
    "ru": (
        "| `search` | где об этом написано (гибридно: лексика BM25 + вектор) |",
        "| `search` | где об этом написано (гибридно: лексика BM25 + вектор); "
        "`mode=code` сужает до кода, `mode=docs` добавляет уровень темы |",
    ),
    "de": (
        "| `search` | wo darüber geschrieben ist (hybrid: Lexik BM25 + Vektor) |",
        "| `search` | wo darüber geschrieben ist (hybrid: Lexik BM25 + Vektor); "
        "`mode=code` grenzt auf Code ein, `mode=docs` ergänzt eine Themenebene |",
    ),
    "es": (
        "| `search` | dónde se habla de esto (híbrido: léxico BM25 + vectores) |",
        "| `search` | dónde se habla de esto (híbrido: léxico BM25 + vectores); "
        "`mode=code` lo reduce a código, `mode=docs` añade un nivel de tema |",
    ),
    "hi": (
        "| `search` | किस बारे में कहाँ लिखा है (हाइब्रिड: BM25 लेक्सिकल + वेक्टर) |",
        "| `search` | किस बारे में कहाँ लिखा है (हाइब्रिड: BM25 लेक्सिकल + वेक्टर); "
        "`mode=code` केवल कोड तक सीमित, `mode=docs` विषय-स्तर जोड़ता है |",
    ),
    "zh": (
        "| `search` | 关于这件事写在哪里（混合检索：BM25 词法 + 向量） |",
        "| `search` | 关于这件事写在哪里（混合检索：BM25 词法 + 向量）；"
        "`mode=code` 只看代码，`mode=docs` 增加主题层 |",
    ),
}

#: Якорь абзаца: с него начинается абзац про инструменты MCP в каждом языке.
ANCHORS = {
    "README.md": "The same operations are exposed as **71 MCP tools**",
    "ru": "Те же операции доступны как **71 инструмент MCP**",
    "de": "Dieselben Operationen sind als **71 MCP-Werkzeuge**",
    "es": "Las mismas operaciones se exponen como **71 herramientas MCP**",
    "hi": "वही ऑपरेशन **71 MCP टूल**",
    "zh": "同一批操作也以 **71 个 MCP 工具**",
}

TEXTS = {
    "README.md": (
        "**Search has two levels.** `search` with `mode=docs` splits the query once into a "
        "theme (`high_level`) and concrete terms (`low_level`) and matches the theme against "
        "the entities of the document graph: a chunk that never says the word «licensing» can "
        "still be about licensing, and the theme level finds it by the entity's mention "
        "address. The lexical result stays exactly as it was — the theme level only adds hits, "
        "each with `match_kind` (`lexical`, `vector`, `entity`) and an address "
        "`path:start-end`; a hit without an address is never returned. Keys are cached by "
        "prompt version, so a repeated query costs nothing. When the level cannot run, the "
        "answer says so in `degraded` (`edition`, `llm_unavailable`, `layer_empty`, `no_keys`) "
        "and `mode=docs` degrades to plain lexis instead of pretending that nothing was found."
    ),
    "ru": (
        "**У поиска два уровня.** `search` с `mode=docs` один раз раскладывает запрос на тему\n"
        "(`high_level`) и конкретные термины (`low_level`) и сопоставляет тему с сущностями\n"
        "документного графа: чанк, где слова «лицензирование» нет ни разу, всё равно может быть\n"
        "про лицензирование — уровень темы находит его по адресу упоминания сущности.\n"
        "Лексическая выдача остаётся ровно прежней: уровень темы только **добавляет** хиты, у\n"
        "каждого есть `match_kind` (`lexical`, `vector`, `entity`) и адрес `path:начало-конец`;\n"
        "хит без адреса не выдаётся вовсе. Ключи кэшируются по версии промпта, поэтому\n"
        "повторный запрос не стоит ничего. Если уровень работать не может, ответ говорит об этом\n"
        "полем `degraded` (`edition`, `llm_unavailable`, `layer_empty`, `no_keys`), а `mode=docs`\n"
        "деградирует до обычной лексики, а не делает вид, что ничего не нашлось."
    ),
    "de": (
        "**Die Suche hat zwei Ebenen.** `search` mit `mode=docs` zerlegt die Anfrage einmal in\n"
        "ein Thema (`high_level`) und konkrete Terme (`low_level`) und gleicht das Thema mit den\n"
        "Entitäten des Dokumentgraphen ab: ein Abschnitt, in dem das Wort „Lizenzierung“ kein\n"
        "einziges Mal vorkommt, kann dennoch von Lizenzierung handeln — die Themenebene findet ihn\n"
        "über die Fundstellen-Adresse der Entität. Das lexikalische Ergebnis bleibt genau wie\n"
        "zuvor: die Themenebene **ergänzt** nur Treffer, jeder mit `match_kind` (`lexical`,\n"
        "`vector`, `entity`) und einer Adresse `path:Start-Ende`; ein Treffer ohne Adresse wird nie\n"
        "ausgegeben. Schlüssel werden nach Prompt-Version zwischengespeichert, eine wiederholte\n"
        "Anfrage kostet daher nichts. Kann die Ebene nicht arbeiten, sagt die Antwort es im Feld\n"
        "`degraded` (`edition`, `llm_unavailable`, `layer_empty`, `no_keys`), und `mode=docs`\n"
        "entartet zur reinen Lexik, statt vorzugeben, es sei nichts gefunden worden."
    ),
    "es": (
        "**La búsqueda tiene dos niveles.** `search` con `mode=docs` descompone la consulta una\n"
        "vez en un tema (`high_level`) y términos concretos (`low_level`) y compara el tema con las\n"
        "entidades del grafo de documentos: un fragmento que nunca dice la palabra «licencias»\n"
        "puede tratar de licencias, y el nivel de tema lo encuentra por la dirección de mención de\n"
        "la entidad. El resultado léxico queda exactamente igual: el nivel de tema solo **añade**\n"
        "aciertos, cada uno con `match_kind` (`lexical`, `vector`, `entity`) y una dirección\n"
        "`path:inicio-fin`; un acierto sin dirección nunca se devuelve. Las claves se guardan en\n"
        "caché por versión del prompt, así que una consulta repetida no cuesta nada. Cuando el\n"
        "nivel no puede funcionar, la respuesta lo dice en `degraded` (`edition`,\n"
        "`llm_unavailable`, `layer_empty`, `no_keys`), y `mode=docs` se degrada a léxico simple en\n"
        "lugar de fingir que no se encontró nada."
    ),
    "hi": (
        "**खोज के दो स्तर हैं।** `mode=docs` के साथ `search` एक बार क्वेरी को विषय (`high_level`)\n"
        "और ठोस शब्दों (`low_level`) में बाँटता है और विषय को दस्तावेज़-ग्राफ़ की एंटिटी से\n"
        "मिलाता है: जिस अंश में «लाइसेंसिंग» शब्द एक बार भी नहीं आता, वह फिर भी लाइसेंसिंग के\n"
        "बारे में हो सकता है — विषय-स्तर उसे एंटिटी के उल्लेख-पते से ढूँढ लेता है। शब्द-आधारित\n"
        "परिणाम बिल्कुल पहले जैसा रहता है: विषय-स्तर केवल हिट **जोड़ता** है, हर हिट के साथ\n"
        "`match_kind` (`lexical`, `vector`, `entity`) और पता `path:start-end` होता है; बिना पते\n"
        "वाला हिट कभी नहीं दिया जाता। कुंजियाँ प्रॉम्प्ट-संस्करण के अनुसार कैश होती हैं, इसलिए\n"
        "दोहराई गई क्वेरी का कोई मूल्य नहीं। जब यह स्तर काम नहीं कर सकता, उत्तर `degraded`\n"
        "(`edition`, `llm_unavailable`, `layer_empty`, `no_keys`) में यह बताता है, और `mode=docs`\n"
        "केवल शब्द-आधारित खोज तक उतर आता है — यह दिखावा नहीं करता कि कुछ मिला ही नहीं।"
    ),
    "zh": (
        "**搜索有两层。** 带 `mode=docs` 的 `search` 会把请求拆成主题（`high_level`）与具体术语\n"
        "（`low_level`），并用主题去匹配文档图的实体：一个从未出现「许可」字样的片段，仍然可能\n"
        "在讲许可——主题层通过实体的提及地址把它找出来。词法结果保持不变：主题层只**追加**\n"
        "命中，每条都带 `match_kind`（`lexical`、`vector`、`entity`）与地址 `path:起-止`；没有\n"
        "地址的命中一律不返回。键按提示词版本缓存，因此重复提问不产生费用。当这一层无法工作\n"
        "时，回答会在 `degraded` 中说明原因（`edition`、`llm_unavailable`、`layer_empty`、\n"
        "`no_keys`），`mode=docs` 退化为普通词法，而不是假装什么都没找到。"
    ),
}


def files() -> dict[str, Path]:
    out = {"README.md": LIVE / "README.md"}
    for name in ("ru", "de", "es", "hi", "zh"):
        out[name] = LIVE / "community" / f"README.{name}.md"
    return out


def main() -> int:
    BACKUP.mkdir(parents=True, exist_ok=True)
    for name, path in files().items():
        text = path.read_text(encoding="utf-8")
        changed = False

        old_row, new_row = ROWS[name]
        if new_row in text:
            print(f"  {path.name}: строка уже правильная — пропуск")
        elif text.count(old_row) == 1:
            text = text.replace(old_row, new_row, 1)
            changed = True
        else:
            raise SystemExit(f"{name}: строка search встречается "
                             f"{text.count(old_row)} раз(а)")

        mark = TEXTS[name].splitlines()[0][:40]
        if mark in text:
            print(f"  {path.name}: абзац уже есть — пропуск")
        else:
            anchor = ANCHORS[name]
            if anchor not in text:
                raise SystemExit(f"{name}: не найден якорь абзаца: {anchor[:60]}")
            position = text.find(anchor)
            line_start = text.rfind("\n", 0, position) + 1
            text = text[:line_start] + TEXTS[name] + "\n\n" + text[line_start:]
            changed = True

        if not changed:
            continue
        shutil.copy2(path, BACKUP / path.name)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"  {path.relative_to(LIVE)}: записан")
    return 0


if __name__ == "__main__":
    sys.exit(main())
