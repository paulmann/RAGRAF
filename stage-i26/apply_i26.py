# -*- coding: utf-8 -*-
"""Правки этапа И26 в дереве: README.zh.md, translations.json, RELEASE-SOURCES.md.

Порядок правила 0.0: тот же скрипт выполняется СНАЧАЛА в изолированной песочнице
(`--root <песочница>`) с приманками и только после успешной проверки — в живом
дереве.

Что делает:
1. `community/README.zh.md` — заменяется на собранный текст (LF, UTF-8 без BOM);
2. `docs/03_implementation/translations.json` — запись `zh` переводится из
   `partial` в `full`: state, version, header_requires, note; поля частичного
   состояния снимаются; `numbers_pattern` ВЫВОДИТСЯ из нового текста и сразу
   проверяется вызовом (образец, который не нашёл чисел, — отказ, а не догадка);
   перечень `incomplete_markers` не трогается: это свойство ЯЗЫКА, а не состояния;
3. `docs/03_implementation/RELEASE-SOURCES.md` §1а — строка `zh` становится
   «полный на 0.4.0», счётная фраза о частичных переводах приводится к факту,
   добавляется абзац о китайском переводе.

Запуск: python apply_i26.py --root <дерево> [--dry]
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
NEW_README = HERE / "README.zh.md"

ZH_ROW_OLD = (
    "| `README.zh.md` | **частичный перевод** | редакция 0.3.x (текст от 16.10.2026), "
    "числа поверхности и ссылки приведены к 0.4.0 27.10.2026 | уровни лицензии "
    "Community / Pro / Enterprise и порядок активации; брокер секретов; контур качества "
    "и общий индекс; операции SSO, SIEM, офлайн-лицензии и аттестации; снятые `connectors` "
    "и `fleet`; разбор документов Office/PDF; операции `route` и `neighbors` | "
    "[`README.md`](https://github.com/paulmann/RAGRAF/blob/main/README.md) — основной "
    "документ; состав возможностей по уровням — "
    "[`EULA.md`](https://github.com/paulmann/RAGRAF/blob/main/EULA.md) |"
)

ZH_ROW_NEW = (
    "| `README.zh.md` | **полный на 0.4.0** — переведён целиком (этап И26, 27.10.2026) | "
    "текущее, 27.10.2026 | ничего: те же разделы, те же числа, те же ссылки, что и в "
    "`README.md`; отличие только в языке текста и в шапке с переключателем языков | "
    "[`README.md`](https://github.com/paulmann/RAGRAF/blob/main/README.md) — основной "
    "документ на английском |"
)

COUNT_OLD = "Частичным остался один перевод — `zh`."
COUNT_NEW = "Частичных переводов не осталось: все пять приведены к текущему продукту целиком."

ZH_PARAGRAPH = """**Китайский перевод переведён целиком (этап И26, 27.10.2026).** Он был
последним частичным: текст стоял на редакции 0.3.x, с лишним разделом «使用场景»
(сценарии), которого в основном документе уже нет, с подразделом «一条命令快速安装»
вместо подразделов `README.md`, без подраздела хранилища секретов в разделе
лицензии, со старой таблицей документации и старым разделом лицензии (уровни
Community / Pro / Enterprise вместо формулировки BUSL-1.1 с четырьмя источниками
истины). Отдельно исправлен переключатель языков: строка 4 называла `README.md`
русским документом — это было верно до этапа И23 и перестало быть верным после,
когда основной документ стал английским (в ru/de/es/hi исправлено там же, в zh
оставалось). Теперь перевод повторяет `README.md` раздел в раздел: 12 разделов
`##`, 7 подразделов `###`, 11 блоков команд и 91 строка таблиц — те же и в том же
порядке, что в основном документе (проверяется профиль каждого раздела по числу
блоков команд и строк таблиц, а не сходство слов, — совпадение по числу
подразделов при другом составе дефектом не считается и дефектом не является).
Шапка называет полный перевод, версию 0.4.0 и основной документ; признака
неполноты нет; каждая относительная ссылка основного документа встречается и
здесь; числа индекса равны активной записи ревизии. Ярлык «Русский» в
переключателе оставлен намеренно: по нему проверка отличает язык перевода от
остатков оригинала, и кириллица допускается только в этой строке. Состояние
объявлено ПРАВКОЙ ДАННЫХ: запись `zh` в
`docs/03_implementation/translations.json` переведена из `partial` в `full`, и ни
одна строка `tools/check_translations.py` ради этого не менялась. Перечень
признаков неполноты по языкам (`incomplete_markers`) сохранён целиком: это
свойство языка, и без него маркер неполноты можно было бы вернуть в файл
незаметно.
"""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def derive_numbers_pattern(text: str) -> tuple[str, tuple[int, int, int]]:
    """Образец чисел индекса, ВЫВЕДЕННЫЙ из текста перевода.

    Ловушка, измеренная на этапе И25: образец вида «([\\d ]+?)\\s*个文件、…»
    на «5 165 个节点» захватывает только «5», разделителем становится сам
    пробел, и образец находит (861, 5, 1) — «совпадает» и молча даёт неверные
    числа. Поэтому третья группа ограничена литералом, который идёт после неё в
    тексте, а после вывода стоит ПРОВЕРКА: найденные числа обязаны быть равны
    числам, найденным в тексте, иначе файл не пишется.
    """
    line = next(
        (l for l in text.splitlines() if "861" in l and "67 914" in l and "RAGRAF" in l),
        None,
    )
    if line is None:
        raise SystemExit("ОТКАЗ: строка с числами индекса не найдена")
    match = re.search(
        r"(RAGRAF[^0-9]{0,40}?)([0-9][0-9 ]*?)([^0-9]{1,20}?)([0-9][0-9 ]*?)"
        r"([^0-9]{1,20}?)([0-9][0-9 ]*?)([^0-9]{1,20}?)[（(]",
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


def zh_state_block(pattern: str) -> dict:
    return {
        "path": "community/README.zh.md",
        "language": "zh",
        "state": "full",
        "version": "0.4.0",
        "note": (
            "переведён целиком на 0.4.0 (этап И26, 27.10.2026): структура разделов, "
            "ссылки и числа сверяются с README.md и с активной записью ревизии, а не "
            "берутся из шапки; ярлык «Русский» в переключателе языков оставлен "
            "намеренно — по нему проверка отличает язык перевода от остатков оригинала"
        ),
        "header_lines": 13,
        "header_requires": [
            {"pattern": "完整译本", "name": "сказано, что перевод полный"},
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
    readme = root / "community" / "README.zh.md"
    states = root / "docs" / "03_implementation" / "translations.json"
    sources = root / "docs" / "03_implementation" / "RELEASE-SOURCES.md"
    for path in (readme, states, sources):
        if not path.is_file():
            print(f"ОТКАЗ: нет {path}")
            return 2

    new_text = io.open(NEW_README, encoding="utf-8").read().replace("\r\n", "\n")
    if "\r" in new_text:
        print("ОТКАЗ: в новом тексте остались CR")
        return 2
    pattern, numbers = derive_numbers_pattern(new_text)
    print(f"образец чисел выведен из текста и проверен вызовом: {numbers}")

    # --- 1. README.zh.md ----------------------------------------------------
    old_bytes = readme.read_bytes()
    print(
        f"README.zh.md: было {len(old_bytes)} б (sha256 {digest(old_bytes)[:12]}), "
        f"стало {len(new_text.encode('utf-8'))} б "
        f"(sha256 {digest(new_text.encode('utf-8'))[:12]})"
    )

    # --- 2. translations.json ----------------------------------------------
    raw = states.read_text(encoding="utf-8")
    data = json.loads(raw)
    index = next(
        i for i, s in enumerate(data["states"]) if s.get("path") == "community/README.zh.md"
    )
    before = data["states"][index]
    if before["state"] != "partial":
        print(f"ОТКАЗ: запись zh уже в состоянии {before['state']!r} — правка применена?")
        return 2
    if before.get("partial_marker") != "本译本不完整":
        print(f"ОТКАЗ: у записи zh неожиданный признак неполноты {before.get('partial_marker')!r}")
        return 2
    markers_before = json.dumps(data.get("incomplete_markers"), ensure_ascii=False)
    data["states"][index] = zh_state_block(pattern)
    data["stage"] = "И26"
    data["declared_at"] = "2026-10-27"
    if json.dumps(data.get("incomplete_markers"), ensure_ascii=False) != markers_before:
        print("ОТКАЗ: перечень incomplete_markers изменился — это свойство языка")
        return 2
    new_json = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    check = json.loads(new_json)
    if check["states"][index]["state"] != "full":
        print("ОТКАЗ: запись zh не стала полной")
        return 2

    # --- 3. RELEASE-SOURCES.md ---------------------------------------------
    doc = sources.read_text(encoding="utf-8")
    problems = []
    if ZH_ROW_OLD not in doc:
        problems.append("строка zh в таблице §1а не найдена в ожидаемом виде")
    if COUNT_OLD not in doc:
        problems.append("фраза «Частичным остался один перевод» не найдена")
    if "переведён целиком (этап И26" in doc:
        problems.append("правка уже применена (этап И26 уже назван в строке zh)")
    if problems:
        for item in problems:
            print(f"ОТКАЗ: {item}")
        return 2
    doc = doc.replace(ZH_ROW_OLD, ZH_ROW_NEW, 1)
    doc = doc.replace(COUNT_OLD, COUNT_NEW, 1)
    anchor = COUNT_NEW + "\n"
    if anchor not in doc:
        print("ОТКАЗ: место для абзаца о китайском не найдено после правки счётной фразы")
        return 2
    doc = doc.replace(anchor, anchor + "\n" + ZH_PARAGRAPH, 1)
    # Дефект, который документ получил бы иначе: соседние строковые литералы в
    # списке склеиваются Python'ом, если после закрывающей кавычки нет запятой,
    # и в тексте появляется «…полным»),репозиторий https://…» без перевода строки.
    if "»),репозиторий" in doc or "»), репозиторий" in doc.replace("\n", ""):
        print("ОТКАЗ: склейка строк в блоке заголовка — проверять нечего, файл не пишется")
        return 2

    if args.dry:
        print("--- репетиция: файлы не записаны ---")
        print(f"translations.json: {len(raw)} → {len(new_json)} б")
        print(f"RELEASE-SOURCES.md: {len(doc)} б, строк {len(doc.splitlines())}")
        return 0

    readme.write_bytes(new_text.encode("utf-8"))
    states.write_bytes(new_json.encode("utf-8"))
    sources.write_bytes(doc.encode("utf-8"))
    print(
        f"записано: README.zh.md {len(new_text.encode('utf-8'))} б, "
        f"translations.json {len(new_json.encode('utf-8'))} б, "
        f"RELEASE-SOURCES.md {len(doc.encode('utf-8'))} б"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
