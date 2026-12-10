#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Разведка контекста: строки README.md с термином и строки перевода с вариантом."""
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

TERMS = {
    "slice": (["slice", "slices"], {
        "ru": ["срез", "слайс"], "de": ["ausschnitt", "slice"],
        "es": ["corte", "rebanada", "slice"], "hi": ["स्लाइस", "कटौती"],
        "zh": ["切片", "切面"],
    }),
    "stale": (["stale"], {
        "ru": ["устаревш", "протухш"], "de": ["veraltet", "überholt"],
        "es": ["obsolet", "desactualiz", "caducad", "anticuad"], "hi": ["पुरान", "अद्यतन", "पुराना"],
        "zh": ["过期", "陈旧", "失效"],
    }),
    "provenance": (["provenance"], {
        "ru": ["происхожд"], "de": ["herkunft", "provenienz"],
        "es": ["procedencia", "proveniencia", "origen"], "hi": ["उद्गम", "स्रोत"],
        "zh": ["来源", "溯源", "出处"],
    }),
    "degraded": (["degraded"], {
        "ru": ["деградац", "деградир", "понижен"], "de": ["eingeschränkt", "degradiert", "reduziert"],
        "es": ["degradad", "reducid", "mermad"], "hi": ["अवनत", "सीमित", "घटित"],
        "zh": ["降级", "退化"],
    }),
    "break-even": (["break-even"], {
        "ru": ["окупаемост"], "de": ["amortisation", "break-even"],
        "es": ["rentabilidad", "equilibrio", "amortiza"], "hi": ["ब्रेक-ईवन", "हानि", "लाभ-सीमा"],
        "zh": ["回本", "盈亏", "收支"],
    }),
    "corpus": (["corpus", "corpora"], {
        "ru": ["корпус"], "de": ["korpus", "korpora"],
        "es": ["corpus", "corpora"], "hi": ["कॉर्पस", "संग्रह"],
        "zh": ["语料"],
    }),
    "delivery": (["delivery"], {
        "ru": ["поставк"], "de": ["lieferung", "auslieferung", "paket"],
        "es": ["entrega", "suministro"], "hi": ["डिलीवरी", "वितरण"],
        "zh": ["交付", "发布"],
    }),
}


def lines_of(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def show(term: str) -> None:
    english, variants = TERMS[term]
    print("=" * 100)
    print(f"ТЕРМИН: {term}")
    print("=" * 100)
    main = lines_of(ROOT / "README.md")
    print("--- README.md ---")
    for index, line in enumerate(main, 1):
        low = line.lower()
        if any(word in low for word in english):
            print(f"  {index:5d}: {line.strip()[:200]}")
    for lang, name in LANGS.items():
        print(f"--- {lang} ({name}) ---")
        for index, line in enumerate(lines_of(ROOT / "community" / name), 1):
            low = line.lower()
            hits = [word for word in variants[lang] if word in low]
            if hits:
                print(f"  {index:5d} [{','.join(hits)}]: {line.strip()[:220]}")
    print()


def main() -> int:
    for term in sys.argv[1:] or list(TERMS):
        show(term)
    return 0


if __name__ == "__main__":
    sys.exit(main())
