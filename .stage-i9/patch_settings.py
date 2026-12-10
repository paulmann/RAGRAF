"""Правка settings.py для этапа 9: ключи политики хранения.

Каждая замена проверяется на «ровно одно вхождение»: молчаливая правка не того
места — самая дорогая ошибка в файле на 1277 строк (правило проекта).
"""

from __future__ import annotations

import pathlib
import sys

PATH = pathlib.Path(r"C:\AutoClaw\RAGRAF\src\ragraf\settings.py")

DEFAULTS_ANCHOR = '''    "storage_warn_gb": 6,
}
'''

DEFAULTS_NEW = '''    "storage_warn_gb": 6,
    # --- политика хранения `.ragraf` (этап 9) ---
    # Замер 30.10.2026 (корпус ragraf, rev-0869, 945 файлов): `.ragraf` занимал
    # 26 829 МБ, из них `cpg/` 17 831 МБ — артефакты 473 ревизий, данных которых
    # в хранилищах уже нет, — и 7 729 196 строк документного слоя от 265 ревизий
    # вне истории. Чистка хвоста и VACUUM вернули 7,1 ГБ в базах (8,8 → 1,7 ГБ).
    # Сколько последних ревизий сохраняют артефакты CPG. Замер: файл CPG 15,7 МБ
    # плюс распакованный каталог Joern 25,4 МБ — около 41 МБ на ревизию, а 452
    # каталога дали 11,5 ГБ. Артефакт нужен только активной ревизии: запрос идёт
    # по ней, выгрузки старых ревизий не читаются. 0 — «только активная».
    "storage_keep_cpg_revs": 1,
    # Предел объёма временных каталогов (`cpg/tmp`, `tmp`), МБ. Замер: 613 МБ
    # при 1465 распакованных библиотеках JVM; 512 оставляет запас и отсекает
    # рост, который иначе живёт сутки.
    "storage_tmp_max_mb": 512,
    # Возраст временных файлов, после которого они удаляются, часов. Замер:
    # `out_*.json` одного запроса — 74,8 МБ; сутки — граница «запрос уже не
    # выполняется», раньше удалять нельзя.
    "storage_tmp_age_hours": 24,
    # Доля свободных страниц, при которой VACUUM оправдан, если удалять нечего.
    # Замер: после чистки 7,7 млн строк VACUUM занял 21,6 с и вернул 7,1 ГБ;
    # при доле ниже 20 % переписывать восьмигигабайтный файл бессмысленно.
    "storage_vacuum_free_percent": 20,
    # Убирать артефакты CPG и временные файлы автоматически после ротации.
    # VACUUM при этом НЕ выполняется: он блокирует файл на десятки секунд, а
    # место возвращает `ragraf compact --apply`.
    "storage_auto_compact": True,
}
'''

BOUNDS_ANCHOR = '''    "storage_warn_gb": (1, 1000),
}
'''

BOUNDS_NEW = '''    "storage_warn_gb": (1, 1000),
    # Политика хранения: верхние границы выбраны так, чтобы опечатка не выключила
    # политику молча (100 ревизий артефактов, 100 ГБ tmp, 720 часов, 90 %).
    "storage_keep_cpg_revs": (0, 100),
    "storage_tmp_max_mb": (16, 100000),
    "storage_tmp_age_hours": (1, 720),
    "storage_vacuum_free_percent": (5, 90),
}
'''

EDITABLE_ANCHOR = '''    "heuristic_edge_budget_percent",
    "storage_warn_gb",
)
'''

EDITABLE_NEW = '''    "heuristic_edge_budget_percent",
    "storage_warn_gb",
    # Политика хранения: видна администратору, потому что она решает, что
    # исчезнет с диска. Каждое значение объясняется замером в DESCRIPTIONS.
    "storage_keep_cpg_revs",
    "storage_tmp_max_mb",
    "storage_tmp_age_hours",
    "storage_vacuum_free_percent",
    "storage_auto_compact",
)
'''

BOOLEAN_ANCHOR = '''    "exclude_noisy_enabled",
)
'''

BOOLEAN_NEW = '''    "exclude_noisy_enabled",
    "storage_auto_compact",
)
'''

DESCRIPTIONS_TAIL = '''
# Политика хранения `.ragraf` (этап 9). Отдельным блоком `update`, как и ключи
# предыдущих этапов: дописывание видно в истории, а переписывание общего словаря
# скрывает, когда ключ появился и по какому замеру.
DESCRIPTIONS.update({
    "storage_keep_cpg_revs":
        "Сколько последних ревизий сохраняют артефакты CPG (файл .cpg.bin, "
        "распакованный каталог Joern и выгрузку neo4jcsv). Замер 30.10.2026: "
        "около 41 МБ на ревизию, 452 каталога дали 11,5 ГБ из 17,8 ГБ всего "
        "каталога cpg. Артефакт нужен только ревизии, по которой идут запросы; "
        "0 означает «только активная». Удалённый артефакт восстанавливается "
        "переиндексацией, данные ревизии при этом не теряются.",
    "storage_tmp_max_mb":
        "Предел объёма временных каталогов .ragraf/cpg/tmp и .ragraf/tmp. "
        "Замер 30.10.2026: 613 МБ при 1465 распакованных библиотеках JVM, "
        "которые zstd-jni не убирает за собой. Сверх предела удаляются самые "
        "старые файлы: свежий файл может быть нужен запущенному процессу.",
    "storage_tmp_age_hours":
        "Возраст временных файлов, после которого они удаляются. Замер: "
        "out_*.json одного запроса занимает 74,8 МБ и пересоздаётся следующим "
        "запросом, поэтому сутки — граница «запрос уже не выполняется». "
        "Уменьшение до часов может удалить файл работающего запроса.",
    "storage_vacuum_free_percent":
        "Доля свободных страниц, при которой VACUUM оправдан, если удалять "
        "нечего. Удаление строк место не возвращает: файл уменьшает только "
        "VACUUM. Замер 30.10.2026: 7,7 млн удалённых строк, VACUUM 21,6 с, "
        "возвращено 7,1 ГБ. Ниже порога переписывание восьмигигабайтного файла "
        "не окупается; после удаления строк VACUUM выполняется независимо.",
    "storage_auto_compact":
        "Убирать артефакты CPG и временные файлы автоматически после ротации "
        "ревизий. VACUUM при этом не выполняется: он блокирует файл на десятки "
        "секунд, а индексация — не то место, где это допустимо. Место "
        "возвращает отдельная команда ragraf compact --apply.",
})
'''


def apply_replacements() -> int:
    text = PATH.read_text(encoding="utf-8")
    if "storage_vacuum_free_percent" in text:
        print("уже применено: storage_vacuum_free_percent уже есть в файле")
        return 0
    pairs = [
        ("DEFAULTS", DEFAULTS_ANCHOR, DEFAULTS_NEW),
        ("BOUNDS", BOUNDS_ANCHOR, BOUNDS_NEW),
        ("EDITABLE", EDITABLE_ANCHOR, EDITABLE_NEW),
        ("BOOLEAN_KEYS", BOOLEAN_ANCHOR, BOOLEAN_NEW),
    ]
    for label, anchor, replacement in pairs:
        count = text.count(anchor)
        if count != 1:
            print(f"СТОП: {label}: вхождений {count}, ожидалось 1")
            return 1
        text = text.replace(anchor, replacement, 1)
    if not text.endswith("\n"):
        text += "\n"
    text += DESCRIPTIONS_TAIL
    PATH.write_text(text, encoding="utf-8", newline="\n")
    print(f"settings.py обновлён: {PATH} ({len(text)} байт)")
    return 0


if __name__ == "__main__":
    sys.exit(apply_replacements())
