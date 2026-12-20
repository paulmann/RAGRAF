"""Термины: глоссарий, стемминг, ограничитель точности, выученные пары.

Что закрепляется
    1. Глоссарий читается и содержит ядро + языковые разделы; языковой раздел
       не применяется к корпусу, где этого языка нет.
    2. Расширение ФИЛЬТРУЕТСЯ словарём идентификаторов корпуса: слово, которого
       в коде нет, не добавляется. Без этого «лицензия» тянула бы документы в
       проекте без единого `license`.
    3. Русские окончания срезаются: «политики», «политику», «политикой» дают
       один стебель.
    4. Выученные пары берутся из doc-описания чанка и имени символа, вес —
       число подтвердивших сущностей.
    5. Ошибка чтения файла глоссария не роняет поиск — называется причина.

Запуск: python tests/test_glossary_terms.py
"""

from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import glossary, termlearn  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


book = glossary.load()

print("=" * 78)
print("1. ГЛОССАРИЙ ЧИТАЕТСЯ")
print("=" * 78)

check(not book.error, "файл прочитан без ошибки", book.error)
check(len(book.entries) >= 200, "записей не меньше двухсот", str(len(book.entries)))
langs = {e.lang for e in book.entries if e.lang}
check({"csharp", "php", "javascript", "css", "html", "perl"} <= langs,
      "есть языковые разделы для C#, PHP, JS, CSS, HTML, Perl", str(sorted(langs)))
check(any(e.lang == "" for e in book.entries), "есть общее ядро без языка")

print("=" * 78)
print("2. РАСШИРЕНИЕ И ОГРАНИЧИТЕЛЬ ТОЧНОСТИ")
print("=" * 78)

vocab = {"discharge", "policy", "licence", "check", "port", "com"}
added, hits = book.expand("где политика разряда", vocab, {"csharp"})
check("policy" in added, "«политика» дала policy", str(added))
check("discharge" in added, "«разряд» дал discharge", str(added))
check(bool(hits) and all(h.get("add") for h in hits), "сработавшие записи названы",
      str(hits[:2]))

empty, _ = book.expand("где политика разряда", {"чтотосовсемдругое"}, {"csharp"})
check(empty == [], "без слова в словаре имён расширения нет", str(empty))

no_lang, _ = book.expand("внутренний отступ", {"padding"}, {"csharp"})
check(no_lang == [], "раздел CSS не применяется к корпусу на C#", str(no_lang))
css_ok, _ = book.expand("внутренний отступ", {"padding"}, {"csharp", "css"})
check("padding" in css_ok, "тот же раздел работает там, где CSS есть", str(css_ok))

print("=" * 78)
print("3. СТЕММИНГ")
print("=" * 78)

stems = {glossary.stem_ru(w) for w in ["политика", "политики", "политику", "политикой"]}
check(len(stems) == 1, "четыре формы — один стебель", str(stems))
check(glossary.stem_ru("версия") == glossary.stem_ru("версии"), "«версия/версии» совпали")
check(glossary.stem_ru("и") == "и", "короткое слово не срезается в пустое")
check(glossary.ru_words("Где Политика разряда?") == ["где", "политика", "разряда"],
      "русские слова выделены", str(glossary.ru_words("Где Политика разряда?")))

print("=" * 78)
print("4. СЛОВАРЬ ИМЁН КОРПУСА")
print("=" * 78)

v = glossary.corpus_vocabulary(["DischargePolicy", "GetPortNames", "Form1"])
check("discharge" in v and "policy" in v, "CamelCase разложен на слова", str(sorted(v))[:80])
check("port" in v, "слово из середины имени попало", str(sorted(v))[:80])
check("dischargepolicy" in v, "имя целиком тоже в словаре")

print("=" * 78)
print("5. ВЫУЧЕННЫЕ ПАРЫ ИЗ ОПИСАНИЙ")
print("=" * 78)


class _Chunk:
    """Минимальный чанк: то, что читает `termlearn`."""

    def __init__(self, text: str, kind: str = "symbol", node: str = "n1") -> None:
        self.text = text
        self.source_kind = kind
        self.node_id = node


chunks = [
    _Chunk("method DischargeCurrent (Source/Policy.cs:70) — Ток разряда, ёмкость\nтело"),
    _Chunk("method DischargeCurrent (Source/Policy.cs:71) — Ток разряда по ёмкости\nтело",
           node="n2"),
    _Chunk("method StartCommand (Source/Policy.cs:20) — Команда включения испытания\nтело",
           node="n3"),
    _Chunk("class Helper (Source/Helper.cs:1)\nбез описания", node="n4"),
]
pairs = termlearn.learn(chunks)
by_key = {(p.ru, p.en): p.weight for p in pairs}
check(("ток", "discharge") in by_key or ("ток", "current") in by_key,
      "описание дало пары для DischargeCurrent", str(sorted(by_key)[:6]))
check(by_key.get(("разряд", "discharge"), 0) >= 1, "«разряд» связан с discharge",
      str(by_key.get(("разряд", "discharge"))))
check(by_key.get(("ток", "discharge"), 0) == 2,
      "вес пары — число подтвердивших сущностей", str(by_key.get(("ток", "discharge"))))
check(not any(p.ru == "без" for p in pairs), "чанк без описания пар не даёт")

add2, hits2 = termlearn.expand(pairs, "какой ток разряда", {"discharge", "current"})
check("discharge" in add2 or "current" in add2, "выученная пара расширяет запрос", str(add2))
check(all(h.get("source") == "learned" for h in hits2), "источник помечен learned",
      str(hits2[:2]))
add3, _ = termlearn.expand(pairs, "какой ток разряда", {"ничего"})
check(add3 == [], "выученная пара тоже фильтруется словарём корпуса", str(add3))
add4, _ = termlearn.expand(pairs, "sovsem drugoi vopros", {"discharge"})
check(add4 == [], "без русских слов выученные пары не работают", str(add4))

print("=" * 78)
print("6. ОШИБКА ФАЙЛА НЕ РОНЯЕТ ПОИСК")
print("=" * 78)

broken = glossary.load(pathlib.Path("нет-такого-файла.yaml"))
check(bool(broken.error), "причина названа", broken.error)
check(broken.expand("политика", {"policy"}, None)[0] == [],
      "пустой глоссарий ничего не добавляет")

print("=" * 78)
print("7. ВЕКТОРНЫЙ ЗАПРОС ПЕРЕВОДИТСЯ СЛОВАРЁМ")
print("=" * 78)

from ragraf.facade import _vector_text  # noqa: E402

check(_vector_text("политика разряда", ["policy", "discharge"])
      == "политика разряда policy discharge",
      "слова глоссария добавляются к тексту запроса для модели",
      _vector_text("политика разряда", ["policy"]))
check(_vector_text("политика разряда", []) == "политика разряда",
      "без слов текст запроса не меняется")
check(_vector_text("q", ["", "policy"]) == "q policy",
      "пустые слова не попадают в текст", _vector_text("q", ["", "policy"]))

print()
print("=" * 78)
print("8. КЭШ РАЗБОРА ГЛОССАРИЯ НА ПРОЦЕСС: ТОТ ЖЕ ФАЙЛ — ТОТ ЖЕ ОБЪЕКТ")
print("=" * 78)

import tempfile  # noqa: E402
import time as _time  # noqa: E402

with tempfile.TemporaryDirectory() as _tmp:
    _dir = pathlib.Path(_tmp)
    one = _dir / "g.yaml"
    one.write_text("updated: '1'\nterms:\n  - ru: [проверка]\n    en: [check]\n",
                   encoding="utf-8")
    a = glossary.load(one)
    b = glossary.load(one)
    check(a is b, "повторный load того же файла — тот же объект (кэш)")
    check(a.version == "1" and "check" in a.expand("проверка")[0],
          "кэшированный глоссарий работает как свежий",
          str(a.expand("проверка")[0]))

    # Правка файла: размер и mtime новые — кэш обязан отдать новое содержимое.
    _time.sleep(0.02)
    one.write_text("updated: '2'\nterms:\n  - ru: [проверка]\n    en: [verify, check]\n",
                   encoding="utf-8")
    c = glossary.load(one)
    check(c is not a and c.version == "2",
          "изменённый файл разобран заново (ключ кэша — размер и mtime)", c.version)
    check("verify" in c.expand("проверка")[0], "новое содержимое видно")

    # Ошибка не кэшируется: файла нет → причина; файл появился → загружен.
    missing = _dir / "later.yaml"
    bad = glossary.load(missing)
    check(bool(bad.error), "отсутствующий файл — ошибка с причиной, не кэш", bad.error[:60])
    missing.write_text("terms:\n  - ru: [предел]\n    en: [limit]\n", encoding="utf-8")
    good = glossary.load(missing)
    check(not good.error and "limit" in good.expand("предел")[0],
          "появившийся файл читается, ошибка не залипла", good.error[:60])

    # Битый YAML не кэшируется: починка возвращает записи.
    broken = _dir / "broken.yaml"
    broken.write_text("terms: [unclosed\n", encoding="utf-8")
    err = glossary.load(broken)
    check(bool(err.error), "битый YAML — причина названа", err.error[:60])
    broken.write_text("terms:\n  - ru: [отступ]\n    en: [padding]\n", encoding="utf-8")
    fixed = glossary.load(broken)
    check(not fixed.error and "padding" in fixed.expand("отступ")[0],
          "починенный YAML читается (ошибка не в кэше)")

    # Приманка: чужой путь с тем же содержимым — отдельная запись, не тот же объект.
    twin = _dir / "twin.yaml"
    twin.write_text(one.read_text(encoding="utf-8"), encoding="utf-8")
    d = glossary.load(twin)
    check(d is not c, "два разных пути — два объекта (ключ кэша содержит путь)")

check(glossary.load() is glossary.load(),
      "общий глоссарий продукта грузится один раз на процесс")

print()
print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
