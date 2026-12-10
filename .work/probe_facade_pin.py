# -*- coding: utf-8 -*-
"""Проверка: фасад на чужом корпусе теперь наблюдает хеш, а не пустую строку."""
from __future__ import annotations

import sys
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import facade as facade_mod  # noqa: E402
from ragraf import pin as pin_mod  # noqa: E402

for root in (r"C:\AutoClaw\RAGRAF.git\RAGRAF", r"C:\AutoClaw\RevoAp", r"C:\AutoClaw\AMD"):
    instance = facade_mod.Facade.__new__(facade_mod.Facade)
    instance.cfg = types.SimpleNamespace(root=root)
    observed = facade_mod.Facade._observed_hash(instance, "op_search")
    print(f"{root} -> observed={observed[:16] or '(пусто)'}")
print("всего операций в описании:", len(pin_mod.hashes(REPO)))
