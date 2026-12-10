# -*- coding: utf-8 -*-
"""X15: убрать walrus-хак из _sample_call — локальный импорт вместо __import__."""
import pathlib

path = pathlib.Path("src/ragraf/facade.py")
text = path.read_text(encoding="utf-8")
old = '''        name = probe_method(op) if (probe_method := getattr(
            __import__(__package__ + ".pin", fromlist=["pin"]), "probe_method", None)) else ""
        method = getattr(self, name or ("op_" + str(op)), None)
        if method is None:
            raise AttributeError(f"метода {name or ('op_' + str(op))} нет в этой сборке")
        return method(**dict(args or {}))'''
new = '''        from . import pin as pin_mod  # локальный импорт: циклов на уровне модуля нет

        name = pin_mod.probe_method(op)
        method = getattr(self, name, None)
        if method is None:
            raise AttributeError(f"метода {name} нет в этой сборке")
        return method(**dict(args or {}))'''
count = text.count(old)
print("совпадений:", count)
if count != 1:
    raise SystemExit("якорь не найден один раз")
path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
print("записано")
