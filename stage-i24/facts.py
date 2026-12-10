"""Факты для отчёта этапа И24: строки, размеры, суммы, ревизия."""
from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def find_line(path: Path, needle: str) -> int:
    for index, line in enumerate(io.open(path, encoding="utf-8"), 1):
        if needle in line:
            return index
    return 0


es = ROOT / "community/README.es.md"
tr = ROOT / "docs/03_implementation/translations.json"
src = ROOT / "docs/03_implementation/RELEASE-SOURCES.md"

text = io.open(es, encoding="utf-8").read()
lines = text.splitlines()
print("README.es.md")
print("  строк:", len(lines), "символов:", len(text), "байт:", es.stat().st_size)
print("  sha256:", digest(es))
print("  ## разделов:", sum(1 for l in lines if l.startswith("## ")),
      "### подразделов:", sum(1 for l in lines if l.startswith("### ")))
print("  блоков команд:", sum(1 for l in lines if re.match(r"^\s*(```|~~~)", l)) // 2,
      "строк таблиц:", sum(1 for l in lines if l.startswith("|")))
print("  шапка: строка", find_line(es, "Traducción completa"), "-",
      io.open(es, encoding="utf-8").read().splitlines()[5][:60])
print("  маркер неполноты:", "Esta traducción está incompleta" in text)
print("  кириллица вне ярлыка:", sum(
    1 for l in lines if re.search(r"[\u0400-\u04FF]", l) and "Русский" not in l))

data = json.loads(io.open(tr, encoding="utf-8").read())
es_state = next(s for s in data["states"] if s["path"] == "community/README.es.md")
print("translations.json")
print("  sha256:", digest(tr), "stage:", data["stage"])
print("  запись es:", es_state["state"], es_state.get("version"))
print("  строка записи es:", find_line(tr, '"path": "community/README.es.md"'))
print("  частичных:", [s["path"] for s in data["states"] if s["state"] == "partial"])

print("RELEASE-SOURCES.md")
print("  sha256:", digest(src))
print("  строка es в таблице §1а:", find_line(src, "| `README.es.md` | **полный на 0.4.0**"))
print("  абзац об испанском:", find_line(src, "**Испанский перевод переведён целиком"))
print("  голова сверки:", find_line(src, "**Публичный `main` на момент сверки:**"))
print("  строк «да»:", io.open(src, encoding="utf-8").read().count("| да |"),
      "строк «нет»:", io.open(src, encoding="utf-8").read().count("| нет |"))

snapshot = subprocess.run([sys.executable, str(ROOT / "tools/rev_snapshot.py"),
                           "--project", str(ROOT / "config/ragraf.yaml")],
                          capture_output=True, text=True, encoding="utf-8")
print("ревизия:", snapshot.stdout.strip().splitlines()[-1] if snapshot.stdout.strip() else "—")
