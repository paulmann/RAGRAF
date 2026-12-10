"""Правка §1а в RELEASE-SOURCES.md для этапа И24 (испанский перевод полный)."""
from __future__ import annotations

import io
import sys

PATH = r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i24\ref\RELEASE-SOURCES.md"

ES_ROW_OLD = (
    "| `README.es.md` | **частичный перевод** | редакция 0.3.x (текст от 16.10.2026), "
    "числа поверхности и ссылки приведены к 0.4.0 27.10.2026 | уровни лицензии "
    "Community / Pro / Enterprise и порядок активации; брокер секретов; контур качества "
    "и общий индекс; операции SSO, SIEM, офлайн-лицензии и аттестации; снятые "
    "`connectors` и `fleet`; разбор документов Office/PDF; операции `route` и `neighbors` |"
)

ES_ROW_NEW = (
    "| `README.es.md` | **полный на 0.4.0** — переведён целиком (этап И24, 27.10.2026) | "
    "текущее, 27.10.2026 | ничего: те же разделы, те же числа, те же ссылки, что и в "
    "`README.md`; отличие только в языке текста и в шапке с переключателем языков |"
)

TAIL_OLD = "Остальные три перевода (`es`, `hi`,"
TAIL_NEW = "Остальные два перевода (`hi`,"

ANCHOR_OLD = (
    "языка, и объявление об этом живёт в одном месте — "
    "`docs/03_implementation/translations.json`.\n"
)

NEW_PARAGRAPH = (
    "\n**Испанский перевод переведён целиком (этап И24, 27.10.2026).** Он был последним\n"
    "из тех, у кого шапка честно называла недостающее содержание; теперь он повторяет\n"
    "`README.md` раздел в раздел: 12 разделов `##`, 7 подразделов `###`, 11 блоков команд\n"
    "и 91 строка таблиц — те же и в том же порядке, что в основном документе (именно это и\n"
    "проверяется: профиль каждого раздела по числу блоков команд и строк таблиц, а не\n"
    "сходство слов). Шапка называет полный перевод, версию 0.4.0 и основной документ;\n"
    "признака неполноты нет; каждая относительная ссылка основного документа встречается и\n"
    "здесь; числа индекса равны активной записи ревизии. Состояние объявлено ПРАВКОЙ ДАННЫХ:\n"
    "запись `es` в `docs/03_implementation/translations.json` переведена из `partial` в\n"
    "`full`, — и ни одна строка `tools/check_translations.py` ради этого не менялась. Это и\n"
    "было целью этапа И21: объявление живёт в данных, проверка только подтверждает его.\n"
    "Частичных переводов осталось два — `hi` и `zh`.\n"
)


def replace_once(text: str, old: str, new: str, name: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОТКАЗ: якорь «{name}» встречается {count} раз вместо одного")
    return text.replace(old, new)


def main() -> int:
    text = io.open(PATH, encoding="utf-8", newline="").read()
    original = text
    text = replace_once(text, ES_ROW_OLD, ES_ROW_NEW, "строка es в таблице §1а")
    text = replace_once(text, TAIL_OLD, TAIL_NEW, "остальные три перевода")
    text = replace_once(text, ANCHOR_OLD, ANCHOR_OLD + NEW_PARAGRAPH, "вставка абзаца об es")
    if text == original:
        raise SystemExit("ОТКАЗ: текст не изменился")
    io.open(PATH, "w", encoding="utf-8", newline="").write(text)
    print(f"записано: {len(text)} символов (было {len(original)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
