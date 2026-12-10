# -*- coding: utf-8 -*-
"""Проверка порч на ИТОГОВОМ инструменте из живого дерева (а не на копии в workspace)."""
from __future__ import annotations
import runpy, sys
from pathlib import Path

LIVE_TOOL = Path(r"C:\AutoClaw\RAGRAF\tools\check_glossary.py")
sandbox = r"C:\AutoClaw\RAGRAF-sandbox-i27"
sys.argv = [r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i27\corrupt_tests.py"]
module = runpy.run_path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\.work-i27\corrupt_tests.py", run_name="not_main")
module["TOOL"] = LIVE_TOOL
module["LIVE"] = Path(sandbox)
sys.exit(module["main"]())
