"""Сверка испанского перевода с README.md по правилам check_translations.py.

Проверяет ровно те свойства, которые требует состояние `full`:
шапка (13 строк), отсутствие признака неполноты, число ## и ###, профиль
разделов (блоки команд / строки таблиц), покрытие относительных ссылок,
отсутствие кириллицы вне ярлыка «Русский», отсутствие русского заполнителя.
"""
from __future__ import annotations

import io
import re
import sys

MAIN = r"C:\AutoClaw\RAGRAF\README.md"
ES = r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i24\README.es.new.md"

LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
FENCE = re.compile(r"^\s*(```|~~~)")
CYRILLIC = re.compile(r"[\u0400-\u04FF]")
SWITCHER_LABEL = "Русский"
REMOTE = ("http://", "https://", "mailto:", "#", "ftp://")
PARTIAL_MARKER = "Esta traducción está incompleta"
PLACEHOLDERS = ("<конфиг>", "-конфиг-")


def profile(lines):
    rows, started, cur, in_fence = [], False, [0, 0], False
    for line in lines:
        if line.startswith("## "):
            if started:
                rows.append(tuple(cur))
            started, cur = True, [0, 0]
            continue
        if not started:
            continue
        if FENCE.match(line):
            if not in_fence:
                cur[0] += 1
            in_fence = not in_fence
            continue
        if line.startswith("|"):
            cur[1] += 1
    if started:
        rows.append(tuple(cur))
    return rows


def targets(text):
    out = []
    for line in text.splitlines():
        for t in LINK.findall(line):
            t = t.strip()
            if t.lower().startswith(REMOTE):
                continue
            out.append(t)
    return out


def main() -> int:
    main_text = io.open(MAIN, encoding="utf-8-sig").read()
    es_text = io.open(ES, encoding="utf-8-sig").read()
    main_lines = main_text.splitlines()
    es_lines = es_text.splitlines()
    problems = 0

    def check(ok, message):
        nonlocal problems
        if ok:
            print(f"  ok   {message}")
        else:
            problems += 1
            print(f"  FAIL {message}")

    print("шапка (строки 2…14 файла):")
    header = "\n".join(es_lines[1:14])
    check("Traducción completa" in header, "шапка называет полный перевод")
    check("0.4.0" in header, "шапка называет версию 0.4.0")
    check("README.md" in header, "шапка называет основной документ")
    check(PARTIAL_MARKER not in header, "признака неполноты нет")

    print("структура:")
    main_h2 = sum(1 for l in main_lines if l.startswith("## "))
    es_h2 = sum(1 for l in es_lines if l.startswith("## "))
    check(es_h2 == main_h2, f"разделов ## {es_h2} из {main_h2}")
    main_h3 = sum(1 for l in main_lines if l.startswith("### "))
    es_h3 = sum(1 for l in es_lines if l.startswith("### "))
    check(es_h3 == main_h3, f"подразделов ### {es_h3} из {main_h3}")

    mp, ep = profile(main_lines), profile(es_lines)
    check(len(mp) == len(ep), f"разделов с содержимым {len(ep)} из {len(mp)}")
    for i, (a, b) in enumerate(zip(mp, ep), 1):
        head = next((l for l in es_lines if l.startswith("## ")), "")
        if a != b:
            heads = [l for l in es_lines if l.startswith("## ")]
            check(False, f"раздел {i} ({heads[i - 1] if i - 1 < len(heads) else '?'}): "
                         f"блоков {b[0]}/{a[0]}, строк таблиц {b[1]}/{a[1]}")
    if mp == ep[: len(mp)]:
        print("  ok   профиль всех разделов совпадает")

    print("ссылки:")
    required = [t.split("#", 1)[0].strip() for t in targets(main_text)]
    present = [t.split("#", 1)[0].strip() for t in targets(es_text)]
    missing = sorted({t for t in required if t and t not in present and t != "README.es.md"})
    check(not missing, f"все относительные цели README.md названы ({', '.join(missing) or 'все'})")

    print("остатки русского:")
    bad = [(i, l) for i, l in enumerate(es_lines, 1)
           if CYRILLIC.search(l) and SWITCHER_LABEL not in l]
    check(not bad, f"кириллица только в ярлыке «Русский» ({len(bad)} строк)")
    for i, l in bad[:5]:
        print(f"        строка {i}: {l[:100]}")
    ph = [i for i, l in enumerate(es_lines, 1) if any(p in l for p in PLACEHOLDERS)]
    check(not ph, f"русского заполнителя нет ({len(ph)} строк)")

    print("числа:")
    m = re.search(r"([\d ]+?)\s*archivos,\s*([\d ]+?)\s*nodos\s+y\s+([\d ]+?)\s*aristas",
                  es_text.replace("\u00a0", " "))
    if not m:
        check(False, "числа индекса не найдены по образцу")
    else:
        nums = tuple(int(x.replace(" ", "")) for x in m.groups())
        check(nums == (860, 5158, 67721), f"числа {nums}")

    print("файл:")
    raw = open(ES, "rb").read()
    check(not raw.startswith(b"\xef\xbb\xbf"), "BOM отсутствует")
    check(b"\r\n" not in raw, "переводы строк LF")
    print()
    print(f"нарушений: {problems}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
