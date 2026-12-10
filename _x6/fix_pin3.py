"""Раздел 8 набора: подсадка должна ломать ИМЕННО то, на чём держится свойство.

Первый вариант подменял `canonical` на `json.dumps` без сортировки — и хеш не
менялся, потому что `description()` собирает словарь уже в алфавитном порядке.
Это не «подсадка не поймана», а «подсадка была холостой»: проверять надо
сортировку на неотсортированных данных и участие умолчаний в описании.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_contract_pin.py")
text = p.read_text(encoding="utf-8")
old = '''    real = pin_mod.canonical
    pin_mod.canonical = lambda payload: json.dumps(payload, ensure_ascii=False)
    try:
        loose = {name: pin_mod.hash_of(corpus, name) for name in ("alpha", "beta")}
    finally:
        pin_mod.canonical = real
    check(loose != first,
          "без сортировки ключей хеш другой — свойство 1 держится на канонизации",
          f"{loose.get('alpha', '')[:12]} vs {first['alpha'][:12]}")
    check(pin_mod.hashes(corpus) == first, "на настоящей канонизации хеш прежний")'''
new = '''    # 8.1 Канонизация действительно сортирует ключи: два порядка одного словаря
    # дают ОДНУ запись. Это и есть свойство, на котором стоит хеш.
    left = pin_mod.canonical({"beta": 1, "alpha": 2})
    right = pin_mod.canonical({"alpha": 2, "beta": 1})
    check(left == right, "canonical гасит порядок ключей", f"{left} vs {right}")
    real = pin_mod.canonical
    pin_mod.canonical = lambda payload: json.dumps(payload, ensure_ascii=False)
    try:
        broken_left = pin_mod.canonical({"beta": 1, "alpha": 2})
        broken_right = pin_mod.canonical({"alpha": 2, "beta": 1})
    finally:
        pin_mod.canonical = real
    check(broken_left != broken_right,
          "подсадка: без сортировки порядок снова влияет (свойство 8.1 ловит)",
          f"{broken_left} vs {broken_right}")

    # 8.2 Умолчания входят в описание: если их выкинуть, хеш обязан измениться.
    real_desc = pin_mod.description

    def without_defaults(op):
        item = real_desc(op)
        for param in item["params"]:
            param.pop("default", None)
        return item

    pin_mod.description = without_defaults
    try:
        loose = pin_mod.hash_of(corpus, "alpha")
    finally:
        pin_mod.description = real_desc
    check(loose != first["alpha"],
          "подсадка: без умолчаний хеш другой (иначе умолчание не входит в пин)",
          f"{loose[:12]} vs {first['alpha'][:12]}")
    check(pin_mod.hashes(corpus) == first, "на настоящем описании хеш прежний")'''
assert text.count(old) == 1
p.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
print("test_contract_pin: подсадки 8.1 и 8.2")
