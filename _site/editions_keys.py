"""Ключи новых строк матрицы изданий — четыре локали, точные переводы.

Ключи идут префиксом `ui.` (так их и держит каталог), поэтому правится
существующая секция `ui.page.editions.*`, а не создаётся новая.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site")

TEXTS = {
    "documents": {
        "ru_RU": "Документы — чтение, поиск по документам, проверка разметки, срез по дате",
        "en_US": "Documents — reading, document search, markup check, as-of slice",
        "de_DE": "Dokumente — Lesen, Dokumentsuche, Markup-Prüfung, Schnitt zum Datum",
        "zh_CN": "文档——读取、文档检索、标记校验、按期切片",
    },
    "excludes": {
        "ru_RU": "Управление исключениями — какие каталоги и файлы не попадают в индекс, с причиной",
        "en_US": "Exclusion management — which directories and files stay out of the index, with a reason",
        "de_DE": "Ausschlussverwaltung — welche Verzeichnisse und Dateien nicht in den Index kommen, mit Begründung",
        "zh_CN": "排除项管理——哪些目录和文件不进入索引，并说明原因",
    },
    "doc_ocr": {
        "ru_RU": "Распознавание документов — страницы сканов и изображений в текст через OCR",
        "en_US": "Document OCR — scanned and image pages turned into text",
        "de_DE": "Dokument-OCR — gescannte und Bildseiten werden zu Text",
        "zh_CN": "文档识别——扫描页与图片页转为文本（OCR）",
    },
    "doc_graph": {
        "ru_RU": "Граф документов — сущности, связи документов, темы и уровни поиска",
        "en_US": "Document graph — entities, document relations, themes and search levels",
        "de_DE": "Dokumentengraph — Entitäten, Beziehungen zwischen Dokumenten, Themen und Suchebenen",
        "zh_CN": "文档图谱——实体、文档关联、主题与检索层级",
    },
    "provenance": {
        "ru_RU": "Происхождение факта — от какого документа и до какой даты он верен, на что влияет",
        "en_US": "Fact provenance — which document it came from, until when it holds, what depends on it",
        "de_DE": "Herkunft des Fakts — aus welchem Dokument, bis wann gültig, wovon er abhängt",
        "zh_CN": "事实来源——来自哪份文档、有效期到何时、影响哪些结论",
    },
    "preflight": {
        "ru_RU": "Осмотр корпуса до индексации — чего будет стоить индекс и что не покроется",
        "en_US": "Preflight before indexing — what the index will cost and what it will miss",
        "de_DE": "Vorabprüfung vor der Indexierung — was der Index kostet und was er nicht abdeckt",
        "zh_CN": "索引前体检——索引的代价与覆盖不到的角落",
    },
    "contract_pin": {
        "ru_RU": "Пиннинг подписи операций — хеш описания подтверждается человеком; расхождение и поломка клиента видны в журнале",
        "en_US": "Operation signature pinning — a human confirms the description hash; mismatches and client breakage show in the journal",
        "de_DE": "Signatur-Pinning der Operationen — ein Mensch bestätigt den Beschreibungs-Hash; Abweichung und Client-Bruch stehen im Journal",
        "zh_CN": "操作签名固定——由人工确认描述哈希；偏差与客户端失效都会记入日志",
    },
}

CONTRACT_DRIFT = {
    "ru_RU": "Сверка замысла и кода — внешний YAML-манифест или якоря в комментариях (манифест главнее) против вычисленного графа; расхождения с адресом файл:строка",
    "en_US": "Intent vs. code — an external YAML manifest or in-code anchors (the manifest wins) against the computed graph; mismatches with a file:line address",
    "de_DE": "Absicht gegen Code — externes YAML-Manifest oder Anker in Kommentaren (Manifest hat Vorrang) gegen den berechneten Graphen; Abweichungen mit Datei:Zeile",
    "zh_CN": "意图与代码比对——外部 YAML 清单或注释内锚点（清单优先）对照计算图谱；偏差带文件:行号地址",
}

for locale in ("ru_RU", "en_US", "de_DE", "zh_CN"):
    path = ROOT / "languages" / f"site-{locale}.php"
    text = path.read_text(encoding="utf-8")
    added = 0
    for name, per_locale in TEXTS.items():
        key = f"ui.page.editions.row.{name}"
        if f"'{key}'" in text:
            continue
        anchor = "    'ui.page.editions.row.contract_drift' => "
        line = f"    '{key}' => '{per_locale[locale]}',\n"
        assert text.count(anchor) == 1, (locale, text.count(anchor))
        text = text.replace(anchor, line + anchor, 1)
        added += 1
    # текст существующей строки contract-drift приводится к новой формулировке
    import re

    pattern = re.compile(r"('ui\.page\.editions\.row\.contract_drift' => )'[^']*'")
    text, changed = pattern.subn(lambda m: m.group(1) + f"'{CONTRACT_DRIFT[locale]}'", text, count=1)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"{locale}: новых ключей {added}, contract_drift обновлён: {changed}")
