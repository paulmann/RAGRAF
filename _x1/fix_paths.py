from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
targets = [
    ROOT / "docs/plans/PROMPT-X1-2026-11-09.md",
    ROOT / "docs/plans/PLAN-PRO-ENTERPRISE-2026-11-09.md",
]

pairs = [
    ("`C:\\AutoClaw\\RAGRAF` (НЕ в `C:\\AutoClaw\\RAGRAF.git\\RAGRAF` — там устаревший клон без\nслоя изданий).",
     "рабочее дерево проекта (каталог, где лежат `src/ragraf/facade.py` и\n`config/ragraf.yaml`), а НЕ устаревший git-клон без слоя изданий."),
    ("`C:\\AutoClaw\\RAGRAF\\docs\\plans\\PLAN-PRO-ENTERPRISE-2026-11-09.md`",
     "`docs/plans/PLAN-PRO-ENTERPRISE-2026-11-09.md`"),
    ("`C:\\AutoClaw\\RAGRAF\\docs\\plans\\PROMPT-X2-2026-11-09.md`",
     "`docs/plans/PROMPT-X2-2026-11-09.md`"),
    ("`C:\\AutoClaw\\RAGRAF`", "рабочее дерево проекта"),
    ("`C:\\AutoClaw\\RAGRAF.git\\RAGRAF`", "устаревший git-клон проекта"),
    ("C:\\AutoClaw\\RAGRAF", "рабочее дерево проекта"),
]

for path in targets:
    if not path.is_file():
        continue
    text = path.read_text(encoding="utf-8")
    before = text.count("C:\\AutoClaw")
    for old, new in pairs:
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"{path.name}: абсолютных путей было {before}, осталось {text.count('C:\\\\AutoClaw')}")
