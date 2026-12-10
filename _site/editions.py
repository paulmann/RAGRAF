"""Страница изданий: полоса фактов и матрица возможностей под 0.9.0.

Матрица приводится к 20 возможностям базовой линии ровно: 6 базовых, 8 Pro,
6 Enterprise. Новая строка — новая возможность, а не «упомянуть в тексте»:
иначе таблица обещает одно, а продукт умеет другое.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site")
path = ROOT / "src" / "Sections" / "Editions.php"
text = path.read_text(encoding="utf-8")

REPLACEMENTS: list[tuple[str, str]] = [
    # --- полоса фактов -----------------------------------------------------
    ("""        'value' => '54',
        'label' => Ui::t('page.editions.fact.ops', 'операции фасада'),""",
     """        'value' => '74',
        'label' => Ui::t('page.editions.fact.ops', 'операции фасада'),"""),
    ("""        'value' => '61',
        'label' => Ui::t('page.editions.fact.tools', 'инструмента MCP'),
        'note' => Ui::t('page.editions.fact.tools.note', 'Один сервер, 21 подкоманда CLI'),""",
     """        'value' => '81',
        'label' => Ui::t('page.editions.fact.tools', 'инструмент MCP'),
        'note' => Ui::t('page.editions.fact.tools.note', 'Один сервер, 26 подкоманд CLI'),"""),
    ("""        'value' => '12 / 12',
        'label' => Ui::t('page.editions.fact.caps', 'возможностей написано'),
        'note' => Ui::t('page.editions.fact.caps.note', 'Объявлено 12; все написаны и открываются лицензией своего уровня'),""",
     """        'value' => '20 / 20',
        'label' => Ui::t('page.editions.fact.caps', 'возможностей написано'),
        'note' => Ui::t('page.editions.fact.caps.note', 'Объявлено 20; все написаны и открываются лицензией своего уровня'),"""),
    # --- ядро: разделить поиск и документы ---------------------------------
    ("""            [Ui::t('page.editions.row.search', 'Поиск и чтение — векторный и лексический поиск, символы, тела функций, документы'), 'yes', 'yes', 'yes'],""",
     """            [Ui::t('page.editions.row.search', 'Поиск и чтение — векторный и лексический поиск, символы, тела функций'), 'yes', 'yes', 'yes'],
            [Ui::t('page.editions.row.documents', 'Документы — чтение, поиск по документам, проверка разметки, срез по дате'), 'yes', 'yes', 'yes'],"""),
    # --- команда и качество: добавить недостающие --------------------------
    ("""            [Ui::t('page.editions.row.secret_broker', 'Брокер секретов — аренда со сроком, распорядитель, одноразовая выдача, смена значения по плану'), 'no', 'yes', 'yes'],""",
     """            [Ui::t('page.editions.row.secret_broker', 'Брокер секретов — аренда со сроком, распорядитель, одноразовая выдача, смена значения по плану'), 'no', 'yes', 'yes'],
            [Ui::t('page.editions.row.excludes', 'Управление исключениями — какие каталоги и файлы не попадают в индекс, с причиной'), 'no', 'yes', 'yes'],
            [Ui::t('page.editions.row.doc_ocr', 'Распознавание документов — страницы сканов и изображений в текст через OCR'), 'no', 'yes', 'yes'],
            [Ui::t('page.editions.row.doc_graph', 'Граф документов — сущности, связи документов, темы и уровни поиска'), 'no', 'yes', 'yes'],
            [Ui::t('page.editions.row.provenance', 'Происхождение факта — от какого документа и до какой даты он верен, на что влияет'), 'no', 'yes', 'yes'],
            [Ui::t('page.editions.row.preflight', 'Осмотр корпуса до индексации — чего будет стоить индекс и что не покроется'), 'no', 'yes', 'yes'],"""),
    # --- организация: добавить пиннинг подписи ----------------------------
    ("""            [Ui::t('page.editions.row.contract_drift', 'Сверка замысла и кода — внешний YAML-манифест (модули, зависимости, контракты по FQN) против вычисленного графа; расхождения с адресом файл:строка'), 'no', 'no', 'yes'],""",
     """            [Ui::t('page.editions.row.contract_drift', 'Сверка замысла и кода — внешний YAML-манифест или якоря в комментариях (манифест главнее) против вычисленного графа; расхождения с адресом файл:строка'), 'no', 'no', 'yes'],
            [Ui::t('page.editions.row.contract_pin', 'Пиннинг подписи операций — хеш описания подтверждается человеком; расхождение и поломка клиента видны в журнале'), 'no', 'no', 'yes'],"""),
    # --- комментарий: устаревшее имя инструмента и числа ------------------
    ("tools/count_surface.py", "tools/surface_counts.py"),
    ("54 facade\r\n * operations, 61 MCP tools, 12 of 12 capabilities shipped",
     "74 facade\r\n * operations, 81 MCP tools, 20 of 20 capabilities shipped"),
    (" * operations, 61 MCP tools, 12 of 12 capabilities shipped",
     " * operations, 81 MCP tools, 20 of 20 capabilities shipped"),
]

for old, new in REPLACEMENTS:
    count = text.count(old)
    if count < 1:
        print(f"!! не найдено: {old.splitlines()[0][:60]}")
        continue
    text = text.replace(old, new)
    print(f"заменено ({count}): {old.splitlines()[0][:50]}")

path.write_text(text, encoding="utf-8", newline="\n")
