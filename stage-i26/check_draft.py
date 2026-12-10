# -*- coding: utf-8 -*-
"""Черновая проверка перевода ДО записи в дерево: тот же контракт, что у чекера.

Ничего не пишет. Сверяет с README.md: число разделов и подразделов, профиль
каждого раздела по порядку, покрытие относительных ссылок, разрешение ссылок
против состава поставки, кириллицу, маркер неполноты, шапку и числа.
"""
from __future__ import annotations

import posixpath
import re
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DRAFT = Path(__file__).resolve().parent / "README.zh.md"

LINK = re.compile(r"!?\[[^\]\n]*\]\(([^)\n]+)\)")
FENCE = re.compile(r"^\s*(```|~~~)")
CYRILLIC = re.compile(r"[\u0400-\u04FF]")
REMOTE = ("http://", "https://", "mailto:", "#", "ftp://")
SWITCHER = "Русский"
MARKER = "本译本不完整"
HEADER_REQUIRES = [
    ("完整译本", "сказано, что перевод полный"),
    (r"0\.4\.0", "названа версия 0.4.0"),
    (r"README\.md", "назван основной документ README.md"),
]
NUMBERS = (861, 5165, 67914)


def profile(lines):
    result, started, current, in_fence = [], False, [0, 0], False
    for line in lines:
        if line.startswith("## "):
            if started:
                result.append(tuple(current))
            started, current = True, [0, 0]
            continue
        if not started:
            continue
        if FENCE.match(line):
            if not in_fence:
                current[0] += 1
            in_fence = not in_fence
            continue
        if line.startswith("|"):
            current[1] += 1
    if started:
        result.append(tuple(current))
    return result


def targets(text):
    found = []
    for index, line in enumerate(text.splitlines(), 1):
        for target in LINK.findall(line):
            target = target.strip()
            if target.lower().startswith(REMOTE):
                continue
            found.append((index, target))
    return found


def delivered():
    sys.path.insert(0, str(ROOT / "tools" / "release"))
    import relcommon as rel  # noqa: PLC0415

    manifest = rel.load_manifest(ROOT / "tools" / "release" / "manifest.toml", ROOT)
    return set(rel.collect(ROOT, manifest).files)


def resolve(target, have):
    clean = target.split("#", 1)[0].strip().strip("<>").strip()
    if not clean:
        return True
    clean = posixpath.normpath(clean.replace("\\", "/"))
    if clean.startswith("..") or clean.startswith("/"):
        return False
    if clean in have:
        return True
    return any(p.startswith(clean.rstrip("/") + "/") for p in have)


def numbers_pattern(text):
    """Образец выводится ИЗ ТЕКСТА: границы — литералы, которые в нём же стоят."""
    line = next((l for l in text.splitlines() if "861" in l and "67 914" in l and "RAGRAF" in l), None)
    if line is None:
        return None, None
    match = re.search(
        r"(RAGRAF[^0-9]{0,40}?)([0-9][0-9 ]*?)([^0-9]{1,20}?)([0-9][0-9 ]*?)([^0-9]{1,20}?)([0-9][0-9 ]*?)([^0-9]{1,20}?)[（(]",
        line,
    )
    if not match:
        return None, None
    prefix, n1, s1, n2, s2, n3, s3 = match.groups()
    group = "([0-9 ]+?)"
    pattern = (re.escape(prefix) + group + re.escape(s1) + group + re.escape(s2)
               + group + re.escape(s3))
    stated = tuple(int(x.replace(" ", "")) for x in (n1, n2, n3))
    probe = re.search(pattern, text.replace("\u00a0", " "))
    if not probe:
        return pattern, None
    got = tuple(int(x.replace(" ", "")) for x in probe.groups())
    return pattern, (stated, got)


def main() -> int:
    problems: list[str] = []
    notes: list[str] = []
    main_text = (ROOT / "README.md").read_text(encoding="utf-8")
    main_lines = main_text.splitlines()
    text = DRAFT.read_text(encoding="utf-8")
    lines = text.splitlines()

    if "\r" in text:
        problems.append("черновик содержит CR — записывать только LF")
    if text.encode("utf-8").startswith(b"\xef\xbb\xbf"):
        problems.append("черновик содержит BOM")

    # --- шапка -------------------------------------------------------------
    header = "\n".join(lines[1:14])
    if MARKER in header:
        problems.append("в шапке остался маркер неполноты")
    for pattern, name in HEADER_REQUIRES:
        if not re.search(pattern, header):
            problems.append(f"шапка не называет: {name}")
    notes.append(f"шапка (строки 2–14): {len(header.splitlines())} строк")

    # --- структура ---------------------------------------------------------
    sections = sum(1 for l in lines if l.startswith("## "))
    subsections = sum(1 for l in lines if l.startswith("### "))
    main_sections = sum(1 for l in main_lines if l.startswith("## "))
    main_subsections = sum(1 for l in main_lines if l.startswith("### "))
    if sections != main_sections:
        problems.append(f"разделов ## {sections}, а в README.md {main_sections}")
    if subsections != main_subsections:
        problems.append(f"подразделов ### {subsections}, а в README.md {main_subsections}")

    mine, theirs = profile(lines), profile(main_lines)
    notes.append(f"профиль перевода: {mine}")
    notes.append(f"профиль README.md: {theirs}")
    if len(mine) != len(theirs):
        problems.append(f"разделов с содержимым {len(mine)}, а в README.md {len(theirs)}")
    else:
        for index, (left, right) in enumerate(zip(mine, theirs)):
            if left != right:
                problems.append(
                    f"раздел {index + 1}: блоков команд {left[0]} и строк таблиц {left[1]}, "
                    f"а в README.md — {right[0]} и {right[1]}"
                )
    blocks = sum(1 for x in mine if True) and sum(p[0] for p in mine)
    tables = sum(p[1] for p in mine)
    notes.append(f"всего блоков команд {blocks}, строк таблиц {tables}")

    # --- ссылки ------------------------------------------------------------
    own = "README.zh.md"
    required = {
        t.split("#", 1)[0].strip()
        for _, t in targets(main_text)
        if t.split("#", 1)[0].strip() != own
    }
    present = {t.split("#", 1)[0].strip() for _, t in targets(text)}
    missing = sorted(r for r in required if r and r not in present)
    if missing:
        problems.append(f"не названы документы основного файла: {', '.join(missing)}")
    else:
        notes.append(f"покрытие ссылок: все {len(required)} цели README.md присутствуют")

    have = delivered()
    for index, target in targets(text):
        if not resolve(target, have):
            problems.append(f"строка {index}: ссылка {target!r} не указывает на файл поставки")
    notes.append(f"относительных ссылок и изображений в переводе: {len(targets(text))}")

    for forbidden in ("docs/ru/", "docs/DEFECTS.md"):
        hits = [i for i, l in enumerate(lines, 1) if forbidden in l]
        if hits:
            problems.append(f"строка {hits[0]}: ссылка на запрещённый путь {forbidden}")
    placeholders = [i for i, l in enumerate(lines, 1) if "<конфиг>" in l or "-конфиг-" in l]
    if placeholders:
        problems.append(f"строка {placeholders[0]}: русский заполнитель команды")

    # --- кириллица ---------------------------------------------------------
    in_fence, code_blocks, code_cyr, outside = False, 0, [], []
    for index, line in enumerate(lines, 1):
        if FENCE.match(line):
            in_fence = not in_fence
            if in_fence:
                code_blocks += 1
            continue
        if not CYRILLIC.search(line) or SWITCHER in line:
            continue
        (code_cyr if in_fence else outside).append((index, line))
    if code_cyr:
        problems.append(f"строка {code_cyr[0][0]}: кириллица в блоке команд")
    if outside:
        problems.append(f"строка {outside[0][0]}: кириллица вне ярлыка «Русский»: {outside[0][1][:60]!r}")
    else:
        notes.append("кириллица только в ярлыке «Русский» в переключателе языков")
    if code_blocks != 11:
        problems.append(f"блоков команд {code_blocks}, ожидается 11")

    # --- числа -------------------------------------------------------------
    pattern, result = numbers_pattern(text)
    if pattern is None:
        problems.append("строка с числами индекса не найдена")
    elif result is None:
        problems.append(f"выведенный образец не нашёл чисел: {pattern!r}")
    else:
        stated, got = result
        notes.append(f"образец выведен из текста: {pattern!r}")
        notes.append(f"в тексте {stated}, образец нашёл {got}")
        if stated != got:
            problems.append(f"образец нашёл {got}, в тексте {stated}")
        if stated != NUMBERS:
            problems.append(f"числа {stated} не равны активной ревизии {NUMBERS}")

    for note in notes:
        print(f"наблюдение: {note}")
    for problem in problems:
        print(f"FAIL: {problem}")
    print(f"нарушений: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
