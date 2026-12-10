"""Печать текущих значений ключей локалей — чтобы правка была по факту."""

import pathlib
import re
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site\languages")
KEYS = sys.argv[1:] or [
    "ui.iga_def2_d", "ui.igd_auto_f4", "ui.iga_ch_gives_cli",
    "ui.dc_t_palette_d", "site.features.footnote",
]
for locale in ("ru_RU", "en_US", "de_DE", "zh_CN"):
    text = (ROOT / f"site-{locale}.php").read_text(encoding="utf-8")
    for key in KEYS:
        for match in re.finditer(rf"'{re.escape(key)}' => (.+?),?\n", text):
            print(f"[{locale}/{key}] {match.group(1)[:260]}")
