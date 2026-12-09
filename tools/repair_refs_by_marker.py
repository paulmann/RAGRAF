#!/usr/bin/env python
"""Починить ссылки «файл:строка» по признаку из кода — без права на догадку.

Зачем. `tools/fix_line_refs.py` правит только те ссылки, чей признак лежит в
пределах ±60 строк: он не угадывает. Вставка в середину файла больше этого окна
(сегодня — новый метод фасада) плюс правки параллельной сессии оставляют ссылки,
до которых он не достаёт. Этот скрипт делает то же, что человек, но проверяемо:

  1. цель ищется по признаку в файле-адресате;
  2. признак берётся из ответа `check_line_refs.py --json`, а если он там не
     код (таблица документа) — из самой строки документа: `op_<имя>`,
     `ragraf_<имя>` или имя в обратных кавычках;
  3. правится только ссылка с РОВНО ОДНИМ вхождением признака; ноль или
     несколько — отказ с причиной.

Запуск:
    python tools/repair_refs_by_marker.py --dry-run
    python tools/repair_refs_by_marker.py --apply
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REF_RE = re.compile(r"(src/ragraf/[A-Za-z0-9_]+\.py):(\d+)(?:-(\d+))?")
QUOTED_RE = re.compile(r"«([^»]+)»")
OP_RE = re.compile(r"\bop_([a-z][a-z0-9_]+)\b")
TOOL_RE = re.compile(r"\bragraf_([a-z][a-z0-9_]+)\b")
TICK_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)`")

#: Признак из ответа проверки годится, только если он похож на код.
CODE_MARK = re.compile(r"^(?:def |class )|[()\"'=:]|\.\w+\(")


def collect() -> list[dict]:
    out = subprocess.run(
        [sys.executable, str(REPO / "tools" / "check_line_refs.py"), "--json"],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8",
    )
    return list((json.loads(out.stdout or "{}").get("failures") or []))


def candidates(detail: str, doc_line: str, ref_file: str) -> list[tuple[str, str]]:
    """Пары (файл, признак) в порядке надёжности.

    Файл выбирается ПО ПРИЗНАКУ, а не по первой ссылке строки: в таблице
    бывает две ссылки (индексатор и фасад), и поиск `def op_…` в индексаторе
    дал бы ноль вхождений — то есть отказ по неверной причине.
    """
    out: list[tuple[str, str]] = []
    for m in QUOTED_RE.finditer(detail):
        text = m.group(1).strip()
        if text and CODE_MARK.search(text) and "|" not in text:
            out.append((ref_file, text))
    for m in TOOL_RE.finditer(doc_line):
        out.append(("src/ragraf/mcp_server.py", f'"ragraf_{m.group(1)}"'))
    for m in OP_RE.finditer(doc_line):
        out.append(("src/ragraf/facade.py", f"def op_{m.group(1)}("))
    for m in TICK_RE.finditer(doc_line):
        name = m.group(1)
        target = "src/ragraf/cli.py" if name.startswith("cmd_") else ref_file
        out.append((target, f"def {name}("))
    return list(dict.fromkeys(out))


def find_hits(src: list[str], mark: str) -> list[int]:
    """Строки, где встречается признак. Признак бывает обрезан в ответе проверки.

    Сокращение до 40 → 28 → 20 символов — это не «подгонка»: обрезка — свойство
    ОТЧЁТА (он печатает начало признака), а не кода. Требование прежнее: ровно
    одно вхождение, иначе отказ.

    Если вхождений несколько, из них выбираются строки-ОБЪЯВЛЕНИЯ (`def …`,
    `"name": …`): упоминание в docstring — не тот адрес, который нужен читателю.
    Если и таких не одна — отказ.
    """
    base = mark.strip()
    if not base:
        return []

    def is_decl(line: str) -> bool:
        stripped = line.strip()
        if base.startswith("def "):
            return stripped.startswith("def ")
        if base.startswith('"name"'):
            return stripped.startswith('"name"')
        return False

    for size in (len(base), 40, 28, 20):
        probe = base[:size].strip()
        if len(probe) < 8:
            continue
        hits = [i + 1 for i, line in enumerate(src) if probe in line]
        if len(hits) == 1:
            return hits
        narrowed = [h for h in hits if is_decl(src[h - 1])]
        if len(narrowed) == 1:
            return narrowed
    return []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    failures = collect()
    if not failures:
        print("ссылок с ошибкой нет")
        return 0

    docs: dict[str, list[str]] = {}
    edits: list[tuple[str, int, str, str, str, list[int]]] = []
    skipped: list[str] = []
    seen: set[tuple[str, int, str]] = set()
    for f in failures:
        doc = str(f.get("doc") or "")
        line_no = int(f.get("line") or 0)
        detail = str(f.get("detail") or "")
        if not doc or not line_no:
            continue
        if (doc, line_no, detail) in seen:
            continue
        seen.add((doc, line_no, detail))
        if doc not in docs:
            docs[doc] = (REPO / doc).read_text(encoding="utf-8").split("\n")
        if line_no > len(docs[doc]):
            skipped.append(f"{doc}:{line_no} — строки нет")
            continue
        # Ссылка бывает на соседней строке: абзац в документах переносится по
        # словам. Но брать ПЕРВУЮ найденную нельзя — в таблице соседние строки
        # тоже содержат ссылки, и признак искался бы в чужом файле (замер:
        # STALE-CASCADE.md:21 — признак фасада искали в provenance.py).
        # Поэтому выбирается строка, где есть ИМЕННО тот файл, на который
        # жалуется проверка.
        ref_hint = str(f.get("ref") or "")
        text = ""
        ref_line = line_no
        best = None
        for probe in range(max(1, line_no - 3), min(len(docs[doc]), line_no + 2) + 1):
            cand_text = docs[doc][probe - 1]
            found = list(REF_RE.finditer(cand_text))
            if not found:
                continue
            distance = abs(probe - line_no)
            matches_hint = any(r.group(1) == ref_hint for r in found)
            rank = (0 if matches_hint else 1, distance)
            if best is None or rank < best[0]:
                best = (rank, probe, cand_text)
        if best is not None:
            _rank, ref_line, text = best
        refs = list(REF_RE.finditer(text))
        if not refs:
            skipped.append(f"{doc}:{line_no} — нет ссылки src/ragraf/*.py:N")
            continue
        ref_file = refs[0].group(1)
        target = REPO / ref_file
        if not target.exists():
            skipped.append(f"{doc}:{line_no} — нет файла {ref_file}")
            continue
        src = target.read_text(encoding="utf-8").split("\n")
        picked: tuple[str, str, list[int]] | None = None
        for cand_file, mark in candidates(detail, text, ref_file):
            cand_path = REPO / cand_file
            if not cand_path.exists():
                continue
            cand_src = src if cand_file == ref_file else \
                cand_path.read_text(encoding="utf-8").split("\n")
            hits = find_hits(cand_src, mark)
            if hits:
                picked = (cand_file, mark, hits)
                break
        if picked is None:
            tried = "; ".join(m for _f, m in candidates(detail, text, ref_file)[:3])
            skipped.append(f"{doc}:{line_no} — ни один признак не дал одного вхождения ({tried})")
            continue
        # Ссылка в документе может указывать на ДРУГОЙ файл, чем тот, где нашёлся
        # признак: тогда правится именно та ссылка, которая совпала, а не первая.
        token = refs[0].group(0)
        for r in refs:
            if r.group(1) == picked[0]:
                token = r.group(0)
                break
        edits.append((doc, ref_line, token, picked[1], picked[0], picked[2]))

    # Одна ссылка на строку за проход: в таблицах их бывает две.
    by_line: dict[tuple[str, int], list[tuple[str, str, int]]] = {}
    for doc, line_no, token, mark, ref_file, hits in edits:
        by_line.setdefault((doc, line_no), []).append((token, ref_file, hits[0]))
    changed = 0
    for (doc, line_no), items in by_line.items():
        text = docs[doc][line_no - 1]
        for token, ref_file, new_line in items:
            prefix = f"{ref_file}:"
            idx = text.find(prefix)
            if idx < 0:
                continue
            end = idx + len(prefix)
            m = re.match(r"\d+(?:-\d+)?", text[end:])
            if not m:
                continue
            old = m.group(0)
            new = str(new_line) if "-" not in old else f"{new_line}-{new_line}"
            text = text[:end] + new + text[end + len(old):]
            print(f"  {doc}:{line_no}  {ref_file}:{old} -> {new}")
            changed += 1
        docs[doc][line_no - 1] = text
    if args.apply:
        for doc, lines in docs.items():
            (REPO / doc).write_text("\n".join(lines), encoding="utf-8", newline="\n")
        print(f"записано документов: {len(docs)}, ссылок: {changed}")
    else:
        print(f"[dry-run] ссылок к правке: {changed}")
    for s in skipped:
        print("  ОТКАЗ:", s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
