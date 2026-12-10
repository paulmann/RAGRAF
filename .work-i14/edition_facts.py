"""Сверка объявленных возможностей изданий с фактическим состоянием."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")


def main() -> int:
    data = json.loads((ROOT / "src/ragraf/edition_baseline.json").read_text(encoding="utf-8"))
    features = data.get("features") or []
    print(f"всего записей: {len(features)}")
    for item in features:
        print(f"  {str(item.get('status')):9} {str(item.get('edition')):11} {item.get('name')}"
              f"  modules={item.get('modules') or item.get('module') or ''}")

    for name in ("shared_index.py", "quality_loop.py", "sso.py", "siem.py",
                 "attest.py", "license_offline.py"):
        print(f"  файл src/ragraf/{name}: {'есть' if (ROOT / 'src/ragraf' / name).exists() else 'нет'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
