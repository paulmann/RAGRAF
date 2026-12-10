"""Остаток правок локалей: у трёх языков формулировка отличается, у zh — два
одинаковых фрагмента. Правка по ключу: берём строку с ключом и меняем в ней.
"""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site\languages")

# ключ → (язык → (что заменить, на что))
FIXES = {
    "ui.iga_def2_d": {
        "en_US": ("all 28 corpora of the author machine", "all 56 corpora of the author machine"),
    },
    "ui.igd_auto_f4": {
        "en_US": ("28 corpora in the author registry", "56 corpora in the author registry"),
    },
    "ui.iga_ch_gives_cli": {
        "ru_RU": ("все 14 подкоманд и 52 операции", "все 26 подкоманд и 74 операции"),
    },
    "ui.dc_t_palette_d": {
        "en_US": ("the 52 operations are 52 palette commands",
                  "the 74 operations are 74 palette commands"),
    },
    "site.features.footnote": {
        "zh_CN": ("另有 11 种按纯文本收录", "另有 40 种按纯文本收录"),
    },
}

for key, per_locale in FIXES.items():
    for locale, (old, new) in per_locale.items():
        path = ROOT / f"site-{locale}.php"
        text = path.read_text(encoding="utf-8")
        pattern = re.compile(rf"('{re.escape(key)}' => [^\n]*)")
        matches = pattern.findall(text)
        if len(matches) != 1:
            print(f"!! {locale}/{key}: строк {len(matches)}")
            continue
        line = matches[0]
        if line.count(old) != 1:
            print(f"!! {locale}/{key}: фрагмент найден {line.count(old)} раз")
            continue
        text = text.replace(line, line.replace(old, new, 1), 1)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"{locale}/{key}: исправлено")
