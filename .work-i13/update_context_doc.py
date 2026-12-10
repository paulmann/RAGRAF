"""История И13 в docs/AGENTS-context.md и строка в карте файлов (§11, §14)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
DOC = ROOT / "docs/AGENTS-context.md"

ANCHOR_HISTORY = """нет» неотличимо от «дерево не осматривалось».

---
"""

NEW_HISTORY = """нет» неотличимо от «дерево не осматривалось».

**25 октября 2026 (ПРОМТ-И13).** Три долга одного класса — «число или адрес в
документе разошлись с фактом, и сигнала нет»:

1. Снимок индекса в `README.md` отставал (804 файла, 4 771 узел, 61 080 рёбер
   против фактических 810 / 4 814 / 62 162) и при этом был помечен «сверены
   25.10.2026» — то есть выдавал прошлое состояние за измерение. Теперь документ
   обязан назвать ревизию, а числа сверяются с ЗАПИСЬЮ РЕВИЗИИ
   (`tools/rev_snapshot.py`) в `Test-DocumentedNumbers`.
2. Три документа интеграции отстали на 10 операций, 18 инструментов, 2 подкоманды,
   7 проверок и 13 языков дерева, читаясь при этом как действующее описание.
   Числа приведены к факту, и те же образцы теперь сверяются по коду
   (`tools/count_surface.py`), а не по пересказу.
3. Ссылки «файл:строка» дрейфовали молча. Замер: из 40 объявленных пар
   «утверждение → объект» 31 вела не в тот объект — например
   `tools/Invoke-ProjectDoctrine.ps1:2386` указывала в пустую строку, а
   `src/ragraf/cli.py:336-356` — в запись прогона вместо отказа `slice`. Появилась
   тридцатая проверка `Test-DocumentAddresses`: `tools/check_line_refs.py`
   осматривает ссылки во всех документах текущего состояния и требует попадания в
   объявленный объект, а не только существования файла и номера.

Тогда же обход копий расширен на `config`, `catalog`, `admin`, `docs` и корень
дерева: 17 копий состояния объявлены нормой с причиной, 13 копий исходников сняты
по §8.23 (`archive/20261025-113435-i13-copies`), наблюдений в проверке стало 28
вместо 9. Baseline с тремя копиями `*.bak-ensure` упразднён: объявленная копия
исходника — это разрешение, а причина у него была только одна — «так было».

---
"""

ANCHOR_MAP = "| Навык работы с ядром (операции, рецепты восстановления) |"
NEW_ROW = ("| Числа, адреса и снимки в документах | `tools/check_line_refs.py` (ссылки «файл:строка»), "
           "`tools/rev_snapshot.py` (размеры ревизии), `tools/count_surface.py` (операции, инструменты, "
           "подкоманды, языки), `tools/Invoke-ProjectDoctrine.ps1` (`Test-DocumentedNumbers`, "
           "`Test-DocumentAddresses`) |\n")


def main() -> int:
    text = DOC.read_text(encoding="utf-8")
    if text.count(ANCHOR_HISTORY) != 1:
        print(f"ОТКАЗ: якорь истории встречается {text.count(ANCHOR_HISTORY)} раз")
        return 1
    text = text.replace(ANCHOR_HISTORY, NEW_HISTORY)
    if text.count(ANCHOR_MAP) != 1:
        print("ОТКАЗ: якорь карты файлов не уникален")
        return 1
    text = text.replace(ANCHOR_MAP, NEW_ROW + ANCHOR_MAP)
    DOC.write_bytes(text.encode("utf-8"))
    print(f"  docs/AGENTS-context.md: история И13 и строка карты файлов; {DOC.stat().st_size} байт")
    return 0


if __name__ == "__main__":
    sys.exit(main())
