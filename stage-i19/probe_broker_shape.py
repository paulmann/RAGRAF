# -*- coding: utf-8 -*-
"""Диагностика: что именно отвечает Community-сборка на операции брокера."""
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT / "src"))

from ragraf.config import load as load_config
from ragraf.facade import Facade

cfg = load_config(Path(r"C:\AutoClaw\RAGRAF\config\ragraf.yaml"))
facade = Facade(cfg, tool="probe", telemetry=False, watch=False)

answer = facade.op_broker_issue(secret="probe", reason="проба сборки")
print(json.dumps(answer, ensure_ascii=False, indent=2)[:2500])

print("=== путь «модуля нет» напрямую ===")
module, refusal = facade._feature_module("broker_issue", "broker", "secret-broker")
print("module:", module)
print(json.dumps(refusal, ensure_ascii=False, indent=2)[:2000])
