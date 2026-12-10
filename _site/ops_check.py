"""Сверка: какие операции упоминает вики сайта и какие есть в коде.

Нужна, чтобы инвентарь расхождений был по факту, а не «кажется, устарело».
"""

import pathlib
import re
import sys

sys.path.insert(0, r"C:\AutoClaw\RAGRAF\src")
from ragraf import surface  # noqa: E402

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
ops = [item["name"] for item in surface.ops_of(ROOT)]
wiki = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\ragraf-site\content\wiki\ru")

print(f"операций в коде: {len(ops)}")
for name in ("members", "live_grep", "list_capabilities", "themes", "preflight",
             "contract_pin_status", "contract_pin_approve", "quality_pair",
             "doc_asof", "dependents", "doc_search", "doc_get"):
    print(f"  {name}: {'есть' if name in ops else 'НЕТ'}")

mentioned: dict[str, set[str]] = {}
for page in sorted(wiki.glob("*.md")):
    text = page.read_text(encoding="utf-8")
    names = set(re.findall(r"`([a-z][a-z0-9_]{2,40})`", text))
    for name in names & set(ops):
        mentioned.setdefault(name, set()).add(page.name)
    missing = sorted(names - set(ops))
    print(f"{page.name}: операций кода упомянуто {len(names & set(ops))}, "
          f"неизвестных имён {len(missing)}: {', '.join(missing[:6])}")
