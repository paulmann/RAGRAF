# -*- coding: utf-8 -*-
"""Правка проверки переводов под новое устройство README (этап И23).

Четыре правки, каждая с проверкой «найдено ровно одно место»:

1. состояние `mirror` снимается: основной README.md переведён на английский, и
   русский файл больше не может быть его побайтовой копией — он стал таким же
   переводом. Ветка, которая никем не объявлена, — мёртвое правило;
2. в описании свойств сказано, что состояний два, а не три;
3. проверка покрытия ссылок не требует от перевода ссылки на самого себя
   (`README.ru.md` в списке целей README.md — это переключатель языка);
4. итоговая строка «граница» больше не говорит про русское зеркало.

Запуск: python patch_checker.py <путь к check_translations.py>
"""
from __future__ import annotations

import sys
from pathlib import Path

MIRROR_START = '    if kind == "mirror":\n'
FULL_START = '    elif kind == "full":\n'

DOC_OLD = """Состояний три, и каждое проверяется ФАКТОМ, а не доверием к шапке:

1. `mirror` — копия основного документа. Состояние «полный» выражено равенством:
   файл обязан совпадать с `README.md` плюс объявленное число строк шапки, а
   шапка — называть файл копией основного документа.
2. `full` — перевод, приведённый к текущему продукту целиком. Проверяется:
"""

DOC_NEW = """Состояний два, и каждое проверяется ФАКТОМ, а не доверием к шапке. Третье,
`mirror` (побайтовая копия основного документа), снято на этапе И23: основной
`README.md` переведён на английский, и русский файл перестал быть его копией —
он стал таким же переводом, как немецкий. Правило, которое никем не объявлено,
хуже отсутствующего: оно выглядит защитой, ничего не защищая.

1. `full` — перевод, приведённый к текущему продукту целиком. Проверяется:
"""

COVERAGE_OLD = """def check_link_coverage(relative: str, text: str, main_text: str) -> None:
    \"\"\"Полный перевод называет все документы, которые называет основной.\"\"\"
    required = {target.split("#", 1)[0].strip() for _, target in relative_targets(main_text)}
    present = {target.split("#", 1)[0].strip() for _, target in relative_targets(text)}
    missing = sorted(target for target in required if target and target not in present)
"""

COVERAGE_NEW = """def check_link_coverage(relative: str, text: str, main_text: str) -> None:
    \"\"\"Полный перевод называет все документы, которые называет основной.

    Ссылка на самого себя не требуется: в списке целей `README.md` стоит
    `README.ru.md` (переключатель языка), и требовать её от русского файла
    значило бы требовать самоссылку — формальность вместо свойства.
    \"\"\"
    own = POSIX_BASENAME(relative)
    required = {
        target.split("#", 1)[0].strip()
        for _, target in relative_targets(main_text)
        if target.split("#", 1)[0].strip() != own
    }
    present = {target.split("#", 1)[0].strip() for _, target in relative_targets(text)}
    missing = sorted(target for target in required if target and target not in present)
"""

BOUNDARY_OLD = """    print(
        "граница: зеркало README.ru.md русское по решению, поэтому кириллица и <конфиг> "
        "в нём проверяются равенством с README.md, а не запретом"
    )
"""

BOUNDARY_NEW = """    print(
        "граница: состояние подтверждается структурой разделов, ссылками и числами; "
        "смысл перевода машинной проверке не поддаётся и здесь не проверяется"
    )
"""

HELPER = '''

def POSIX_BASENAME(path: str) -> str:
    """Имя файла без каталога — для сравнения «ссылка ведёт на самого себя»."""
    return path.rsplit("/", 1)[-1]

'''


def replace_once(text: str, old: str, new: str, what: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОТКАЗ: {what} — место найдено {count} раз")
    return text.replace(old, new, 1)


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — путь к check_translations.py")
        return 2
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")

    start = text.find(MIRROR_START)
    end = text.find(FULL_START, start)
    if start < 0 or end < 0 or end <= start:
        print("ОТКАЗ: ветка состояния mirror не найдена целиком")
        return 2
    removed = text[start:end].count("\n")
    text = text[:start] + '    if kind == "full":\n' + text[end + len(FULL_START):]
    print(f"снята ветка mirror: строк {removed}")

    text = replace_once(text, DOC_OLD, DOC_NEW, "описание состояний в шапке модуля")
    text = replace_once(text, COVERAGE_OLD, COVERAGE_NEW, "проверка покрытия ссылок")
    text = replace_once(text, BOUNDARY_OLD, BOUNDARY_NEW, "строка «граница» в отчёте")
    text = replace_once(
        text,
        'if state["state"] not in ("mirror", "full", "partial"):',
        'if state["state"] not in ("full", "partial"):',
        "список допустимых состояний",
    )
    text = replace_once(
        text,
        'f"{state[\'state\']!r}, а известно три: mirror, full, partial"',
        'f"{state[\'state\']!r}, а известно два: full, partial"',
        "сообщение о неизвестном состоянии",
    )
    text = replace_once(
        text,
        "def count_headings(",
        HELPER.strip("\n") + "\n\ndef count_headings(",
        "место для вспомогательной функции",
    )

    path.write_bytes(text.encode("utf-8"))
    print(f"записано: {path} ({len(text.encode('utf-8'))} б)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
