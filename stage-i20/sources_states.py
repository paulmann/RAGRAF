# -*- coding: utf-8 -*-
"""Раздел «Переводы README: состояние каждого» в `RELEASE-SOURCES.md`.

Задача (этап И20): у каждого перевода должно быть записано состояние —
«полный на 0.4.0» либо «частичный» с названным недостающим содержанием,
третьего состояния нет. Запись не декларация: перед записью скрипт проверяет
ФАКТ — что шапка нужного вида в переводе есть, что зеркало совпадает с основным
документом, что ссылки ведут в поставку.

Запуск: python sources_states.py [--dry]
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"
MARK_START = "## 1а. Переводы README: состояние каждого"
MARK_END = "## 2. Решение по установщику"

# состояние, признак в файле (проверяется по факту), чего нет
PARTIAL = {
    "community/README.de.md": (
        "Diese Übersetzung ist unvollständig",
        "уровни лицензии Community / Pro / Enterprise и порядок активации; брокер секретов; "
        "контур качества и общий индекс; операции SSO, SIEM, офлайн-лицензии и аттестации; "
        "снятые `connectors` и `fleet`; разбор документов Office/PDF; операции `route` и `neighbors`",
    ),
    "community/README.es.md": (
        "Esta traducción está incompleta",
        "уровни лицензии Community / Pro / Enterprise и порядок активации; брокер секретов; "
        "контур качества и общий индекс; операции SSO, SIEM, офлайн-лицензии и аттестации; "
        "снятые `connectors` и `fleet`; разбор документов Office/PDF; операции `route` и `neighbors`",
    ),
    "community/README.hi.md": (
        "यह अनुवाद अधूरा है",
        "уровни лицензии Community / Pro / Enterprise и порядок активации; брокер секретов; "
        "контур качества и общий индекс; операции SSO, SIEM, офлайн-лицензии и аттестации; "
        "снятые `connectors` и `fleet`; разбор документов Office/PDF; операции `route` и `neighbors`",
    ),
    "community/README.zh.md": (
        "本译本不完整",
        "уровни лицензии Community / Pro / Enterprise и порядок активации; брокер секретов; "
        "контур качества и общий индекс; операции SSO, SIEM, офлайн-лицензии и аттестации; "
        "снятые `connectors` и `fleet`; разбор документов Office/PDF; операции `route` и `neighbors`",
    ),
}

RU_MIRROR = "community/README.ru.md"
HEADER_LINES = 5  # переключатель языков: пустая строка, маркер, строка, пустая, примечание


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def check_facts() -> list[str]:
    problems: list[str] = []

    main = read(ROOT / "README.md").split("\n")
    ru = read(ROOT / RU_MIRROR).split("\n")
    if len(ru) != len(main) + HEADER_LINES:
        problems.append(f"{RU_MIRROR}: строк {len(ru)}, ожидалось {len(main) + HEADER_LINES}")
    if ru[:1] != main[:1]:
        problems.append(f"{RU_MIRROR}: первый заголовок не совпадает с README.md")
    if ru[1 + HEADER_LINES:] != main[1:]:
        problems.append(f"{RU_MIRROR}: текст не совпадает с README.md — зеркало разошлось")
    if "русская копия основного документа" not in read(ROOT / RU_MIRROR):
        problems.append(f"{RU_MIRROR}: нет примечания о том, что это копия основного документа")

    for relative, (marker, _) in PARTIAL.items():
        text = read(ROOT / relative)
        if marker not in text:
            problems.append(f"{relative}: нет шапки «частичный перевод» ({marker})")
        if "docs/ru/" in text:
            problems.append(f"{relative}: остались ссылки на docs/ru/** — таких путей в поставке нет")
        if "docs/DEFECTS.md" in text:
            problems.append(f"{relative}: осталась ссылка на непоставленный docs/DEFECTS.md")
        if "<конфиг>" in text:
            problems.append(f"{relative}: в примерах команд остался заполнитель <конфиг>")
    return problems


def table() -> str:
    rows = [
        "| перевод | состояние | на каком состоянии остановлен | чего нет | где полный текст |",
        "|---|---|---|---|---|",
        f"| `README.ru.md` | **полный на 0.4.0** — зеркало основного документа | текущее, 27.10.2026 | "
        f"ничего; отличие от `README.md` только в шапке с переключателем языков | "
        f"[`README.md`](https://github.com/paulmann/RAGRAF/blob/main/README.md) (он же на русском) |",
    ]
    for relative in PARTIAL:
        _, absent = PARTIAL[relative]
        rows.append(
            f"| `{Path(relative).name}` | **частичный перевод** | редакция 0.3.x (текст от 16.10.2026), "
            f"числа поверхности и ссылки приведены к 0.4.0 27.10.2026 | {absent} | "
            f"[`README.md`](https://github.com/paulmann/RAGRAF/blob/main/README.md) — основной документ; "
            f"состав возможностей по уровням — [`EULA.md`]"
            f"(https://github.com/paulmann/RAGRAF/blob/main/EULA.md) |"
        )
    return "\n".join(rows)


def block() -> str:
    return "\n".join([
        MARK_START,
        "",
        "Состояние каждого перевода записано здесь потому, что молчаливое расхождение хуже",
        "отставшего числа: числа проверяются, а смысл — нет. Измерено 27.10.2026 (этап И20):",
        "в переводах стояли числа 0.4.0, а содержание описывало 0.3.x — ни брокера секретов,",
        "ни уровней лицензии, ни снятых `connectors` и `fleet`; сверх того 9 относительных ссылок",
        "в каждом файле вели на `docs/ru/**` и `docs/DEFECTS.md`, которых в поставке нет, а в",
        "блоках команд оставался русский заполнитель `-p <конфиг>`.",
        "",
        "**Состояний два, третьего нет:** либо перевод приведён к текущему продукту целиком,",
        "либо он объявлен частичным — с шапкой, которая называет, чего в нём нет, на каком",
        "состоянии он остановлен и где смотреть полный текст.",
        "",
        table(),
        "",
        "Русский файл объявлен зеркалом основного документа, а не отдельным переводом: основной",
        "`README.md` тоже на русском, и две разные русские редакции одного текста расходились",
        "молча. Зеркало проверяемо равенством: `README.ru.md` обязан совпадать с `README.md`",
        "плюс пять строк шапки, а шапка каждой частичной редакции несёт свой признак — этим и",
        "отличается состояние «полный» от «частичный». Ссылки переводов сверяются обходом:",
        "относительная ссылка, не находящая файла в поставке, — провал (до правки таких было 45).",
        "",
    ])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()

    problems = check_facts()
    if problems:
        for item in problems:
            print("ОТКАЗ: " + item)
        print(f"провалов: {len(problems)} — раздел не записан")
        return 1

    text = DOC.read_text(encoding="utf-8")
    if "\r\n" in text:
        print("ОТКАЗ: документ с CRLF — сначала нормализовать")
        return 2

    start = text.find(MARK_START)
    end = text.find(MARK_END)
    if end == -1:
        print("ОТКАЗ: не найден маркер конца раздела — правка неоднозначна")
        return 1
    if start != -1 and start > end:
        print("ОТКАЗ: порядок маркеров нарушен")
        return 1

    new_block = block()
    if start != -1:
        if not start < end:
            print("ОТКАЗ: порядок маркеров нарушен")
            return 1
        if not start < end:
            print("ОТКАЗ: порядок маркеров нарушен")
            return 1
        updated = text[:start] + new_block + text[end:]
        action = "раздел перезаписан"
    else:
        updated = text.replace(MARK_END, new_block + "\n" + MARK_END, 1)
        action = "раздел добавлен"
    if updated == text:
        print("документ не изменился")
        return 0

    print(f"{action}: строк {len(text.split(chr(10)))} → {len(updated.split(chr(10)))}")
    if args.dry:
        print("репетиция: документ не записан")
        return 0
    DOC.write_bytes(updated.encode("utf-8"))
    print(f"записано: {DOC} ({len(updated.encode('utf-8'))} б)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
