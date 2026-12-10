# -*- coding: utf-8 -*-
"""Правка: перечень признаков неполноты объявляется данными и покрывает все языки.

Измеренный дефект (этап И23, порча «вернуть в de признак неполноты»): проверка
брала маркеры только у тех переводов, которые СЕЙЧАС объявлены частичными. После
того как немецкий стал полным, его маркер исчез из перечня — и вернуть его в файл
стало можно незаметно (порча прошла с кодом 0). Перечень признаков неполноты —
это свойство ЯЗЫКА, а не текущего состояния перевода: он обязан быть полным
независимо от того, полон перевод или нет.

Правки:
1. в объявление состояний добавляется список `incomplete_markers` (шесть языков);
2. проверка берёт перечень оттуда, а при его отсутствии — прежним способом
   (из состояний), чтобы объявление без нового поля не отключало проверку молча.

Запуск: python patch_markers.py <make_translations_json.py> <check_translations.py>
"""
from __future__ import annotations

import sys
from pathlib import Path

MARKERS_BLOCK = '''INCOMPLETE_MARKERS = [
    {"language": "en", "marker": "This translation is incomplete"},
    {"language": "ru", "marker": "неполный перевод"},
    {"language": "de", "marker": "Diese Übersetzung ist unvollständig"},
    {"language": "es", "marker": "Esta traducción está incompleta"},
    {"language": "hi", "marker": "यह अनुवाद अधूरा है"},
    {"language": "zh", "marker": "本译本不完整"},
]

STATES = ['''

MAKER_OLD = "STATES = ["
DOC_OLD = '''    "gaps": GAPS,
    "states": STATES,'''
DOC_NEW = '''    "gaps": GAPS,
    "incomplete_markers": INCOMPLETE_MARKERS,
    "states": STATES,'''

CHECK_OLD = '''        markers = [
            (state.get("language", "?"), state["partial_marker"])
            for state in data["states"]
            if state.get("partial_marker")
        ]'''
CHECK_NEW = '''        # Перечень признаков неполноты — свойство ЯЗЫКА, а не текущего состояния:
        # иначе маркер языка, ставшего полным, выпадает из перечня, и вернуть его
        # в файл можно незаметно (измерено на порче «вернуть маркер в de»).
        markers = [
            (item.get("language", "?"), item["marker"])
            for item in (data.get("incomplete_markers") or [])
            if isinstance(item, dict) and item.get("marker")
        ]
        if not markers:
            markers = [
                (state.get("language", "?"), state["partial_marker"])
                for state in data["states"]
                if state.get("partial_marker")
            ]'''


def replace_once(text: str, old: str, new: str, what: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОТКАЗ: {what} — место найдено {count} раз")
    return text.replace(old, new, 1)


def main() -> int:
    if len(sys.argv) != 3:
        print("ОТКАЗ: нужны два аргумента — генератор объявления и проверка")
        return 2
    maker = Path(sys.argv[1])
    checker = Path(sys.argv[2])

    text = maker.read_text(encoding="utf-8")
    text = replace_once(text, MAKER_OLD, MARKERS_BLOCK, "список состояний в генераторе")
    text = replace_once(text, DOC_OLD, DOC_NEW, "документ объявления")
    maker.write_bytes(text.encode("utf-8"))
    print(f"записано: {maker}")

    text = checker.read_text(encoding="utf-8")
    text = replace_once(text, CHECK_OLD, CHECK_NEW, "перечень маркеров в проверке")
    checker.write_bytes(text.encode("utf-8"))
    print(f"записано: {checker}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
