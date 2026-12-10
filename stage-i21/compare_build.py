# -*- coding: utf-8 -*-
"""Сверка состава: сколько файлов в опубликованной поставке и в новой сборке."""
from __future__ import annotations

import urllib.request
from pathlib import Path

url = "https://raw.githubusercontent.com/paulmann/RAGRAF/main/checksums.sha256"
with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ragraf"}), timeout=30) as response:
    published = response.read().decode("utf-8").splitlines()
print(f"опубликовано (main): строк в checksums.sha256 = {len(published)}")

build = Path(r"C:\Users\MVD~1.AMD\AppData\Local\Temp\ragraf-release-i21b\checksums.sha256")
fresh = build.read_text(encoding="utf-8").splitlines()
print(f"новая сборка: строк в checksums.sha256 = {len(fresh)}")

pub_paths = {line.split(None, 1)[1].strip() for line in published if line.strip()}
new_paths = {line.split(None, 1)[1].strip() for line in fresh if line.strip()}
print(f"добавлено ({len(new_paths - pub_paths)}): {sorted(new_paths - pub_paths)}")
print(f"исчезло ({len(pub_paths - new_paths)}): {sorted(pub_paths - new_paths)}")
