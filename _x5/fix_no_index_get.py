"""Отказ не должен падать, если помощник вернул неполный совет.

Измерено подсадкой в наборе: `advice['action']` при пустом совете давал
`KeyError`, то есть отказ превращался в трассировку — ровно то, чего отказ не
должен делать никогда. Чтение через `.get` с запасным текстом делает отказ
устойчивым к неполному совету, а свойство набора продолжает ловить пустоту.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x5\src\ragraf\facade.py")
text = p.read_text(encoding="utf-8")

old = '''            _advice = util.next_action(
                "index", util.to_posix(getattr(cfg, "config_path", "")),
                kind="no_index", detail="нет файла " + ", ".join(_absent))
            raise IndexNotBuilt("индекс не создан: " + str(_advice["action"]))
'''
new = '''            _advice = util.next_action(
                "index", util.to_posix(getattr(cfg, "config_path", "")),
                kind="no_index", detail="нет файла " + ", ".join(_absent))
            raise IndexNotBuilt("индекс не создан: " + str(
                _advice.get("action") or "запустите индексацию корпуса"))
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

old = '''        advice = util.next_action(env.op, self._config_hint(), kind="no_index")
        env.error = f"индекс не создан: {advice['action']}"
        env.extra["next_action"] = advice
'''
new = '''        advice = util.next_action(env.op, self._config_hint(), kind="no_index")
        # Совет читается через `.get`: неполный совет не имеет права превратить
        # отказ в трассировку (это ловится подсадкой в наборе).
        action = str(advice.get("action") or "")
        env.error = ("индекс не создан: " + action if action
                     else "индекс не создан: у корпуса нет действующей ревизии")
        env.extra["next_action"] = advice
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("facade: отказы устойчивы к неполному совету")
