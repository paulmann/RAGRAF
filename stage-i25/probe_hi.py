"""Замеры по новому README.hi.md: числа, якоря, признаки неполноты (этап И25)."""
from __future__ import annotations

import io
import re
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEXT = io.open(HERE / "README.hi.md", encoding="utf-8").read()

# --- 1. числа индекса: где именно и каким образцом --------------------------
line = next(l for l in TEXT.splitlines() if "RAGRAF का अपना इंडेक्स" in l)
print("строка с числами:", line[:200])

pattern = (r"RAGRAF का अपना इंडेक्स — ([\d ]+?) फ़ाइलें, ([\d ]+?) नोड और ([\d ]+?) किनारे")
m = re.search(pattern, TEXT.replace("\u00a0", " "))
print("совпало:", bool(m), "группы:", m.groups() if m else None)
if m:
    print("числа:", tuple(int(x.replace(" ", "")) for x in m.groups()))

# --- 2. якоря оглавления против заголовков ---------------------------------
heads = [l[3:].strip() for l in TEXT.splitlines() if l.startswith("## ")]
anchors = re.findall(r"^- \[[^\]]+\]\(#([^)]+)\)", TEXT, flags=re.M)
print("\nзаголовков ##:", len(heads), " якорей в оглавлении:", len(anchors))


def github_slug(title: str) -> str:
    """Правило GitHub: строчные, пробелы в дефисы, знаки препинания убраны;
    буквы и знаки письма (включая Mc) сохраняются."""
    out = []
    for ch in title.lower():
        if ch in " -_":
            out.append("-" if ch == " " else ch)
            continue
        if unicodedata.category(ch)[0] in "LNMC":
            out.append(ch)
    return "".join(out)


mismatch = []
for anchor in anchors:
    ok = any(github_slug(h) == anchor for h in heads)
    if not ok:
        mismatch.append(anchor)
print("не совпало с заголовками:", mismatch)

# --- 3. признаки неполноты --------------------------------------------------
markers = ["यह अनुवाद अधूरा है", "अधूरा", "अपूर्ण", "0.3.x", "incomplete"]
print("\nпризнаки неполноты в файле:", {m: TEXT.count(m) for m in markers})

# --- 4. кириллица -----------------------------------------------------------
cyr = [(i, l) for i, l in enumerate(TEXT.splitlines(), 1) if re.search(r"[\u0400-\u04FF]", l)]
print("строк с кириллицей:", len(cyr), [i for i, _ in cyr])
for i, l in cyr:
    if "Русский" not in l:
        print("  ВНЕ ЯРЛЫКА:", i, l[:120])

# --- 5. какой образец даст старый вариант (сверка формы) --------------------
old = r"([\d ]+?)\s*फ़ाइलें,\s*([\d ]+?)\s*नोड,\s*([\d ]+?)\s*किनारे"
print("\nстарый образец (без «и»):", bool(re.search(old, TEXT.replace("\u00a0", " "))))
