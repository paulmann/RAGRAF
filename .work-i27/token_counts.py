#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сколько раз английский термин остался в переводе и какие слова его заменяют."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
LANGS = {
    "en": ROOT / "README.md",
    "ru": ROOT / "community" / "README.ru.md",
    "de": ROOT / "community" / "README.de.md",
    "es": ROOT / "community" / "README.es.md",
    "hi": ROOT / "community" / "README.hi.md",
    "zh": ROOT / "community" / "README.zh.md",
}

TOKENS = ["`provenance`", "provenance", "`stale`", "stale", "capability=degraded",
          "`degraded`", "degraded", "`slice`", "slice", "corpus", "corpora",
          "delivery", "break-even"]

VARIANTS = {
    "ru": ["срез", "слайс", "устаревш", "протух", "происхожд", "деградац", "деградир",
           "окупаемост", "корпус", "поставк"],
    "de": ["schnitt", "ausschnitt", "veraltet", "überholt", "herkunft", "provenienz",
           "degradier", "eingeschränkt", "amortisation", "korpus", "korpora", "lieferung", "paket"],
    "es": ["corte", "rebanada", "obsolet", "desactualiz", "caducad", "anticuad",
           "procedencia", "origen", "degradaci", "degradad", "rentabilidad", "equilibrio",
           "corpus", "corpora", "entrega", "suministro"],
    "hi": ["स्लाइस", "पुरान", "अद्यतन", "उद्गम", "स्रोत", "अवनत", "सीमित", "डिलीवरी", "वितरण",
           "कॉर्पस", "संग्रह", "ब्रेक", "हानि", "लाभ"],
    "zh": ["切片", "过期", "陈旧", "来源", "出处", "降级", "退化", "回本", "盈亏", "交付", "发布",
           "语料"],
}


def main() -> int:
    for lang, path in LANGS.items():
        content = path.read_text(encoding="utf-8", errors="replace").lower()
        print("=" * 70, lang, path.name)
        print("  английские токены: " + ", ".join(
            f"{token}={content.count(token.lower())}" for token in TOKENS))
        if lang in VARIANTS:
            print("  варианты перевода: " + ", ".join(
                f"{word}={content.count(word.lower())}" for word in VARIANTS[lang]))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
