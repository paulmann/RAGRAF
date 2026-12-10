"""Одна закрытая поставка: единый инвентарь прав вместо двух.

Решение владельца 26.10.2026: пользователь Enterprise при переходе с Pro не
устанавливает ничего — активирует лицензию, и функции расширяются. Значит
коммерческая поставка ОДНА (Enterprise), а Pro остаётся УРОВНЕМ ЛИЦЕНЗИИ внутри
неё. Двух инвентарей («добавка Pro» + «добавка Enterprise») в такой схеме быть не
может: проверка `check_pro_delivery.py` собирает инвентари по цепочке изданий, а
цепочка стала короткой — Community → Enterprise.

Скрипт склеивает блоки обоих инвентарей ВЕРБАТИМ (шапки и `schema` отбрасываются),
чтобы ни одна строка прав не переписывалась руками.
"""
from __future__ import annotations

import sys
import tomllib
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
PRO = ROOT / "pro/inventory.toml"
ENTERPRISE = ROOT / "enterprise/inventory.toml"

HEADER = """# RAGRAF Enterprise — инвентарь прав единственной закрытой поставки.
#
# Почему инвентарь один. Решение владельца 26.10.2026: переход с Pro на Enterprise
# не требует установки — активируется лицензия, и функции расширяются. Значит
# поставка ОДНА (Enterprise), а Pro — уровень лицензии внутри неё. Проверка
# `tools/release/check_pro_delivery.py` собирает инвентари по цепочке изданий
# (Community → Enterprise) и требует полноты: возможность платного уровня обязана
# быть названа здесь ровно один раз.
#
# Поле `edition` в блоке — это УРОВЕНЬ ЛИЦЕНЗИИ (`pro` или `enterprise`), а не
# отдельный пакет: оно обязано совпадать с `edition` в
# `src/ragraf/edition_baseline.json`, иначе возможность окажется обещана не тому
# покупателю.
#
# Чего здесь НЕТ намеренно: пересказа полей `title` и `planned` из базовой линии.
# Пересказ расходится с источником на первой правке — этот класс дефекта в проекте
# измерен (документ говорил «не написаны» о возможностях, которые уже были
# написаны и проверены). Инвентарь называет ГДЕ лежит код.

schema = 1

"""


def blocks(text: str) -> list[str]:
    """Куски файла, начинающиеся с [[...]] — без шапки и без schema."""
    result: list[str] = []
    current: list[str] = []
    for line in text.splitlines():
        if line.startswith("[["):
            if current:
                result.append("\n".join(current).strip("\n"))
            current = [line]
        elif current:
            current.append(line)
    if current:
        result.append("\n".join(current).strip("\n"))
    return result


def names(chunks: list[str]) -> list[str]:
    return [chunk.split('feature = "', 1)[1].split('"', 1)[0] for chunk in chunks]


def main() -> int:
    pro_chunks = blocks(PRO.read_text(encoding="utf-8"))
    ent_chunks = blocks(ENTERPRISE.read_text(encoding="utf-8"))
    print(f"блоков в pro: {len(pro_chunks)} {names(pro_chunks)}")
    print(f"блоков в enterprise: {len(ent_chunks)} {names(ent_chunks)}")

    duplicates = sorted(set(names(pro_chunks)) & set(names(ent_chunks)))
    if duplicates:
        print(f"ОТКАЗ: возможность названа в двух инвентарях: {duplicates}")
        return 1

    body = HEADER + "\n\n".join(pro_chunks + ent_chunks) + "\n"
    parsed = tomllib.loads(body)
    merged = [item["feature"] for item in parsed.get("shipped", []) + parsed.get("declared", [])]
    print(f"склеено возможностей: {len(merged)} {merged}")

    ENTERPRISE.write_bytes(body.encode("utf-8"))
    print(f"  enterprise/inventory.toml: {ENTERPRISE.stat().st_size} Б")
    return 0


if __name__ == "__main__":
    sys.exit(main())
