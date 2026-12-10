#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Порчи в песочнице для проверки прозы (этап И28).

Проверяются три свойства и два предусловия:

  (а) убрать абзац из одного раздела одного перевода      -> ровно одна находка;
  (б) склеить два абзаца в один                            -> ровно одна находка;
  (в) убрать одно предложение внутри абзаца                -> ровно одна находка;
  (г) пустой вход (нет ни README, ни объявлений)           -> код 1, а не PASS;
  (д) приманки не изменяются, откат возвращает зелёный прогон.

Песочница собирается копией файлов из живого дерева; живое дерево не трогается.
Границы блоков берутся теми же регулярными выражениями, что и в проверяемом
инструменте, иначе порча легла бы не туда, где её видит счётчик.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

WORK = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i28")
LIVE = Path(r"C:\AutoClaw\RAGRAF")
SANDBOX = WORK / "sandbox-prose"
TOOL = LIVE / "tools" / "check_prose_profile.py"
PYTHON = sys.executable

FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6})\s")
TABLE = re.compile(r"^\s*\|")
LIST = re.compile(r"^\s*([-*+]|\d+[.)])\s")
QUOTE = re.compile(r"^\s*>")
HTML_BLOCK = re.compile(r"^\s*<[A-Za-z/!]")
RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")

PASS = 0
FAIL = 0


def check(condition: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  PASS  {label}")
    else:
        FAIL += 1
        print(f"  FAIL  {label}" + (f" — {detail}" if detail else ""))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root: Path) -> dict[str, str]:
    return {
        str(item.relative_to(root)).replace("\\", "/"): digest(item)
        for item in sorted(root.rglob("*"))
        if item.is_file()
    }


def build_sandbox() -> None:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    (SANDBOX / "community").mkdir(parents=True)
    (SANDBOX / "docs" / "03_implementation").mkdir(parents=True)
    shutil.copy2(LIVE / "README.md", SANDBOX / "README.md")
    for name in ("ru", "de", "es", "hi", "zh"):
        shutil.copy2(LIVE / "community" / f"README.{name}.md", SANDBOX / "community" / f"README.{name}.md")
    shutil.copy2(LIVE / "docs" / "03_implementation" / "translations.json",
                 SANDBOX / "docs" / "03_implementation" / "translations.json")
    shutil.copy2(LIVE / "docs" / "03_implementation" / "prose.json",
                 SANDBOX / "docs" / "03_implementation" / "prose.json")
    # Приманки: файлы, которые порчи задевать не должны.
    (SANDBOX / "README.md.bak-20261027").write_text("приманка: копия основного документа\n",
                                                    encoding="utf-8", newline="\n")
    (SANDBOX / "community" / "NOTES.md").write_text("приманка: заметки рядом с переводами\n",
                                                    encoding="utf-8", newline="\n")
    (SANDBOX / "community" / "README.old.md").write_text("# приманка\n\nпохожее имя, не перевод\n",
                                                        encoding="utf-8", newline="\n")
    (SANDBOX / "docs" / "03_implementation" / "glossary.json").write_text(
        '{"schema": 1, "terms": []}\n', encoding="utf-8", newline="\n")
    (SANDBOX / "docs" / "03_implementation" / "translations.json.bak").write_text(
        "приманка: прежняя копия объявления\n", encoding="utf-8", newline="\n")


def paragraphs(path: Path) -> list[tuple[str, list[tuple[int, int]]]]:
    """Разделы и диапазоны строк абзацев прозы (0-based, границы включительно)."""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    sections: list[tuple[str, list[tuple[int, int]]]] = [("шапка до первого ##", [])]
    mode = "text"
    start: int | None = None
    for index, line in enumerate(lines):
        if FENCE.match(line):
            mode = "text" if mode == "fence" else "fence"
            start = None
            continue
        if mode == "fence":
            continue
        if not line.strip():
            if start is not None:
                sections[-1][1].append((start, index - 1))
                start = None
            mode = "text"
            continue
        heading = HEADING.match(line)
        if heading:
            if start is not None:
                sections[-1][1].append((start, index - 1))
                start = None
            mode = "text"
            if len(heading.group(1)) == 2:
                sections.append((line[3:].strip(), []))
            continue
        if RULE.match(line) or HTML_BLOCK.match(line) or TABLE.match(line) or LIST.match(line) or QUOTE.match(line):
            if start is not None:
                sections[-1][1].append((start, index - 1))
                start = None
            mode = ("html" if HTML_BLOCK.match(line) else "table" if TABLE.match(line)
                    else "list" if LIST.match(line) else "quote" if QUOTE.match(line) else "text")
            continue
        if mode in ("list", "quote", "table", "html"):
            continue
        if start is None:
            start = index
    if start is not None:
        sections[-1][1].append((start, len(lines) - 1))
    return sections


def run(root: Path) -> tuple[int, str]:
    completed = subprocess.run(
        [PYTHON, str(TOOL), "--root", str(root)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    return completed.returncode, completed.stdout + completed.stderr


def findings(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.strip().startswith("FAIL:")]


def real_sections(target: Path) -> list[tuple[str, list[tuple[int, int]]]]:
    """Разделы «##» без шапки: порчи ставятся в настоящий раздел, а не в преамбулу."""
    return paragraphs(target)[1:]


def port_paragraph(target: Path) -> None:
    """(а) убрать абзац из середины раздела вместе с его пустой строкой перед ним."""
    sections = [item for item in real_sections(target) if len(item[1]) >= 4]
    if not sections:
        raise SystemExit("не нашлось раздела с четырьмя абзацами")
    title, ranges = max(sections, key=lambda item: len(item[1]))
    start, end = ranges[2]
    lines = target.read_text(encoding="utf-8").splitlines()
    assert not lines[start - 1].strip(), "перед абзацем должна быть пустая строка"
    del lines[start - 1 : end + 1]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"    порча (а): из раздела «{title}» убран абзац 3 ({start + 1}–{end + 1} строки)")


def port_merge(target: Path) -> None:
    """(б) склеить два соседних абзаца: убрать пустую строку между ними."""
    for title, ranges in real_sections(target):
        for first, second in zip(ranges, ranges[1:]):
            if second[0] == first[1] + 2:
                lines = target.read_text(encoding="utf-8").splitlines()
                assert not lines[first[1] + 1].strip(), "между абзацами должна быть одна пустая строка"
                del lines[first[1] + 1]
                target.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
                print(f"    порча (б): в разделе «{title}» склеены абзацы "
                      f"({first[0] + 1}–{first[1] + 1} и {second[0] + 1}–{second[1] + 1} строки)")
                return
    raise SystemExit("не нашлось двух соседних абзацев")


def split_sentences(text: str) -> list[str]:
    """Те же границы, что у счётчика: латинские с условием справа, ЦНЯ и данда без него."""
    parts: list[str] = []
    current = ""
    index = 0
    while index < len(text):
        char = text[index]
        current += char
        kind = ""
        if char in ".!?…":
            while index + 1 < len(text) and text[index + 1] in ".!?…":
                index += 1
                current += text[index]
            kind = "latin"
        elif char in "。！？":
            kind = "cjk"
        elif char in "।॥":
            kind = "danda"
        if kind:
            following = text[index + 1] if index + 1 < len(text) else ""
            if kind == "cjk" or following == "" or following.isspace() or following in "*_`\"'»”’)]":
                if current.strip():
                    parts.append(current.strip())
                current = ""
        index += 1
    if current.strip():
        parts.append(current.strip())
    return parts


def port_sentence(target: Path) -> None:
    """(в) убрать первое предложение абзаца, у которого предложений не меньше двух."""
    lines = target.read_text(encoding="utf-8").splitlines()
    for title, ranges in real_sections(target):
        for start, end in ranges:
            raw = "\n".join(lines[start : end + 1])
            sentences = split_sentences(raw.replace("\n", " "))
            if len(sentences) >= 3:
                kept = sentences[1:]
                new_raw = " ".join(kept)
                text = target.read_text(encoding="utf-8")
                assert text.count(raw) == 1, "абзац должен встречаться ровно один раз"
                target.write_text(text.replace(raw, new_raw), encoding="utf-8", newline="\n")
                print(f"    порча (в): в разделе «{title}» из абзаца ({start + 1}–{end + 1} строки) "
                      f"убрано первое предложение из {len(sentences)}")
                return
    raise SystemExit("не нашлось абзаца с тремя предложениями")


def main() -> int:
    build_sandbox()
    before = snapshot(SANDBOX)
    decoys = {name: value for name, value in before.items()
              if name.endswith(".bak") or name.endswith(".bak-20261027")
              or name in ("community/NOTES.md", "community/README.old.md",
                          "docs/03_implementation/glossary.json")}
    check(len(decoys) >= 5, "приманки разложены", str(sorted(decoys)))

    code, output = run(SANDBOX)
    check(code == 0 and not findings(output),
          "чистая песочница: код 0 и ни одной находки", f"код {code}")
    check("осмотрено: " in output and int(re.search(r"осмотрено:\s*(\d+)", output).group(1)) > 0,
          "осмотренные объекты названы числом")

    target = SANDBOX / "community" / "README.ru.md"
    pristine = target.read_bytes()

    for label, port in (("(а) убран абзац", port_paragraph),
                        ("(б) склеены два абзаца", port_merge),
                        ("(в) убрано предложение", port_sentence)):
        print(f"\n{label}")
        port(target)
        after = snapshot(SANDBOX)
        changed = [name for name in after if after[name] != before.get(name)]
        check(changed == ["community/README.ru.md"],
              f"{label}: изменился только целевой файл", str(changed))
        check(all(after[name] == decoys[name] for name in decoys),
              f"{label}: приманки целы")
        code, output = run(SANDBOX)
        found = findings(output)
        check(code == 1 and len(found) == 1, f"{label}: код 1 и ровно одна находка",
              f"код {code}, находок {len(found)}: {found}")
        if found:
            print(f"    находка: {found[0]}")
            check(bool(re.search(r"раздел \d+", found[0])), f"{label}: находка называет номер раздела")
            check(len(re.findall(r"\d+", found[0])) >= 3,
                  f"{label}: находка называет оба числа и номер", found[0])
        target.write_bytes(pristine)
        code, output = run(SANDBOX)
        check(code == 0 and not findings(output), f"{label}: откат вернул зелёный прогон",
              f"код {code}")

    after_all = snapshot(SANDBOX)
    check(after_all == before, "после откатов песочница побайтово равна исходной")

    print("\n(г) пустой вход")
    empty = WORK / "sandbox-empty"
    if empty.exists():
        shutil.rmtree(empty)
    empty.mkdir()
    code, output = run(empty)
    check(code == 1, "пустой каталог: код 1, а не PASS", f"код {code}")
    check("осмотрено: 0" in output or "ноль осмотренного" in output,
          "пустой каталог: сказано, что осмотрено ноль", output.strip()[:200])

    print(f"\nИТОГ: пройдено {PASS}, провалено {FAIL}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
