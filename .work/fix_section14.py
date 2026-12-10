# -*- coding: utf-8 -*-
"""Раздел 14: артефакт собирается из ИСТОЧНИКА, а проверяется по ПОСТАВКЕ.

Причина правки: первый вариант кормил сборщику корпус без `src/ragraf/__init__.py`,
и версия в файле оказывалась пустой — ровно тот дефект, который проверка ловит.
"""
import pathlib

path = pathlib.Path("tests/test_contract_pin.py")
lines = path.read_text(encoding="utf-8").splitlines()
start = next(n for n, line in enumerate(lines) if line.strip() == 'delivery = sandbox / "delivery"')
end = next(n for n, line in enumerate(lines)
           if 'сборка без описаний не выпускается' in line) + 1

new = '''    delivery = sandbox / "delivery"
    source_tree = sandbox / "artifact-source"
    for root in (delivery, source_tree):
        (root / "src" / "ragraf").mkdir(parents=True, exist_ok=True)
        (root / "src" / "ragraf" / "facade.py").write_text(facade_text(GAMMA),
                                                          encoding="utf-8")
        (root / "src" / "ragraf" / "__init__.py").write_text(
            '__version__ = "9.9.9"\\n', encoding="utf-8")
    src_journal = source_tree / ".ragraf" / "control.sqlite"
    src_journal.parent.mkdir(parents=True, exist_ok=True)
    src_conn = journal(src_journal)
    try:
        pin_mod.approve(src_conn, source_tree, everything=True, by="проверка")
    finally:
        src_conn.close()
    pins_path = builder.write_pins(delivery, source_tree)
    document = json.loads(pins_path.read_text(encoding="utf-8"))
    check(document.get("ops_total") == 3 and set(document.get("ops") or {}) ==
          {"alpha", "beta", "gamma"},
          "в файле все операции упакованного кода", str(document.get("ops_total")))
    check(document.get("version") == "9.9.9", "версия взята из кода поставки",
          str(document.get("version")))
    check(document.get("pin_state") == "agreed" and len(document.get("pins") or {}) == 3,
          "подтверждённый набор уехал вместе с описаниями", str(document.get("pin_state")))
    first_bytes = pins_path.read_bytes()
    builder.write_pins(delivery, source_tree)
    check(pins_path.read_bytes() == first_bytes, "два прогона дают одинаковые байты")
    ok_code, ok_message = gate.check_pins_artifact(delivery)
    check(ok_code == 0 and "совпадают" in ok_message, "файл сходится с кодом поставки",
          ok_message[:120])
    (delivery / "src" / "ragraf" / "facade.py").write_text(
        facade_text(GAMMA, limit_default=12), encoding="utf-8")
    drift_code, drift_message = gate.check_pins_artifact(delivery)
    check(drift_code == 1 and "хеш расходится" in drift_message,
          "подмена кода в поставке ловится", drift_message[:120])
    (delivery / "src" / "ragraf" / "facade.py").write_text(facade_text(GAMMA),
                                                          encoding="utf-8")
    (delivery / "src" / "ragraf" / "__init__.py").write_text(
        '__version__ = "9.9.8"\\n', encoding="utf-8")
    version_code, version_message = gate.check_pins_artifact(delivery)
    check(version_code == 1 and "версия в файле" in version_message,
          "расхождение версии ловится", version_message[:120])
    pins_path.unlink()
    missing_code, missing_message = gate.check_pins_artifact(delivery)
    check(missing_code == 1 and "нет ops_pins.json" in missing_message,
          "сборка без описаний не выпускается", missing_message[:120])'''.splitlines()

lines[start:end] = new
path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
print("раздел 14 заменён, строк:", len(new))
