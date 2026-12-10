# -*- coding: utf-8 -*-
"""Поправить двойные обратные слэши в образце регулярного выражения мутаций.

Проверка файлов показала: в `src/ragraf/llm.py` двойной слэш стоит в СТРОКЕ
ДОКУМЕНТАЦИИ (`\\x1f` в обычной строке вычисляется в `\x1f`), поэтому там всё
верно и править нечего. А в `mutations.py` образец остался с двойными слэшами и
не находил число провалов — это и исправляется.
"""

from __future__ import annotations

from pathlib import Path

BS = chr(92)


def fix(path: Path, old: str, new: str, *, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: вхождений {count}, а должно быть одно")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{label}: исправлено")


def main() -> int:
    mut = Path(__file__).resolve().parent / "mutations.py"
    fix(mut, BS * 2 + "s*", BS + "s*", label="mutations.py: пробельный класс")
    fix(mut, BS * 2 + "d+", BS + "d+", label="mutations.py: цифровой класс")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
