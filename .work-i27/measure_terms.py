#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Разовая разведка: как термины README.md звучат в пяти переводах."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")

LANGS = {
    "ru": "README.ru.md",
    "de": "README.de.md",
    "es": "README.es.md",
    "hi": "README.hi.md",
    "zh": "README.zh.md",
}

CANDIDATES = {
    "slice": {
        "en": ["slice", "slices"],
        "ru": ["срез", "слайс"],
        "de": ["Ausschnitt", "Slice"],
        "es": ["corte", "rebanada", "slice"],
        "hi": ["स्लाइस", "कटौती"],
        "zh": ["切片", "切面"],
    },
    "stale": {
        "en": ["stale"],
        "ru": ["устаревш", "протухш"],
        "de": ["veraltet", "überholt"],
        "es": ["obsolet", "desactualiz", "caducad"],
        "hi": ["पुरान", "अद्यतन"],
        "zh": ["过期", "陈旧", "失效"],
    },
    "provenance": {
        "en": ["provenance"],
        "ru": ["происхожд"],
        "de": ["Herkunft", "Provenienz"],
        "es": ["procedencia", "proveniencia", "origen"],
        "hi": ["उद्गम", "स्रोत"],
        "zh": ["来源", "溯源", "出处"],
    },
    "degraded": {
        "en": ["degraded"],
        "ru": ["деградац", "деградир", "понижен"],
        "de": ["eingeschränkt", "degradiert", "reduziert"],
        "es": ["degradad", "reducid"],
        "hi": ["अवनत", "सीमित", "घटा"],
        "zh": ["降级", "退化"],
    },
    "break-even": {
        "en": ["break-even"],
        "ru": ["порог окупаемости", "точк* окупаемости", "окупаемост"],
        "de": ["Amortisationsschwelle", "Break-even", "Amortisation"],
        "es": ["umbral de rentabilidad", "punto de equilibrio", "amortiza"],
        "hi": ["हानि-रहित", "ब्रेक-ईवन", "लाभ-सीमा"],
        "zh": ["回本", "盈亏平衡", "收支平衡"],
    },
    "corpus": {
        "en": ["corpus", "corpora"],
        "ru": ["корпус"],
        "de": ["Korpus", "Korpora"],
        "es": ["corpus", "corpora"],
        "hi": ["कॉर्पस", "संग्रह"],
        "zh": ["语料库", "语料", "语料集"],
    },
    "delivery": {
        "en": ["delivery"],
        "ru": ["поставк"],
        "de": ["Lieferung", "Auslieferung", "Paket"],
        "es": ["entrega", "suministro"],
        "hi": ["डिलीवरी", "वितरण", "पहुँच"],
        "zh": ["交付", "发布", "打包"],
    },
}


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace").lower()


def main() -> int:
    print("=== README.md (основной документ, английский) ===")
    main_text = text(ROOT / "README.md")
    for term, forms in CANDIDATES.items():
        count = sum(main_text.count(form.lower()) for form in forms["en"])
        print(f"{term:12s} в README.md: {count:4d}  (формы: {', '.join(forms['en'])})")
    print()
    for lang, name in LANGS.items():
        path = ROOT / "community" / name
        content = text(path)
        print(f"=== {lang}: {name} ===")
        for term, forms in CANDIDATES.items():
            parts = []
            for form in forms[lang]:
                if "*" in form:
                    parts.append(f"{form}: (шаблон)")
                    continue
                found = content.count(form.lower())
                parts.append(f"{form}={found}")
            print(f"  {term:12s} " + ", ".join(parts))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
