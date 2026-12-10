"""Актуализация состояния RAGRAF 26.10.2026: числа и бюджет паспорта.

Измерено прогоном чекера: 4 находки.
1. README называет размеры индекса rev-0334 (829 / 4 982 / 64 951), активная
   ревизия — rev-0339 (834 / 4 983 / 64 887); числа реестра тоже отстали
   (37/29 и дата 25.10.2026 против 42/33 и 26.10.2026).
2. AGENTS.md занимает 64 711 Б при бюджете 65 536 — запас 825 вместо ≥ 2 000.
   Лимит НЕ поднимается: бюджет инструкций агента — ограничение владельца.
   Сжимаются три места, каждое из которых дублирует другой файл:
     §7 — первый абзац повторяет карту из context §14 (она там дословно);
     §9 — «короткая форма» повторяет context §10 («Перечень дословно живёт там»);
     §6 — установка PyNaCl: остаётся суть и адрес, уходит рассказ.
3. AGENTS.md:580 ссылается на `pyproject.toml:64` без объявленной пары.

Каждое сжатие уменьшает файл; ни один факт не теряется — он остаётся в файле,
которому принадлежит, и это проверяется ссылкой в тексте.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")


def edit_simple(path: Path, pairs: list[tuple[str, str]]) -> int:
    text = path.read_text(encoding="utf-8")
    for old, new in pairs:
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ {path.name}: фрагмент встречается {count} раз: {old[:60]!r}")
            raise SystemExit(1)
        text = text.replace(old, new)
    path.write_bytes(text.encode("utf-8"))
    return len(pairs)


def replace_span(path: Path, first_line: str, last_line: str, body: list[str]) -> int:
    """Заменить строки от first_line до last_line включительно на body."""
    lines = path.read_text(encoding="utf-8").splitlines()
    starts = [i for i, line in enumerate(lines) if line == first_line]
    if len(starts) != 1:
        print(f"ОТКАЗ {path.name}: начало блока найдено {len(starts)} раз: {first_line[:50]!r}")
        raise SystemExit(1)
    start = starts[0]
    ends = [i for i in range(start, len(lines)) if lines[i] == last_line]
    if not ends:
        print(f"ОТКАЗ {path.name}: конец блока не найден: {last_line[:50]!r}")
        raise SystemExit(1)
    end = ends[0]
    removed = len("\n".join(lines[start:end + 1]).encode("utf-8"))
    added = len("\n".join(body).encode("utf-8"))
    lines[start:end + 1] = body
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    return removed - added


def main() -> int:
    readme = ROOT / "README.md"
    edit_simple(readme, [
        ("Публикуемые числа (сверены 25.10.2026;", "Публикуемые числа (сверены 26.10.2026;"),
        ("собственный индекс RAGRAF — 829 файлов, 4 982 узел и 64 951 рёбер",
         "собственный индекс RAGRAF — 834 файла, 4 983 узла и 64 887 рёбер"),
        ("**по реестру на 25.10.2026: 37 корпусов, 29 проиндексированы**",
         "**по реестру на 26.10.2026: 42 корпуса, 33 проиндексированы**"),
    ])
    print("  README.md: числа индекса и реестра приведены к rev-0339 и реестру 26.10.2026")

    agents = ROOT / "AGENTS.md"
    before = agents.stat().st_size

    gain = replace_span(
        agents,
        "Карта файлов по задачам (свежесть и ревизии, дубли, языки и исключения, реестр,",
        "файлов — справка, а не правило.",
        [
            "Карта файлов по задачам перенесена дословно в `docs/AGENTS-context.md`,",
            "раздел 14: паспорт обязан оставаться в бюджете инструкций агента, а карта —",
            "справка, а не правило.",
        ])
    print(f"  AGENTS.md §7: −{gain} Б (карта живёт в context §14)")

    gain = replace_span(
        agents,
        "Что не подтверждено и требует проверки при первой возможности. Перечень дословно",
        "добавление колонок и молча выпадает на не-MySQL диалектах.",
        [
            "Что не подтверждено и требует проверки при первой возможности — дословно в",
            "`docs/AGENTS-context.md`, раздел 10: перечень, даты и замеры (числа в старых",
            "документах, `selftest` как гейт, отказ экспорта CPG, штатный интерпретатор,",
            "схема из миграций). Второй копии здесь нет намеренно: две копии одного",
            "перечня расходятся, и расходятся молча.",
        ])
    print(f"  AGENTS.md §9: −{gain} Б (перечень живёт в context §10)")

    gain = replace_span(
        agents,
        "**Установка окружения (проверено 26.10.2026 на `C:\\AutoClaw\\RAGRAF\\.venv`).**",
        "После установки MCP-сервер нужно перезапустить — PyNaCl читается при импорте.",
        [
            "**Установка окружения.** Хранилище секретов и проверка подписи лицензии требуют",
            "PyNaCl: он объявлен необязательным набором `secrets` (`pyproject.toml:64`). Без него",
            "`vault.py` выставляет `crypto_missing`, а издание **молча понижается до community**",
            "при живом файле лицензии. Правильная установка — `pip install -e \".[secrets]\"` или",
            "`pip install -r requirements.txt`, затем `python tools/ragraf.py edition` (ожидается",
            "`valid`, а не `unverifiable`); MCP-сервер перезапустить — PyNaCl читается при импорте.",
        ])
    print(f"  AGENTS.md §6 (PyNaCl): −{gain} Б")

    after = agents.stat().st_size
    print(f"  AGENTS.md: {before} → {after} Б, запас бюджета {65536 - after}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
