"""Две правки по итогам первого прогона набора X6.

1. Возраст пина не считался: `observe` принимал его параметром, но никто не
   передавал. Возраст обязан считаться там же, где читается пин, — иначе поле
   «возраст» всегда пустое, а это ровно то, ради чего оно нужно.
2. Набор проверял расхождение на другом каталоге: `status` сравнивает пин с
   описанием ТОГО ЖЕ корпуса, поэтому расхождения не видел. Правится набор:
   умолчание меняется в самом корпусе.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. pin.observe: возраст из строки пина ---------------------------------
p = ROOT / "src" / "ragraf" / "pin.py"
text = p.read_text(encoding="utf-8")
old = '''def observe(conn: sqlite3.Connection, op: str, observed: str, *, root: str | Path,
            pin_age: int | None = None) -> dict[str, Any] | None:'''
new = '''def observe(conn: sqlite3.Connection, op: str, observed: str, *,
            root: str | Path) -> dict[str, Any] | None:'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

old = '''    ensure_schema(conn)
    pinned = (pins(conn).get(str(op)) or {}).get("hash") or ""
    if not pinned or pinned == observed:
        return None'''
new = '''    ensure_schema(conn)
    item = pins(conn).get(str(op)) or {}
    pinned = str(item.get("hash") or "")
    if not pinned or pinned == observed:
        return None
    # Возраст считается ЗДЕСЬ: он относится к пину, а не к вызову, и передавать
    # его снаружи значило бы разрешить вызывающему назвать любое число.
    pin_age = _age_seconds(str(item.get("approved_at") or ""))'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("pin: возраст считается при наблюдении")

# --- 2. Набор: менять умолчание в САМОМ корпусе ----------------------------
p = ROOT / "tests" / "test_contract_pin.py"
text = p.read_text(encoding="utf-8")
old = '''    observed_new = pin_mod.hash_of(changed_corpus, "alpha")
    event = pin_mod.observe(conn, "alpha", observed_new, root=corpus)'''
new = '''    # Умолчание меняется в САМОМ корпусе: `status` сравнивает пин с описанием
    # того же корпуса, и расхождение на другом каталоге он не увидит (измерено
    # первым прогоном набора).
    (corpus / "src" / "ragraf" / "facade.py").write_text(changed_default,
                                                         encoding="utf-8")
    observed_new = pin_mod.hash_of(corpus, "alpha")
    check(observed_new == changed_hash, "хеш после правки совпадает с ожидаемым",
          f"{observed_new[:12]} vs {changed_hash[:12]}")
    event = pin_mod.observe(conn, "alpha", observed_new, root=corpus)'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

old = '''    pin_mod.approve(conn, corpus, op="alpha", by="проверка")
    # Пин ставится на ОПИСАНИЕ ИЗ ЭТОГО КОРПУСА, поэтому «расхождение» снимается
    # только когда описание совпало: подтверждаем заново и сверяем.
    pinned_now = pin_mod.pins(conn)["alpha"]["hash"]
    after = pin_mod.status(conn, corpus)
    check(after["totals"]["mismatches"] == 0, "после подтверждения расхождений нет",
          str(after["mismatches"]))
    check(pinned_now == first["alpha"], "пин вернулся к текущему описанию",
          f"{pinned_now[:12]} vs {first['alpha'][:12]}")
    silent = pin_mod.observe(conn, "alpha", first["alpha"], root=corpus)
    check(silent is None, "совпавший вызов молчит")'''
new = '''    pin_mod.approve(conn, corpus, op="alpha", by="проверка")
    pinned_now = pin_mod.pins(conn)["alpha"]["hash"]
    after = pin_mod.status(conn, corpus)
    check(after["totals"]["mismatches"] == 0, "после подтверждения расхождений нет",
          str(after["mismatches"]))
    check(pinned_now == pin_mod.hash_of(corpus, "alpha"),
          "пин встал на ТЕКУЩЕЕ описание", f"{pinned_now[:12]}")
    silent = pin_mod.observe(conn, "alpha", observed_new, root=corpus)
    check(silent is None, "совпавший вызов молчит")'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

# Дальше корпус должен вернуться к исходному описанию, иначе проверки 4–6
# сравнивают разные состояния.
old = '''    print()
    print("=" * 78)
    print("5. НЕТРОНУТЫЕ ОПЕРАЦИИ НЕ ШУМЯТ")'''
new = '''    # Корпус возвращается к исходному описанию: подтверждение уже прошло, и
    # дальнейшие проверки должны видеть ровно то состояние, что описано.
    (corpus / "src" / "ragraf" / "facade.py").write_text(FACADE_STUB,
                                                         encoding="utf-8")
    pin_mod.approve(conn, corpus, everything=True, by="проверка")

    print()
    print("=" * 78)
    print("5. НЕТРОНУТЫЕ ОПЕРАЦИИ НЕ ШУМЯТ")'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("test_contract_pin: расхождение в самом корпусе")
