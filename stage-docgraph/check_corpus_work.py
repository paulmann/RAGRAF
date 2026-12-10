# -*- coding: utf-8 -*-
"""Что попало в корпус из служебных каталогов: `.work`, `stage-docgraph`, копии."""

from __future__ import annotations

import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
sys.path.insert(0, str(LIVE / "src"))

from ragraf import corpus as corpus_mod  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402


def main() -> int:
    cfg = load_config(LIVE / "config" / "ragraf.yaml")
    scan = corpus_mod.scan(cfg)
    paths = [f.path for f in scan.files]
    print(f"файлов в корпусе: {len(paths)}")
    for prefix in (".work/", ".zwork/", "stage-docgraph/", ".stage-docgraph/"):
        hit = [p for p in paths if p.startswith(prefix)]
        print(f"  {prefix:20s} {len(hit)}")
        for p in hit[:8]:
            print(f"      {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
