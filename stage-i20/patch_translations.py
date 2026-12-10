# -*- coding: utf-8 -*-
"""Этап И20: переводы README приведены к решению «полный» либо «частичный».

Что делает скрипт, по файлам:

* `community/README.ru.md` — объявляется ЗЕРКАЛОМ основного документа: текстом
  становится `README.md` (он тоже русский), плюс шапка с переключателем языков.
  Причина: два разных русских README расходились молча, а перевод, совпадающий
  с оригиналом, — единственное состояние, которое можно проверить равенством.
* `community/README.{de,es,hi,zh}.md` — объявляются ЧАСТИЧНЫМИ: шапка называет,
  чего в них нет и на каком состоянии они остановлены; числа поверхности
  заменены на сверенные с активной записью ревизии; устаревшие разделы
  (16 языков / 55 расширений, 136 файлов поставки, прогон rev-0156) убраны;
  добавлены указатели на `EULA.md` и `edition_baseline.json`; ссылки `docs/ru/**`
  приведены к фактическим путям поставки; ссылка на непоставленный
  `docs/DEFECTS.md` заменена на существующий документ.

Режимы:
  --sandbox <каталог>   применить копию дерева в песочнице (ничего не меняет в живом)
  --apply               записать в живое дерево (с бэкапом <root>/.ragraf/backup-i20/)
  без флагов            только показать, что было бы изменено
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

LANGS = ("de", "es", "hi", "zh")

# --- тексты шапки: чего нет в переводе, на чём остановлен, где полный -------- #

HEADER = {
    "de": [
        "> **Diese Übersetzung ist unvollständig und bleibt beim Stand 0.3.x stehen.** "
        "Abschnittsbestand und Zahlen sind mit dem aktuellen Produkt abgeglichen, der Inhalt nicht: "
        "es fehlen die Lizenzstufen Community / Pro / Enterprise, der Secret-Broker, die "
        "Qualitätsschleife und der gemeinsame Index, die abgesetzten `connectors` und `fleet`, "
        "die Auswertung von Office- und PDF-Dokumenten sowie die Operationen `route` und `neighbors`. "
        "Der vollständige aktuelle Text steht im Hauptdokument [`README.md`](README.md) (russisch); "
        "welche Möglichkeiten zu welcher Lizenzstufe gehören, steht in [`EULA.md`](EULA.md) und in "
        "`src/ragraf/edition_baseline.json`. Der Stand dieser Übersetzung ist in "
        "[`docs/03_implementation/RELEASE-SOURCES.md`](docs/03_implementation/RELEASE-SOURCES.md) festgehalten.",
    ],
    "es": [
        "> **Esta traducción está incompleta y se detiene en la edición 0.3.x.** "
        "La lista de secciones y las cifras están contrastadas con el producto actual; el contenido no: "
        "faltan los niveles de licencia Community / Pro / Enterprise, el bróker de secretos, el bucle de "
        "calidad y el índice compartido, los `connectors` y `fleet` retirados, el análisis de documentos "
        "de Office y PDF, y las operaciones `route` y `neighbors`. El texto completo y vigente está en el "
        "documento principal [`README.md`](README.md) (en ruso); qué capacidades pertenecen a cada nivel "
        "de licencia consta en [`EULA.md`](EULA.md) y en `src/ragraf/edition_baseline.json`. El estado de "
        "esta traducción queda registrado en "
        "[`docs/03_implementation/RELEASE-SOURCES.md`](docs/03_implementation/RELEASE-SOURCES.md).",
    ],
    "hi": [
        "> **यह अनुवाद अधूरा है और संस्करण 0.3.x पर रुका है।** अनुभागों की सूची और संख्याएँ वर्तमान "
        "प्रोडक्ट से मिलाई गई हैं, पर सामग्री नहीं: इसमें लाइसेंस स्तर Community / Pro / Enterprise, "
        "गोप्य-सूचना ब्रोकर (secret broker), गुणवत्ता-चक्र और साझा इंडेक्स, हटाए गए `connectors` और "
        "`fleet`, Office और PDF दस्तावेज़ों का विश्लेषण, तथा `route` और `neighbors` ऑपरेशन नहीं हैं। "
        "पूरा वर्तमान पाठ मुख्य दस्तावेज़ [`README.md`](README.md) (रूसी) में है; कौन-सी क्षमता किस "
        "लाइसेंस स्तर की है — [`EULA.md`](EULA.md) और `src/ragraf/edition_baseline.json` में। इस अनुवाद "
        "की स्थिति [`docs/03_implementation/RELEASE-SOURCES.md`]"
        "(docs/03_implementation/RELEASE-SOURCES.md) में दर्ज है।",
    ],
    "zh": [
        "> **本译本不完整，停留在 0.3.x 版本。** 章节清单与数字已与当前产品核对，内容没有：译本中没有"
        "许可证层级 Community / Pro / Enterprise、机密代理（secret broker）、质量回路与共享索引、"
        "已撤下的 `connectors` 和 `fleet`、Office 与 PDF 文档解析，以及 `route` 和 `neighbors` 两个操作。"
        "完整的当前文本在主文档 [`README.md`](README.md)（俄文）；哪些能力属于哪个许可证层级，见 "
        "[`EULA.md`](EULA.md) 与 `src/ragraf/edition_baseline.json`。本译本的状态记录在 "
        "[`docs/03_implementation/RELEASE-SOURCES.md`](docs/03_implementation/RELEASE-SOURCES.md)。",
    ],
}

# --- языки и форматы вместо устаревшего «16 языков / 55 расширений» ---------- #

LANGSPARA = {
    "de": "**Neunundzwanzig Sprachen** werden über einen Syntaxbaum zerlegt (Knoten und Kanten des "
          "Graphen), vierzig weitere werden als Text angebunden — die Dateien sind über die Suche "
          "auffindbar, geben aber keine Knoten; im Formatregister stehen **84** Formate. Der vollständige "
          "Bestand an Sprachen und Formaten steht im Hauptdokument [`README.md`](README.md).",
    "es": "**Veintinueve lenguas** se analizan mediante árbol de sintaxis (nodos y aristas del grafo), "
          "otras cuarenta se conectan como texto — los archivos se encuentran por búsqueda pero no "
          "producen nodos; en el registro de formatos hay **84** formatos. La lista completa de lenguas y "
          "formatos está en el documento principal [`README.md`](README.md).",
    "hi": "**उनतीस भाषाएँ** सिंटैक्स-ट्री से पढ़ी जाती हैं (ग्राफ़ के नोड और किनारे), चालीस और पाठ के रूप में "
          "जोड़ी जाती हैं — फ़ाइलें खोज में मिलती हैं पर नोड नहीं देतीं; फ़ॉर्मैट रजिस्टर में **84** फ़ॉर्मैट हैं। "
          "भाषाओं और फ़ॉर्मैट की पूरी सूची मुख्य दस्तावेज़ [`README.md`](README.md) में है।",
    "zh": "**二十九种语言**通过语法树解析（图的节点与边），另有四十种以文本方式接入——文件可被搜索到，但不产生节点；"
          "格式登记表中共有 **84** 种格式。完整的语言与格式清单见主文档 [`README.md`](README.md)。",
}

# --- операции платных уровней: названы именами, описания — по ссылке --------- #

OPS = (", ".join(f"`{name}`" for name in (
    "quality_suite", "quality_diff", "quality_prune",
    "shared_index_status", "shared_index_publish", "shared_index_query",
    "broker_issue", "broker_rotate",
    "sso_login", "sso_map_roles", "siem_export", "siem_test",
    "license_offline", "attest_bundle",
)))

OPSLINE = {
    "de": f"Die Tabelle nennt nur die Operationen der Stufe Community. Die bezahlten Stufen sind hier "
          f"nicht beschrieben — das ist der Teil, den diese Übersetzung nicht abdeckt: {OPS}. Ihre "
          f"Zusammensetzung steht in `src/ragraf/edition_baseline.json`, die Bedingungen in "
          f"[`EULA.md`](EULA.md).",
    "es": f"La tabla recoge solo las operaciones del nivel Community. Los niveles de pago no se describen "
          f"aquí: es la parte que esta traducción no cubre — {OPS}. Su composición está en "
          f"`src/ragraf/edition_baseline.json` y las condiciones en [`EULA.md`](EULA.md).",
    "hi": f"तालिका में केवल Community स्तर के ऑपरेशन हैं। सशुल्क स्तर यहाँ नहीं समझाए गए — यही वह भाग है जो इस "
          f"अनुवाद में नहीं है: {OPS}। उनकी संरचना `src/ragraf/edition_baseline.json` में और शर्तें "
          f"[`EULA.md`](EULA.md) में हैं।",
    "zh": f"上表只列出 Community 层级的操作。付费层级在此没有说明——这正是本译本不覆盖的部分：{OPS}。"
          f"它们由 `src/ragraf/edition_baseline.json` 定义，条款见 [`EULA.md`](EULA.md)。",
}

# --- раздел «проект в числах»: сверенные числа и отказ дублировать прочее ---- #

NUMBERS = {
    "de": [
        "Zahlen werden in dieser Übersetzung nicht abgeschrieben: sie ändern sich von Etappe zu Etappe, "
        "und die Übersetzung bliebe dahinter zurück. Die geprüften Werte stehen im Hauptdokument "
        "[`README.md`](README.md) im Abschnitt „Das Projekt in Zahlen und der gemessene Prüfstand“; sie "
        "bewacht `Test-DocumentedNumbers` in [`tools/Invoke-ProjectDoctrine.ps1`]"
        "(tools/Invoke-ProjectDoctrine.ps1).",
        "",
        "Abgeglichen mit dem aktiven Revisionseintrag `rev-0376` (27.10.2026): **54** Fassadenoperationen, "
        "**61** MCP-Werkzeuge, **50** `query`-Operationen bei **21** CLI-Unterbefehlen, **29** Sprachen über "
        "den Syntaxbaum und **40** als Text, **84** Formate im Register; der eigene Index von RAGRAF — "
        "858 Dateien, 5 130 Knoten, 67 428 Kanten.",
        "",
        "Der Prüfstand, der Umfang der Lieferung und die Testläufe werden hier absichtlich nicht wiederholt: "
        "sie ändern sich, und eine abgeschriebene Zahl wäre schneller falsch als richtig.",
    ],
    "es": [
        "Las cifras no se copian en esta traducción: cambian de una etapa a otra y la traducción se "
        "quedaría atrás. Los valores comprobados están en el documento principal [`README.md`](README.md), "
        "en la sección «El proyecto en cifras y el banco de pruebas medido»; los vigila "
        "`Test-DocumentedNumbers` en [`tools/Invoke-ProjectDoctrine.ps1`]"
        "(tools/Invoke-ProjectDoctrine.ps1).",
        "",
        "Contrastado con el registro de revisión activo `rev-0376` (27.10.2026): **54** operaciones de "
        "fachada, **61** herramientas MCP, **50** operaciones `query` con **21** subcomandos de CLI, "
        "**29** lenguas por árbol de sintaxis y **40** como texto, **84** formatos en el registro; el índice "
        "propio de RAGRAF — 858 archivos, 5 130 nodos, 67 428 aristas.",
        "",
        "El banco de pruebas, el volumen de la entrega y las corridas de pruebas no se repiten aquí a "
        "propósito: cambian, y una cifra copiada sería más pronto falsa que correcta.",
    ],
    "hi": [
        "इस अनुवाद में संख्याएँ नकल करके नहीं लिखी जातीं: वे हर चरण में बदलती हैं और अनुवाद पीछे रह जाएगा। "
        "जाँची गई संख्याएँ मुख्य दस्तावेज़ [`README.md`](README.md) के «संख्याओं में परियोजना और मापा गया "
        "परीक्षण-क्षेत्र» अनुभाग में हैं; उन पर `Test-DocumentedNumbers` "
        "([`tools/Invoke-ProjectDoctrine.ps1`](tools/Invoke-ProjectDoctrine.ps1)) नज़र रखता है।",
        "",
        "सक्रिय रिविज़न रिकॉर्ड `rev-0376` (27.10.2026) से मिलाया गया: **54** फ़साड ऑपरेशन, **61** MCP "
        "औज़ार, **21** CLI उपकमांड के साथ **50** `query` ऑपरेशन, सिंटैक्स-ट्री से **29** भाषाएँ और पाठ "
        "के रूप में **40**, रजिस्टर में **84** फ़ॉर्मैट; RAGRAF का अपना इंडेक्स — 858 फ़ाइलें, 5 130 नोड, "
        "67 428 किनारे।",
        "",
        "परीक्षण-क्षेत्र, डिलीवरी का आकार और टेस्ट रन यहाँ जान-बूझकर नहीं दोहराए गए: वे बदलते हैं, और "
        "नकल की गई संख्या सही होने से पहले ग़लत हो जाती है।",
    ],
    "zh": [
        "本译本不抄写数字：数字逐阶段变化，译本必然落后。经过核对的值在主文档 [`README.md`](README.md) "
        "的「用数字看项目和实测基准」一节；由 [`tools/Invoke-ProjectDoctrine.ps1`]"
        "(tools/Invoke-ProjectDoctrine.ps1) 中的 `Test-DocumentedNumbers` 看守。",
        "",
        "与活动修订记录 `rev-0376`（2026-10-27）核对：**54** 个外观操作、**61** 个 MCP 工具、**21** 个 CLI "
        "子命令下的 **50** 个 `query` 操作、**29** 种语法树语言与 **40** 种文本语言、登记表 **84** 种格式；"
        "RAGRAF 自身索引——858 个文件、5 130 个节点、67 428 条边。",
        "",
        "基准、交付规模和测试运行在此有意不重复：它们会变化，抄下来的数字比正确更早变成错误。",
    ],
}

# --- уровни лицензии: одна поставка, три уровня ------------------------------ #

LICENSE = {
    "de": "**Lizenzstufen.** Community, Pro und Enterprise sind Stufen **einer** geschlossenen Lieferung, "
          "keine drei getrennten Zusammenstellungen: die Stufe entscheidet, was in derselben Dateisammlung "
          "offen ist, und der Übergang ist eine Lizenzaktivierung, keine Installation. Die Bedingungen "
          "stehen in [`EULA.md`](EULA.md), die Zuordnung der Möglichkeiten zu den Stufen in "
          "`src/ragraf/edition_baseline.json`; `connectors` und `fleet` gehören in keiner Stufe zum "
          "Gegenstand und sind im Entwicklungsplan genannt.",
    "es": "**Niveles de licencia.** Community, Pro y Enterprise son niveles de **una** entrega cerrada, no "
          "tres conjuntos separados: el nivel decide qué queda abierto en la misma colección de archivos, y "
          "el paso entre niveles es una activación de licencia, no una instalación. Las condiciones están "
          "en [`EULA.md`](EULA.md) y la asignación de capacidades a los niveles en "
          "`src/ragraf/edition_baseline.json`; `connectors` y `fleet` no forman parte del objeto en ningún "
          "nivel y están nombrados en el plan de desarrollo.",
    "hi": "**लाइसेंस स्तर।** Community, Pro और Enterprise एक ही बंद डिलीवरी के स्तर हैं, तीन अलग संग्रह नहीं: "
          "स्तर तय करता है कि उसी फ़ाइल-समूह में क्या खुला है, और स्तर बदलना लाइसेंस सक्रिय करना है, "
          "इंस्टॉलेशन नहीं। शर्तें [`EULA.md`](EULA.md) में, और कौन-सी क्षमता किस स्तर की — "
          "`src/ragraf/edition_baseline.json` में; `connectors` और `fleet` किसी भी स्तर के विषय में नहीं हैं "
          "और विकास योजना में नामित हैं।",
    "zh": "**许可证层级。** Community、Pro 与 Enterprise 是同一份闭源交付的层级，而不是三套独立的文件集合："
          "层级决定同一批文件中哪些是开放的，层级之间的转换是激活许可证，不是重新安装。条款见 "
          "[`EULA.md`](EULA.md)，能力与层级的对应关系见 `src/ragraf/edition_baseline.json`；"
          "`connectors` 与 `fleet` 在任何层级都不属于标的，已在开发计划中列名。",
}

# --- замена строки про непоставленный реестр дефектов ------------------------ #

DEFECTS_ROW = {
    "de": "| [`docs/03_implementation/RELEASE-SOURCES.md`](docs/03_implementation/RELEASE-SOURCES.md) | "
          "Herkunft jeder Datei der Lieferung und der Stand jeder Übersetzung |",
    "es": "| [`docs/03_implementation/RELEASE-SOURCES.md`](docs/03_implementation/RELEASE-SOURCES.md) | "
          "origen de cada archivo de la entrega y estado de cada traducción |",
    "hi": "| [`docs/03_implementation/RELEASE-SOURCES.md`](docs/03_implementation/RELEASE-SOURCES.md) | "
          "डिलीवरी की हर फ़ाइल का स्रोत और हर अनुवाद की स्थिति |",
    "zh": "| [`docs/03_implementation/RELEASE-SOURCES.md`](docs/03_implementation/RELEASE-SOURCES.md) | "
          "交付中每个文件的来源，以及每份译本的状态 |",
}

SWITCH_LABEL = {
    "de": "[Русский](README.md)",
    "es": "[Русский](README.md)",
    "hi": "[Русский](README.md)",
    "zh": "[Русский](README.md)",
}

SWITCH_COPY_LABEL = {
    "de": "[Русский (Kopie)](README.ru.md)",
    "es": "[Русский (copia)](README.ru.md)",
    "hi": "[Русский (प्रतिलिपि)](README.ru.md)",
    "zh": "[Русский (副本)](README.ru.md)",
}

# Русские вставки внутри блоков кода: замер И20 показал 20 таких строк в каждом
# переводе, включая заполнитель `-p <конфиг>`, который читатель копирует буквально.
RU_COMMENTS = {
    "установить и сразу подготовить корпус для своего проекта": {
        "de": "installieren und sofort einen Korpus für das eigene Projekt vorbereiten",
        "es": "instalar y preparar de inmediato un corpus para el propio proyecto",
        "hi": "इंस्टॉल करें और तुरंत अपने प्रोजेक्ट के लिए कॉर्पस तैयार करें",
        "zh": "安装并立即为自己的项目准备语料",
    },
    "то же плюс полная индексация (скачает модель эмбеддингов ~240 МБ)": {
        "de": "dasselbe plus vollständige Indizierung (lädt das Embedding-Modell, ~240 MB)",
        "es": "lo mismo más la indexación completa (descarga el modelo de embeddings, ~240 MB)",
        "hi": "वही, साथ में पूरी इंडेक्सिंग (एम्बेडिंग मॉडल ~240 MB डाउनलोड होगा)",
        "zh": "同上，并做完整索引（会下载嵌入模型，约 240 MB）",
    },
    "индексация без векторов: модель не скачивается, лексический поиск работает": {
        "de": "Indizierung ohne Vektoren: kein Modell-Download, die lexikalische Suche arbeitet",
        "es": "indexación sin vectores: no se descarga el modelo, la búsqueda léxica funciona",
        "hi": "वेक्टर के बिना इंडेक्सिंग: मॉडल डाउनलोड नहीं होता, लेक्सिकल खोज चलती है",
        "zh": "不建向量的索引：不下载模型，词法搜索可用",
    },
    "в сети с TLS-инспекцией (корпоративный прокси)": {
        "de": "in einem Netz mit TLS-Inspektion (Unternehmensproxy)",
        "es": "en una red con inspección TLS (proxy corporativo)",
        "hi": "TLS-निरीक्षण वाले नेटवर्क में (कॉर्पोरेट प्रॉक्सी)",
        "zh": "在带 TLS 检查的网络中（企业代理）",
    },
    "или: pip install -r requirements.txt": {
        "de": "oder: pip install -r requirements.txt",
        "es": "o: pip install -r requirements.txt",
        "hi": "या: pip install -r requirements.txt",
        "zh": "或：pip install -r requirements.txt",
    },
    "1. Подготовить корпус: найти, досоздать, пересобрать отставший индекс.": {
        "de": "1. Korpus vorbereiten: finden, bei Bedarf anlegen, veralteten Index neu bauen.",
        "es": "1. Preparar el corpus: encontrarlo, crearlo si falta, reconstruir el índice atrasado.",
        "hi": "1. कॉर्पस तैयार करें: ढूँढ़ें, ज़रूरत हो तो बनाएँ, पुराना इंडेक्स फिर से बनाएँ।",
        "zh": "1. 准备语料：找到它、缺失时创建、重建过期的索引。",
    },
    "   Корпус для незнакомого каталога создаётся этой же командой.": {
        "de": "   Ein Korpus für ein unbekanntes Verzeichnis entsteht mit demselben Befehl.",
        "es": "   El corpus de un directorio desconocido lo crea este mismo comando.",
        "hi": "   अनजान डायरेक्टरी का कॉर्पस इसी कमांड से बनता है।",
        "zh": "   陌生目录的语料正是由这条命令创建。",
    },
    "2. Проверить окружение (отчёт по 11 компонентам).": {
        "de": "2. Umgebung prüfen (Bericht über 11 Komponenten).",
        "es": "2. Comprobar el entorno (informe sobre 11 componentes).",
        "hi": "2. वातावरण जाँचें (11 घटकों पर रिपोर्ट)।",
        "zh": "2. 检查环境（11 个组件的报告）。",
    },
    "   ВНИМАНИЕ: команда ВСЕГДА возвращает код 0 — это не гейт, читайте отчёт.": {
        "de": "   ACHTUNG: der Befehl gibt IMMER Code 0 zurück — er ist keine Freigabeprüfung, lesen Sie den Bericht.",
        "es": "   ATENCIÓN: el comando SIEMPRE devuelve el código 0 — no es una puerta, lea el informe.",
        "hi": "   ध्यान दें: कमांड हमेशा कोड 0 लौटाता है — यह गेट नहीं है, रिपोर्ट पढ़ें।",
        "zh": "   注意：该命令始终返回代码 0 —— 它不是闸门，请读报告。",
    },
    "3. Спросить": {
        "de": "3. Fragen",
        "es": "3. Preguntar",
        "hi": "3. पूछें",
        "zh": "3. 提问",
    },
    "4. Свежесть: изменился ли код после индексации": {
        "de": "4. Aktualität: hat sich der Code nach der Indizierung geändert",
        "es": "4. Actualidad: ¿cambió el código después de la indexación?",
        "hi": "4. ताज़गी: इंडेक्सिंग के बाद कोड बदला क्या",
        "zh": "4. 新鲜度：索引之后代码是否改变",
    },
    "создать конфигурацию корпуса и показать путь к ней": {
        "de": "Korpuskonfiguration anlegen und den Pfad dazu ausgeben",
        "es": "crear la configuración del corpus y mostrar su ruta",
        "hi": "कॉर्पस कॉन्फ़िगरेशन बनाएँ और उसका पथ दिखाएँ",
        "zh": "创建语料配置并显示其路径",
    },
    "зарегистрировать разработку в реестре": {
        "de": "das Projekt im Register eintragen",
        "es": "registrar el proyecto en el registro",
        "hi": "प्रोजेक्ट को रजिस्ट्री में दर्ज करें",
        "zh": "把项目登记到注册表",
    },
    "полная индексация": {
        "de": "vollständige Indizierung",
        "es": "indexación completa",
        "hi": "पूरी इंडेक्सिंग",
        "zh": "完整索引",
    },
    "переиндексация + архивация журнала расхождений": {
        "de": "Neuindizierung + Archivierung des Abweichungsjournals",
        "es": "reindexación + archivo del registro de divergencias",
        "hi": "पुनः इंडेक्सिंग + बेमेल जर्नल का संग्रह",
        "zh": "重新索引 + 归档不一致日志",
    },
    "зарегистрировать различия, НЕ меняя индекс": {
        "de": "Abweichungen eintragen, OHNE den Index zu ändern",
        "es": "registrar divergencias SIN tocar el índice",
        "hi": "बेमेल दर्ज करें, इंडेक्स बदले बिना",
        "zh": "登记不一致，但不改索引",
    },
    "состояние: ревизия, покрытие, размер журнала": {
        "de": "Zustand: Revision, Abdeckung, Größe des Journals",
        "es": "estado: revisión, cobertura, tamaño del registro",
        "hi": "स्थिति: रिविज़न, कवरेज, जर्नल का आकार",
        "zh": "状态：修订、覆盖、日志大小",
    },
    "телеметрия: обращения, факты, оценка эффекта": {
        "de": "Telemetrie: Aufrufe, Fakten, Schätzung des Effekts",
        "es": "telemetría: llamadas, hechos, estimación del efecto",
        "hi": "टेलीमेट्री: कॉल, तथ्य, प्रभाव का अनुमान",
        "zh": "遥测：调用、事实、效果估计",
    },
    "или: install.ps1 -WithTruststore": {
        "de": "oder: install.ps1 -WithTruststore",
        "es": "o: install.ps1 -WithTruststore",
        "hi": "या: install.ps1 -WithTruststore",
        "zh": "或：install.ps1 -WithTruststore",
    },
    "тесты запускаются отдельными скриптами — единого раннера нет": {
        "de": "Tests laufen als einzelne Skripte — es gibt keinen gemeinsamen Runner",
        "es": "las pruebas se ejecutan como scripts sueltos — no hay un runner común",
        "hi": "टेस्ट अलग-अलग स्क्रिप्ट के रूप में चलते हैं — कोई साझा रनर नहीं है",
        "zh": "测试以独立脚本运行 —— 没有统一 runner",
    },
    "чекер конвенций проекта (14 проверок)": {
        "de": "Prüfprogramm der Projektkonventionen (14 Prüfungen)",
        "es": "verificador de convenciones del proyecto (14 comprobaciones)",
        "hi": "प्रोजेक्ट कन्वेंशन चेकर (14 जाँचें)",
        "zh": "项目约定检查器（14 项检查）",
    },
    "актуализация индекса самого RAGRAF": {
        "de": "Index von RAGRAF selbst aktualisieren",
        "es": "actualizar el índice de RAGRAF mismo",
        "hi": "RAGRAF के अपने इंडेक्स को अद्यतन करें",
        "zh": "更新 RAGRAF 自身的索引",
    },
    "задержка переиндексации": {
        "de": "Reindexierungsverzögerung",
        "es": "retraso de reindexación",
        "hi": "रीइंडेक्सिंग में देरी",
        "zh": "重新索引延迟",
    },
}

# Список языков в абзаце про разбор деревом не переводится — по нему абзац и находится.
# Разделитель зависит от языка: в немецком/испанском/хинди запятая, в китайском — «、»,
# поэтому якорь — имя TypeScript, которое встречается ровно в этом абзаце.
LANG_ANCHOR = "TypeScript"


class PatchError(RuntimeError):
    pass


def one(text: str, needle: str, what: str) -> int:
    count = text.count(needle)
    if count != 1:
        raise PatchError(f"{what}: ожидалось одно вхождение, найдено {count}: {needle!r}")
    return text.index(needle)


def patch_translation(text: str, lang: str) -> str:
    lines = text.split("\n")

    # 0. русские вставки внутри блоков кода и заполнитель `-p <конфиг>`
    text = text.replace("<конфиг>", "<config>")
    for ru, translations in RU_COMMENTS.items():
        # пример запроса стоит в коде без «#», остальные — комментарии
        needle = ru if ru.startswith("задержка") else "# " + ru
        count = text.count(needle)
        if count != 1:
            raise PatchError(f"комментарий: ожидалось одно вхождение, найдено {count}: {needle!r}")
        replacement = translations[lang] if ru.startswith("задержка") else "# " + translations[lang]
        text = text.replace(needle, replacement)

    # 1. ссылки docs/ru/** → фактические пути поставки
    text = text.replace("docs/ru/", "docs/")

    # 2. переключатель языков: README.md больше не английский, а русский основной;
    #    README.ru.md — его копия, и это в переключателе сказано
    if "[English](README.md)" not in text:
        raise PatchError("переключатель: не найден ярлык [English](README.md)")
    text = text.replace("[English](README.md)", SWITCH_LABEL[lang])
    if "[Русский](README.ru.md)" not in text:
        raise PatchError("переключатель: не найден ярлык [Русский](README.ru.md)")
    text = text.replace("[Русский](README.ru.md)", SWITCH_COPY_LABEL[lang])

    lines = text.split("\n")

    # 3. шапка о неполноте перевода — после строки с обложкой
    image_at = next((i for i, line in enumerate(lines) if "](assets/social-preview.png)" in line), None)
    if image_at is None:
        raise PatchError("шапка: не найдена строка с обложкой")
    lines[image_at + 1:image_at + 1] = [""] + HEADER[lang]

    # 4. абзац про языки и форматы
    anchors = [i for i, line in enumerate(lines) if LANG_ANCHOR in line]
    if len(anchors) != 1:
        raise PatchError(f"языки: ожидался один абзац с {LANG_ANCHOR}, найдено {len(anchors)}")
    start = anchors[0]
    end = start
    while end + 1 < len(lines) and lines[end + 1].strip():
        end += 1
    lines[start:end + 1] = [LANGSPARA[lang]]

    # 5. операции платных уровней — после абзаца с use_project
    anchor = next((i for i, line in enumerate(lines) if "`use_project`" in line), None)
    if anchor is None:
        raise PatchError("операции: не найден абзац про use_project")
    lines[anchor + 1:anchor + 1] = ["", OPSLINE[lang]]

    # 6. раздел «проект в числах»: заголовок сохраняется, тело заменяется
    row = next((i for i, line in enumerate(lines) if "`def op_*`" in line), None)
    if row is None:
        raise PatchError("числа: не найдена строка таблицы с `def op_*`")
    head = None
    for i in range(row, -1, -1):
        if lines[i].startswith("## "):
            head = i
            break
    if head is None:
        raise PatchError("числа: не найден заголовок раздела")
    tail = None
    for i in range(row, len(lines)):
        if lines[i].strip() == "---":
            tail = i
            break
    if tail is None:
        raise PatchError("числа: не найдена граница раздела")
    lines[head + 2:tail] = NUMBERS[lang] + [""]

    # 7. уровни лицензии — после первого абзаца про BUSL-1.1
    lic = next((i for i, line in enumerate(lines) if line.startswith("**[Business Source License 1.1]")), None)
    if lic is None:
        raise PatchError("лицензия: не найден первый абзац про BUSL-1.1")
    lines[lic + 1:lic + 1] = ["", LICENSE[lang]]

    # 8. строка про непоставленный docs/DEFECTS.md
    rows = [i for i, line in enumerate(lines) if "](docs/DEFECTS.md)" in line]
    if len(rows) != 1:
        raise PatchError(f"реестр дефектов: ожидалась одна строка, найдено {len(rows)}")
    lines[rows[0]] = DEFECTS_ROW[lang]

    return "\n".join(lines)


def build_ru(root: Path) -> str:
    """Зеркало основного документа: тот же текст плюс шапка с переключателем."""
    main = (root / "README.md").read_text(encoding="utf-8")
    lines = main.split("\n")
    if lines[0] != "# RAGRAF":
        raise PatchError("зеркало: основной документ не начинается с '# RAGRAF'")
    switcher = ("**Языки:** [Русский (основной)](README.md) · [Deutsch](README.de.md) · "
                "[中文](README.zh.md) · [हिन्दी](README.hi.md) · [Español](README.es.md)")
    prefix = [
        "",
        "<!-- md-i18n:switcher -->",
        switcher,
        "",
        "> Это **русская копия основного документа** [`README.md`](README.md) — он тоже на русском. "
        "Файл существует ради переключателя языков и повторяет основной текст целиком; все правки "
        "вносятся в `README.md`, а равенство проверяется сверкой (этап И20).",
    ]
    return "\n".join([lines[0]] + prefix + lines[1:])


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sandbox")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--ru-only", action="store_true",
                        help="пересобрать только зеркало README.ru.md (когда изменился README.md)")
    args = parser.parse_args()

    root = Path(args.sandbox) if args.sandbox else ROOT
    backup = ROOT / ".ragraf/backup-i20"
    plan: list[tuple[Path, bytes, bytes]] = []

    if args.ru_only:
        ru = root / "community/README.ru.md"
        before = ru.read_bytes()
        plan.append((ru, before, build_ru(root).encode("utf-8")))
    else:
        for lang in LANGS:
            path = root / f"community/README.{lang}.md"
            before = path.read_bytes()
            text = before.decode("utf-8")
            if "\r\n" in text:
                raise PatchError(f"{path}: CRLF, правка запрещена")
            after = patch_translation(text, lang).encode("utf-8")
            plan.append((path, before, after))

        ru = root / "community/README.ru.md"
        before = ru.read_bytes()
        after = build_ru(root).encode("utf-8")
        plan.append((ru, before, after))

    for path, before, after in plan:
        rel = path.relative_to(root).as_posix()
        changed = before != after
        print(f"{rel}: {len(before)} → {len(after)} байт, sha {sha(before)} → {sha(after)}"
              f" ({'изменён' if changed else 'без изменений'})")
        if "\r\n" in after.decode("utf-8"):
            raise PatchError(f"{rel}: после правки появился CRLF")
        if after.startswith(b"\xef\xbb\xbf"):
            raise PatchError(f"{rel}: после правки появился BOM")

    if root != ROOT:
        # Песочница: пишем в неё — смысл песочницы в том, чтобы увидеть результат.
        for path, before, after in plan:
            if before != after:
                path.write_bytes(after)
                print(f"песочница: записано {path.relative_to(root).as_posix()}")
        return 0

    if not args.apply:
        print("репетиция: файлы не записаны (нужен --apply)")
        return 0

    backup.mkdir(parents=True, exist_ok=True)
    for path, before, after in plan:
        if before == after:
            continue
        rel = path.relative_to(root).as_posix().replace("/", "_")
        (backup / f"{rel}.bak-20261027-i20").write_bytes(before)
        path.write_bytes(after)
        print(f"записано: {path.relative_to(root).as_posix()} (копия до правки: .ragraf/backup-i20/)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
