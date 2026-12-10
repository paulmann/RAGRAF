"""Объявить пары «утверждение → объект» для документа X3.

Каждая ссылка нового документа попадает под проверку ПОПАДАНИЯ: пара называет
файл и признак, который обязан стоять в указанных строках. Иначе адрес снова
уедет при первом же сдвиге кода, и никто этого не заметит.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\check_line_refs.py")
text = p.read_text(encoding="utf-8")

anchor_block = '''# X3 (09.11.2026): якоря замысла. Каждая ссылка документа CONTRACT-ANCHORS.md
# проверяется попаданием: адрес обязан вести на строку с названным признаком.
PAIRS = PAIRS + (
    dict(doc="docs/03_implementation/CONTRACT-ANCHORS.md",
         anchor="При вводе `contract-drift` было записано",
         path="src/ragraf/contracts.py",
         marker="размазывается комментариями внутри кода"),
    dict(doc="docs/03_implementation/CONTRACT-ANCHORS.md",
         anchor="Модуль якоря — это тот же модуль манифеста",
         path="src/ragraf/anchors.py", marker="def load("),
    dict(doc="docs/03_implementation/CONTRACT-ANCHORS.md",
         anchor="Модуль якоря — это тот же модуль манифеста",
         path="src/ragraf/contracts.py", marker="def _merge_declared"),
    dict(doc="docs/03_implementation/CONTRACT-ANCHORS.md",
         anchor="`START_CONTRACT` может стоять и внутри блока модуля",
         path="src/ragraf/anchors.py", marker="def close_contract"),
    dict(doc="docs/03_implementation/CONTRACT-ANCHORS.md",
         anchor="Список остаётся закрытым",
         path="src/ragraf/contracts.py", marker="DRIFT_KINDS = ("),
    dict(doc="docs/03_implementation/CONTRACT-ANCHORS.md",
         anchor="Полный обход рёбер живого корпуса",
         path="src/ragraf/contracts.py", marker="def _module_edges"),
)

'''

marker = "\nPAIRS = PAIRS + (\n"
# Вставляем объявление сразу после первого блока PAIRS (перед «Ловушка 54»).
target = "# Ловушка 54 (06.11.2026)"
assert text.count(target) == 1
text = text.replace(target, anchor_block + target, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("ok")
