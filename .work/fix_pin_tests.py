# -*- coding: utf-8 -*-
"""Заменить склейки FACADE_STUB+... на facade_text(...): у склеек операция
попадала после класса, и разбор AST её не видел."""
import pathlib

path = pathlib.Path("tests/test_contract_pin.py")
text = path.read_text(encoding="utf-8")

pairs = [
    ("make_corpus(three, FACADE_STUB + FACADE_GAMMA)",
     "make_corpus(three, facade_text(GAMMA))"),
    ("""(FACADE_STUB + FACADE_GAMMA + FACADE_DELTA)
            .replace('limit: int = 10', 'limit: int = 99') + FACADE_EPSILON,""",
     "facade_text(GAMMA, DELTA, EPSILON, limit_default=99),"),
    ("""(FACADE_STUB + FACADE_GAMMA + FACADE_DELTA)
            .replace('limit: int = 10', 'limit: int = 99'), encoding="utf-8")""",
     "facade_text(GAMMA, DELTA, limit_default=99), encoding=\"utf-8\")"),
    ("(FACADE_STUB + FACADE_GAMMA).replace('limit: int = 10', 'limit: int = 12')",
     "facade_text(GAMMA, limit_default=12)"),
    ("FACADE_STUB + FACADE_GAMMA + FACADE_DELTA",
     "facade_text(GAMMA, DELTA)"),
    ("FACADE_STUB + FACADE_GAMMA",
     "facade_text(GAMMA)"),
    ("FACADE_STUB.replace('limit: int = 10', 'limit: int = 11')",
     "facade_text(limit_default=11)"),
    ("""write_text(FACADE_STUB,
                                                             encoding="utf-8")""",
     """write_text(facade_text(limit_default=99),
                                                             encoding="utf-8")"""),
    ("""check(stale["state"] == "partial" and stale["stale"] == 4,""",
     """check(stale["state"] == "partial" and stale["stale"] == 3,"""),
]

for old, new in pairs:
    count = text.count(old)
    print(f"{count}× {old.splitlines()[0][:70]}")
    if count == 0:
        raise SystemExit(f"не найдено: {old[:60]!r}")
    text = text.replace(old, new)
path.write_text(text, encoding="utf-8", newline="\n")
print("записано")
