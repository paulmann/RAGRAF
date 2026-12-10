"""Инструменты MCP: что реально объявлено и что упоминает вики сайта."""

from __future__ import annotations

import pathlib
import re
import sys

sys.path.insert(0, r"C:\AutoClaw\RAGRAF\src")
from ragraf import surface  # noqa: E402

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
tools = set(surface.tools_of(ROOT))
print(f"инструментов в коде: {len(tools)}")

wiki = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site\content\wiki")
cited: set[str] = set()
for page in wiki.rglob("*.md"):
    cited |= set(re.findall(r"\b(ragraf_[a-z0-9_]+)\b", page.read_text(encoding="utf-8")))
print(f"упомянуто в вики: {len(cited)}")
print("нет в коде:", ", ".join(sorted(cited - tools)) or "—")
print("в коде, но не упомянуто:", len(tools - cited))
print("примеры:", ", ".join(sorted(tools - cited)[:10]))
