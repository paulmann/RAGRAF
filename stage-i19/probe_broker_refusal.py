# -*- coding: utf-8 -*-
"""Проба собранной Community-сборки: брокера нет, и ОБА пути отказа названы.

Проверяется то, что обещано снаружи, а не наличие файла:

1. `src/ragraf/broker.py` и `tests/test_broker.py` в сборке отсутствуют, а
   `src/ragraf/vault.py` на месте (хранилище секретов остаётся в Community);
2. импорт `ragraf.broker` невозможен — граница держится отсутствием файла;
3. операции `broker_issue` и `broker_rotate` отвечают ОТКАЗОМ, а не падением:
   при действующей лицензии community — `EditionRefusal` с названием уровня,
   при открытой лицензии без модуля (проверяется прямым вызовом
   `_feature_module`) — `FeatureUnavailable` с названием отсутствующего модуля.

Разделение путей — измеренный факт, а не украшение: заявление «отвечают
FeatureUnavailable» верно только для второго случая, и путать их значило бы
описывать сборку неточно.

Запуск: python probe_broker_refusal.py <корень сборки> [конфиг корпуса]
Код возврата: 0 — все свойства выполняются, 1 — нет.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT / "src"))

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


print("=== 1. Файлов закрытого модуля в сборке нет ===")
check(not (ROOT / "src/ragraf/broker.py").exists(), "src/ragraf/broker.py отсутствует")
check(not (ROOT / "tests/test_broker.py").exists(), "tests/test_broker.py отсутствует")
check((ROOT / "src/ragraf/vault.py").exists(), "src/ragraf/vault.py на месте (хранилище остаётся в Community)")

print("=== 2. Импорт закрытого модуля невозможен ===")
try:
    import ragraf.broker  # noqa: F401
    check(False, "import ragraf.broker падает", "модуль импортировался — граница не держится")
except ModuleNotFoundError as exc:
    check(True, f"import ragraf.broker → ModuleNotFoundError: {exc}")

print("=== 3. Операции отвечают отказом с названной причиной ===")
from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

# Корпус берётся у живого дерева (только чтение): проверяется ОТКАЗ сборки,
# а не содержимое индекса. Код — из собранного дерева: его src стоит первым.
config_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(r"C:\AutoClaw\RAGRAF\config\ragraf.yaml")
facade = Facade(load_config(config_path), tool="probe", telemetry=False, watch=False)

for operation, call in (
    ("broker_issue", lambda: facade.op_broker_issue(secret="probe", reason="проба сборки")),
    ("broker_rotate", lambda: facade.op_broker_rotate(secret="probe", mode="status")),
):
    try:
        answer = call()
    except Exception as exc:  # noqa: BLE001 — падение и есть провал пробы
        check(False, f"{operation} не падает", f"{type(exc).__name__}: {exc}")
        continue
    error = str(answer.get("error") or "")
    refused = answer.get("refused") or {}
    check(answer.get("found") is False, f"{operation}: found=false", str(answer.get("found")))
    check(error.startswith("EditionRefusal"), f"{operation}: отказ по изданию назван", error[:90])
    check(bool(refused.get("reason")), f"{operation}: причина названа", str(refused.get("reason"))[:90])
    check(refused.get("feature") == "secret-broker", f"{operation}: названа возможность secret-broker",
          str(refused.get("feature")))
    check(refused.get("requires_edition") == "pro", f"{operation}: назван требуемый уровень pro",
          str(refused.get("requires_edition")))
    print(f"       {error}")

print("=== 4. Путь «лицензия открыта, модуля нет» отвечает FeatureUnavailable ===")
module, refusal = facade._feature_module("broker_issue", "broker", "secret-broker")
check(module is None, "модуль broker не найден", str(module))
error = str((refusal or {}).get("error") or "")
refused = (refusal or {}).get("refused") or {}
check(error.startswith("FeatureUnavailable"), "ошибка FeatureUnavailable", error[:90])
check(refused.get("module") == "broker.py", "назван отсутствующий модуль", str(refused.get("module")))
check(refused.get("error") == "ModuleNotFoundError", "назван класс ошибки импорта",
      str(refused.get("error")))
print(f"       {error}")

print(f"\nитог: OK {PASS}, FAIL {FAIL}")
sys.exit(1 if FAIL else 0)
