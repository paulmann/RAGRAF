# -*- coding: utf-8 -*-
"""Объявить возможность `doc-graph` в инвентаре цепочки изданий.

Проверка `tools/release/check_pro_delivery.py` собирает инвентари по цепочке
Community → Enterprise и требует, чтобы каждая платная возможность была названа
ровно один раз. Новая возможность без записи в инвентаре — провал поставки
(измерено: «возможность 'doc-graph' (pro) не названа ни в одном инвентаре»).

Запись лежит отдельным файлом `inventory_entry.toml`: текст с тройными кавычками
внутри python-строки разобрать нельзя, и первая попытка это подтвердила.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

STAGE = Path(__file__).resolve().parent
LIVE = Path(os.environ.get("RAGRAF_LIVE") or r"C:\AutoClaw\RAGRAF")
BACKUP = Path(os.environ.get("TEMP") or ".") / "ragraf-docgraph-backups" / "docs3"

ANCHOR = '[[shipped]]\nfeature = "shared-index"\n'


def main() -> int:
    path = LIVE / "enterprise" / "inventory.toml"
    text = path.read_text(encoding="utf-8")
    if 'feature = "doc-graph"' in text:
        print("  запись doc-graph уже есть")
        return 0
    count = text.count(ANCHOR)
    if count != 1:
        raise SystemExit(f"якорь shared-index встречается {count} раз(а)")
    entry = (STAGE / "inventory_entry.toml").read_text(encoding="utf-8")
    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, BACKUP / "inventory.toml")
    path.write_text(text.replace(ANCHOR, entry + ANCHOR, 1),
                    encoding="utf-8", newline="\n")
    print("  enterprise/inventory.toml: запись doc-graph (pro)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
