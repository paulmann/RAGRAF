# -*- coding: utf-8 -*-
"""Порчи в песочнице: три обязательные + пустой вход (этап И25, хинди).

Песочница — та же, что у `sandbox_i25.py`: копия живого дерева по списку частей,
уже с правками этапа. Требование: каждая порча даёт РОВНО ОДНУ находку и код 1,
после отката прогон снова зелёный; пустой вход — провал, а не PASS.

Запуск: python verify_corruptions_i25.py
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
PROJECT = LIVE / "config" / "ragraf.yaml"
SANDBOX = LIVE / ".ragraf" / "ragraf-i25-sandbox"
EMPTY = LIVE / ".ragraf" / "ragraf-i25-empty"
TARGET_REL = "community/README.hi.md"
SEEN_PREFIX = "осмотрено:"


def seen_of(text: str) -> str:
    tail = text.rsplit(SEEN_PREFIX, 1)[-1].strip().split()
    return tail[0] if tail else "?"


def run(root: Path, strict: bool = False, tool: Path | None = None) -> tuple[int, list[str], str]:
    tool = tool or (SANDBOX / "tools" / "check_translations.py")
    command = [sys.executable, str(tool),
               "--root", str(root), "--project", str(PROJECT)]
    if strict:
        command.append("--strict")
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=False)
    text = (done.stdout or "") + (done.stderr or "")
    return done.returncode, [l.strip() for l in text.splitlines() if l.startswith("FAIL: ")], text


def main() -> int:
    if not (SANDBOX / "tools" / "check_translations.py").is_file():
        print(f"ОТКАЗ: песочницы нет — сначала sandbox_i25.py ({SANDBOX})")
        return 2
    target = SANDBOX / TARGET_REL
    original = target.read_text(encoding="utf-8")
    states = json.loads((SANDBOX / "docs/03_implementation/translations.json").read_text(encoding="utf-8"))
    hi = next(s for s in states["states"] if s["path"] == TARGET_REL)
    numbers_pattern = hi["numbers_pattern"]

    code, failures, text = run(SANDBOX)
    print(f"[чисто] код {code}, находок {len(failures)}, наблюдений {seen_of(text)}")
    if code != 0 or failures:
        for line in failures[:5]:
            print("   ", line[:190])
        print("ОТКАЗ: песочница не чиста до порч — дальше доказывать нечего")
        return 1

    header_line = next(l for l in original.splitlines() if "का पूर्ण अनुवाद" in l)

    def drop_header(body: str) -> str:
        return body.replace(header_line + "\n", "", 1)

    def change_number(body: str) -> str:
        """Порча адресована ЯКОРЕМ: образцом чисел индекса, а не первой строкой с цифрами.

        В документе есть «34 फ़ाइलों तक» (таблица кандидатов), «7 527 फ़ाइलें»
        (снимок полигона) и «54 ऑपरेशन» — без якоря порча ударила бы по таблице
        вместо замера.
        """
        flat = body.replace("\u00a0", " ")
        match = re.search(numbers_pattern, flat)
        if not match:
            raise SystemExit("ПОРЧА НЕ ВНЕСЕНА: образец чисел не нашёл места")
        digits = match.group(1).replace(" ", "")
        broken = digits[:-1] + str((int(digits[-1]) + 1) % 10)
        start, end = match.span(1)
        return flat[:start] + broken + flat[end:]

    def return_marker(body: str) -> str:
        marker = next(m["marker"] for m in states["incomplete_markers"] if m["language"] == "hi")
        return body.replace(header_line, f"> **{marker}।**\n{header_line}", 1)

    corruptions = [
        ("шапка полного перевода убрана", drop_header, "шапка не называет"),
        ("одно число индекса изменено в hi", change_number, "такого состояния не было"),
        ("в шапку возвращён признак неполноты", return_marker, "признак неполноты"),
    ]

    problems = 0
    for index, (name, mutate, expected) in enumerate(corruptions, 1):
        changed = mutate(original)
        if changed == original:
            print(f"[{index}/3] {name}: ОТКАЗ — порча не внесена (текст не изменился)")
            problems += 1
            continue
        target.write_text(changed, encoding="utf-8", newline="\n")
        code, failures, _ = run(SANDBOX)
        ok = code == 1 and len(failures) == 1 and expected in failures[0]
        print(f"[{index}/3] {name}: код {code}, находок {len(failures)} — "
              f"{'ПОЙМАНО' if ok else 'НЕ ПОЙМАНО'}")
        if failures:
            print(f"        {failures[0][:190]}")
        if not ok:
            problems += 1
        target.write_text(original, encoding="utf-8", newline="\n")
        code, failures, _ = run(SANDBOX)
        print(f"        после отката: код {code}, находок {len(failures)}"
              f"{'' if code == 0 and not failures else ' — ОТКАТ НЕПОЛНЫЙ'}")
        if code != 0 or failures:
            problems += 1

    if EMPTY.exists():
        shutil.rmtree(EMPTY)
    EMPTY.mkdir()
    code, failures, text = run(EMPTY)
    zero = f"{SEEN_PREFIX} 0" in text
    ok = code == 1 and zero
    print(f"[4/4] пустой вход: код {code}, находок {len(failures)}, "
          f"«осмотрено: 0» {'есть' if zero else 'нет'} — {'ПОЙМАНО' if ok else 'НЕ ПОЙМАНО'}")
    if not ok:
        problems += 1
        for line in failures[:4]:
            print("   ", line[:190])
    shutil.rmtree(EMPTY)

    print(f"порч и входов: 4, отклонений: {problems}")
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
