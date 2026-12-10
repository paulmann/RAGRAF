# -*- coding: utf-8 -*-
"""Правки этапа И25 в дереве: README.hi.md, translations.json, RELEASE-SOURCES.md.

Порядок правила 0.0: тот же скрипт выполняется СНАЧАЛА в изолированной песочнице
(`--root <песочница>`) и только после успешной проверки — в живом дереве.

Что делает:
1. `community/README.hi.md` — заменяется на собранный текст (LF, UTF-8 без BOM);
2. `docs/03_implementation/translations.json` — запись `hi` переводится из
   `partial` в `full`: state, version, header_requires, note; поля частичного
   состояния снимаются; `numbers_pattern` ВЫВОДИТСЯ из нового текста и сразу
   проверяется вызовом (образец, который не совпал, — отказ, а не догадка);
   перечень `incomplete_markers` не трогается: это свойство языка;
3. `docs/03_implementation/RELEASE-SOURCES.md` §1а — строка `hi` становится
   «полный на 0.4.0», абзацы о числе частичных переводов приводятся к факту,
   добавляется абзац о хинди.

Запуск: python apply_i25.py --root <дерево> [--dry]
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEW_README = HERE / "README.hi.md"

HI_ROW_OLD = (
    "| `README.hi.md` | **частичный перевод** | редакция 0.3.x (текст от 16.10.2026), "
    "числа поверхности и ссылки приведены к 0.4.0 27.10.2026 | уровни лицензии "
    "Community / Pro / Enterprise и порядок активации; брокер секретов; контур качества "
    "и общий индекс; операции SSO, SIEM, офлайн-лицензии и аттестации; снятые `connectors` "
    "и `fleet`; разбор документов Office/PDF; операции `route` и `neighbors` | "
    "[`README.md`](https://github.com/paulmann/RAGRAF/blob/main/README.md) — основной "
    "документ; состав возможностей по уровням — "
    "[`EULA.md`](https://github.com/paulmann/RAGRAF/blob/main/EULA.md) |"
)

HI_ROW_NEW = (
    "| `README.hi.md` | **полный на 0.4.0** — переведён целиком (этап И25, 27.10.2026) | "
    "текущее, 27.10.2026 | ничего: те же разделы, те же числа, те же ссылки, что и в "
    "`README.md`; отличие только в языке текста и в шапке с переключателем языков | "
    "[`README.md`](https://github.com/paulmann/RAGRAF/blob/main/README.md) — основной "
    "документ на английском |"
)

GERMAN_SENTENCE_OLD = (
    "Остальные два перевода (`hi`,\n`zh`) остаются частичными с прежним перечнем недостающего: этап менял состояние ОДНОГО"
)
GERMAN_SENTENCE_NEW = (
    "Остальные два перевода (`hi`,\n`zh`) оставались частичными с прежним перечнем недостающего: этап менял состояние ОДНОГО"
)

COUNT_OLD = "Частичных переводов осталось два — `hi` и `zh`."
COUNT_NEW = "Частичным остался один перевод — `zh`."

HI_PARAGRAPH = """**Хинди-перевод переведён целиком (этап И25, 27.10.2026).** Он был последним
переводом, чья шапка честно называла недостающее содержание: текст стоял на
редакции 0.3.x — без уровней лицензии, без брокера секретов, без контура качества
и общего индекса, без операций SSO, SIEM, офлайн-лицензии и аттестации, без
`route` и `neighbors`, без разбора документов Office/PDF, со старым разделом
лицензии и старой таблицей документации. Теперь он повторяет `README.md` раздел
в раздел: 12 разделов `##`, 7 подразделов `###`, 11 блоков команд и 91 строка
таблиц — те же и в том же порядке, что в основном документе (проверяется профиль
каждого раздела по числу блоков команд и строк таблиц, а не сходство слов). Шапка
называет полный перевод, версию 0.4.0 и основной документ; признака неполноты нет;
каждая относительная ссылка основного документа встречается и здесь; числа индекса
равны активной записи ревизии. Состояние объявлено ПРАВКОЙ ДАННЫХ: запись `hi`
в `docs/03_implementation/translations.json` переведена из `partial` в `full`, и ни
одна строка `tools/check_translations.py` ради этого не менялась. Отдельно назван
дефект ЧУЖОГО инструмента: линтер `ghagent doc` даёт на оглавлении хинди ложные
`md.link-anchor`, потому что `_anchor_keep` отбрасывает знаки категории `Mc`, а к ним
относятся знаки гласных деванагари; якоря в файле записаны в точном виде GitHub и
совпадают с заголовками побайтово, под дефект линтера заголовки не переписывались.
"""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def derive_numbers_pattern(text: str) -> tuple[str, tuple[int, int, int]]:
    """Образец чисел индекса, ВЫВЕДЕННЫЙ из текста перевода.

    Слова вокруг чисел не набираются заново: они берутся из самого документа, иначе
    образец и текст расходятся в составе символов деванагари (nukta), и проверка
    молча перестаёт находить числа. ASCII-цифры — единственные якоря, поэтому
    границы берутся по ним.
    """
    line = next(
        (l for l in text.splitlines() if "861" in l and "67 914" in l and "RAGRAF" in l),
        None,
    )
    if line is None:
        raise SystemExit("ОТКАЗ: строка с числами индекса не найдена")
    match = re.search(
        r"(RAGRAF[^0-9]{0,60}?)([0-9][0-9 ]*?)([^0-9]{1,30}?)([0-9][0-9 ]*?)([^0-9]{1,30}?)([0-9][0-9 ]*?)([^0-9]{1,30}?)[(]",
        line,
    )
    if not match:
        raise SystemExit(f"ОТКАЗ: числа не разобраны в строке: {line[:160]}")
    prefix, n1, sep1, n2, sep2, n3, sep3 = match.groups()
    group = "([0-9 ]+?)"
    pattern = (
        re.escape(prefix)
        + group
        + re.escape(sep1)
        + group
        + re.escape(sep2)
        + group
        + re.escape(sep3)
    )
    stated = tuple(int(x.replace(" ", "")) for x in (n1, n2, n3))
    probe = re.search(pattern, text.replace("\u00a0", " "))
    if not probe:
        raise SystemExit(f"ОТКАЗ: выведенный образец не нашёл чисел: {pattern!r}")
    got = tuple(int(x.replace(" ", "")) for x in probe.groups())
    if got != stated:
        raise SystemExit(f"ОТКАЗ: образец нашёл {got}, в тексте {stated}")
    return pattern, stated


def hi_state_block(pattern: str) -> dict:
    return {
        "path": "community/README.hi.md",
        "language": "hi",
        "state": "full",
        "version": "0.4.0",
        "note": (
            "переведён целиком на 0.4.0 (этап И25, 27.10.2026): структура разделов, "
            "ссылки и числа сверяются с README.md и с активной записью ревизии, а не "
            "берутся из шапки"
        ),
        "header_lines": 13,
        "header_requires": [
            {"pattern": "पूर्ण अनुवाद", "name": "сказано, что перевод полный"},
            {"pattern": "0\\.4\\.0", "name": "названа версия 0.4.0"},
            {"pattern": "README\\.md", "name": "назван основной документ README.md"},
        ],
        "numbers_pattern": pattern,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--dry", action="store_true")
    args = parser.parse_args()

    root = Path(args.root)
    readme = root / "community" / "README.hi.md"
    states = root / "docs" / "03_implementation" / "translations.json"
    sources = root / "docs" / "03_implementation" / "RELEASE-SOURCES.md"
    for path in (readme, states, sources):
        if not path.is_file():
            print(f"ОТКАЗ: нет {path}")
            return 2

    new_text = io.open(NEW_README, encoding="utf-8").read().replace("\r\n", "\n")
    pattern, numbers = derive_numbers_pattern(new_text)
    print(f"образец чисел выведен из текста и проверен вызовом: {numbers}")

    # --- 1. README.hi.md ----------------------------------------------------
    old_bytes = readme.read_bytes()
    print(f"README.hi.md: было {len(old_bytes)} б (sha256 {digest(old_bytes)[:12]}), "
          f"стало {len(new_text.encode('utf-8'))} б (sha256 {digest(new_text.encode('utf-8'))[:12]})")

    # --- 2. translations.json ----------------------------------------------
    raw = states.read_text(encoding="utf-8")
    data = json.loads(raw)
    index = next(i for i, s in enumerate(data["states"]) if s.get("path") == "community/README.hi.md")
    before = data["states"][index]
    marker = data["states"][index].get("partial_marker")
    if marker != "यह अनुवाद अधूरा है" and before["state"] != "full":
        print(f"ОТКАЗ: у записи hi неожиданный признак неполноты {marker!r}")
        return 2
    data["states"][index] = hi_state_block(pattern)
    data["stage"] = "И25"
    data["declared_at"] = "2026-10-27"
    new_json = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if json.loads(new_json)["states"][index]["state"] != "full":
        print("ОТКАЗ: запись hi не стала полной")
        return 2

    # --- 3. RELEASE-SOURCES.md ---------------------------------------------
    doc = sources.read_text(encoding="utf-8")
    problems = []
    if HI_ROW_OLD not in doc:
        problems.append("строка hi в таблице §1а не найдена в ожидаемом виде")
    if GERMAN_SENTENCE_OLD not in doc:
        problems.append("фраза «Остальные два перевода (hi, zh) остаются частичными» не найдена")
    if COUNT_OLD not in doc:
        problems.append("фраза «Частичных переводов осталось два» не найдена")
    if "переведён целиком (этап И25" in doc:
        problems.append("правка уже применена (этап И25 уже назван в строке hi)")
    if problems:
        for item in problems:
            print(f"ОТКАЗ: {item}")
        return 2
    doc = doc.replace(HI_ROW_OLD, HI_ROW_NEW, 1)
    doc = doc.replace(GERMAN_SENTENCE_OLD, GERMAN_SENTENCE_NEW, 1)
    doc = doc.replace(COUNT_OLD, COUNT_NEW, 1)
    anchor = COUNT_NEW + "\n"
    if anchor not in doc:
        print("ОТКАЗ: место для абзаца о хинди не найдено после правки счётной фразы")
        return 2
    doc = doc.replace(anchor, anchor + "\n" + HI_PARAGRAPH, 1)

    if args.dry:
        print("--- репетиция: файлы не записаны ---")
        print(f"translations.json: {len(raw)} → {len(new_json)} б")
        print(f"RELEASE-SOURCES.md: {len(doc)} → {len(doc)} б (строк {len(doc.splitlines())})")
        return 0

    readme.write_bytes(new_text.encode("utf-8"))
    states.write_bytes(new_json.encode("utf-8"))
    sources.write_bytes(doc.encode("utf-8"))
    print(f"записано: README.hi.md {len(new_text.encode('utf-8'))} б, "
          f"translations.json {len(new_json.encode('utf-8'))} б, "
          f"RELEASE-SOURCES.md {len(doc.encode('utf-8'))} б")
    return 0


if __name__ == "__main__":
    sys.exit(main())
