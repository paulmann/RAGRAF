"""Перенести `next_action` в `util.py` — как обещано в промте X5.

Отдельный модуль был бы вторым адресом одного помощника: промт называет
`util.next_action`, и вызывающий код должен найти его там, где написано.
"""

import pathlib

root = pathlib.Path(r"C:\AutoClaw\RAGRAF")
source = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x5\src\ragraf\next_action.py")
text = source.read_text(encoding="utf-8")
# Отрезаем шапку модуля: она описывает отдельный файл.
marker = "from __future__ import annotations"
body = text[text.index(marker):]
body = body.replace("from __future__ import annotations\n\n", "", 1)

util = root / "src" / "ragraf" / "util.py"
target = util.read_text(encoding="utf-8")
section = (
    "\n\n# --------------------------------------------------------------------------\n"
    "# Единый текст отказа\n"
    "# --------------------------------------------------------------------------\n"
    "#\n"
    "# Зачем один помощник. Отказы писались в трёх местах и разными словами, а совет,\n"
    "# что делать, был только у части ответов и каждый раз формулировался заново.\n"
    "# Правило: у отказа обязаны быть что не так, почему, ОДНА команда и признак\n"
    "# «возможно ли это вообще». Виды отказа — закрытый список.\n"
    + body.rstrip("\n") + "\n"
)
if "def next_action(" in target:
    print("util.py: помощник уже есть")
else:
    util.write_text(target.rstrip("\n") + section, encoding="utf-8", newline="\n")
    print("util.py: next_action добавлен")
