# -*- coding: utf-8 -*-
"""Правка: правила «кириллица» и «заполнитель <конфиг>» — только для нерусских переводов.

Почему это не ослабление проверки. Оба правила ловят ОСТАТКИ русского оригинала в
переводе на другой язык: кириллицу, оставшуюся вне ярлыка «Русский», и русский
заполнитель `<конфиг>` в примерах команд. Для русского перевода кириллица — это
язык, а `<конфиг>` — часть русской команды, поэтому правило, применённое к нему,
объявляет дефектом сам факт существования файла (измерено: 198 строк кириллицы и
13 строк заполнителя на первом же прогоне).

Правило становится свойством, объявленным данными: `native_cyrillic` в
`translations.json`. Молчаливого пропуска нет — инструмент печатает наблюдение о
том, что правило к этому переводу не применяется и почему.

Запуск: python patch_checker2.py <путь к check_translations.py>
"""
from __future__ import annotations

import sys
from pathlib import Path

COMMON_OLD = """def check_common(relative: str, lines: list[str], text: str,
                 delivered: set[str] | None) -> list[int]:
    \"\"\"Свойства, одинаковые для любого состояния перевода.\"\"\"
    for forbidden in FORBIDDEN_LINKS:
"""

COMMON_NEW = """def check_common(relative: str, lines: list[str], text: str,
                 delivered: set[str] | None, native_cyrillic: bool = False) -> list[int]:
    \"\"\"Свойства, одинаковые для любого состояния перевода.

    Два из них — «кириллица вне ярлыка» и «русский заполнитель в командах» —
    ловят ОСТАТКИ русского оригинала в переводе на другой язык. Для перевода, у
    которого русский и есть язык (`native_cyrillic` в объявлении), они
    превращаются в наблюдение: иначе правило объявляло бы дефектом сам файл.
    \"\"\"
    for forbidden in FORBIDDEN_LINKS:
"""

CYR_OLD = """    in_fence = False
    code_blocks = 0
    code_cyrillic: list[tuple[int, str]] = []
    outside: list[tuple[int, str]] = []
"""

CYR_NEW = """    if native_cyrillic:
        expect(True, "", ok_note=(
            f"{relative}: кириллица — язык этого перевода, правило о кириллице вне "
            f"ярлыка к нему не применяется"
        ))
        expect(True, "", ok_note=(
            f"{relative}: заполнитель <конфиг> — часть русской команды, правило о "
            f"заполнителе к этому переводу не применяется"
        ))
        in_fence = False
        code_blocks = 0
        for line in lines:
            if FENCE.match(line):
                in_fence = not in_fence
                if in_fence:
                    code_blocks += 1
        expect(
            code_blocks > 0,
            f"{relative}: не найдено ни одного блока команд — проверять нечего, а это "
            f"документ с примерами",
        )
        links = relative_targets(text)
        if delivered is None:
            expect(
                False,
                f"{relative}: ссылки не проверены — состав поставки неизвестен "
                f"(переводов со ссылками {len(links)})",
            )
        else:
            for index, target in links:
                if forbidden_path(target):
                    continue
                expect(
                    resolve(target, delivered),
                    f"{relative}:{index}: ссылка {target!r} не указывает на файл поставки",
                )
        return placeholder_lines

    in_fence = False
    code_blocks = 0
    code_cyrillic: list[tuple[int, str]] = []
    outside: list[tuple[int, str]] = []
"""

CALLS = [
    ('        check_common(declared, lines, text, delivered)\n',
     '        check_common(declared, lines, text, delivered,\n'
     '                     bool(state.get("native_cyrillic")))\n'),
]


def replace_once(text: str, old: str, new: str, what: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОТКАЗ: {what} — место найдено {count} раз")
    return text.replace(old, new, 1)


def replace_all(text: str, old: str, new: str, what: str, expected: int) -> str:
    count = text.count(old)
    if count != expected:
        raise SystemExit(f"ОТКАЗ: {what} — мест найдено {count}, ожидалось {expected}")
    return text.replace(old, new)


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — путь к check_translations.py")
        return 2
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")

    text = replace_once(text, COMMON_OLD, COMMON_NEW, "определение check_common")
    text = replace_once(text, CYR_OLD, CYR_NEW, "блок проверки кириллицы")
    for old, new in CALLS:
        text = replace_all(text, old, new, "вызов check_common", 2)
    path.write_bytes(text.encode("utf-8"))
    print(f"записано: {path} ({len(text.encode('utf-8'))} б)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
