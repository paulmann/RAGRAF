"""И33: ссылки, сдвинутые правкой (номер строки — по признаку, не «на глаз»)."""
from __future__ import annotations

import shutil
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
STAMP = "bak-20261030-stage7"


def patch(rel: str, pairs: list[tuple[str, str]]) -> None:
    path = REPO / rel
    data = path.read_text(encoding="utf-8")
    before = data
    for old, new in pairs:
        count = data.count(old)
        if count != 1:
            raise SystemExit(f"{rel}: ожидалось 1 вхождение, найдено {count}:\n{old[:160]}")
        data = data.replace(old, new)
    if data == before:
        print(f"без изменений: {rel}")
        return
    shutil.copy2(path, path.with_name(path.name + "." + STAMP))
    path.write_text(data, encoding="utf-8", newline="\n")
    print(f"правлен: {rel}")


patch("docs/00_plan/PLAN.md", [
    ("| версия | **0.5.0** (`src/ragraf/__init__.py:9`) | чтение файла |",
     "| версия | **0.5.3** (`src/ragraf/__init__.py:9`) | чтение файла |"),
])

patch("docs/AGENTS-context.md", [
    ("Исправлено в двух местах: `src/ragraf/settings.py:502`",
     "Исправлено в двух местах: `src/ragraf/settings.py:505`"),
    ("явно заданное, `src/ragraf/settings.py:502`)",
     "явно заданное, `src/ragraf/settings.py:505`)"),
    ("наборе есть (`tests/test_doc_layer_archive.py:108`, `atexit`), но был оборван в\n"
     "`except OSError: pass` — то есть при неудаче молчал, и след жил до первого расхождения числа",
     "наборе был (`atexit`-обработчик, `tests/test_doc_layer_archive.py:126`), но оборвался в\n"
     "`except OSError: pass` — то есть при неудаче молчал, и след жил до первого расхождения числа"),
])

patch("AGENTS.md", [
    ('(`src/ragraf/catalog.py:285`)', '(`src/ragraf/catalog.py:287`)'),
])

# Признак в паре проверки: обработчик теперь сверяет, а не возвращает файлы.
src = REPO / "tools" / "check_line_refs.py"
text = src.read_text(encoding="utf-8")
old_marker = 'marker="atexit.register(_restore)"'
if old_marker in text:
    shutil.copy2(src, src.with_name(src.name + "." + STAMP))
    src.write_text(text.replace(old_marker, 'marker="atexit.register(_verify_live_untouched)"'),
                   encoding="utf-8", newline="\n")
    print("правлен: tools/check_line_refs.py (признак atexit)")
else:
    print("признак atexit уже обновлён")
