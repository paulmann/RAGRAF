"""И33: три точечные правки после второго прогона."""
from __future__ import annotations

import shutil
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
STAMP = "bak-20261030-stage7-run3"


def patch(rel: str, pairs: list[tuple[str, str]]) -> None:
    path = REPO / rel
    data = path.read_text(encoding="utf-8")
    before = data
    for old, new in pairs:
        count = data.count(old)
        if count != 1:
            raise SystemExit(f"{rel}: ожидалось 1 вхождение, найдено {count}:\n{old[:140]}")
        data = data.replace(old, new)
    if data == before:
        print(f"без изменений: {rel}")
        return
    shutil.copy2(path, path.with_name(path.name + "." + STAMP))
    path.write_text(data, encoding="utf-8", newline="\n")
    print(f"правлен: {rel}")


# 1. Набор MCP передавал дочернему серверу УРЕЗАННОЕ окружение — без переменной
#    состояния, поэтому сервер писал в живой `catalog/` (нашёл второй прогон).
patch("tests/test_mcp_compat.py", [
    ('    "PROGRAMFILES",\n)',
     '    "PROGRAMFILES",\n'
     "    # Состояние RAGRAF. Набор SDK этих имён не наследует, а без них дочерний\n"
     "    # сервер писал бы в живой `catalog/` (замер 30.10.2026, этап 7).\n"
     '    "RAGRAF_CATALOG_DIR",\n'
     '    "RAGRAF_SETTINGS_PATH",\n'
     ")"),
])

# 2. Раннер: дать наборам, завершившим процесс, дописать за собой, и только потом
#    снимать снимок — иначе запись дочернего сервера приписывается следующему набору.
patch("tools/check_all.py", [
    ("    seconds = time.perf_counter() - started\n    live_after = live_state_digest()\n",
     "    seconds = time.perf_counter() - started\n"
     "    # Пауза перед снимком: дочерний сервер набора может дописать состояние\n"
     "    # через секунду после выхода процесса, и без паузы запись приписывалась\n"
     "    # СЛЕДУЮЩЕМУ набору (замер 30.10.2026, второй прогон).\n"
     "    time.sleep(2.0)\n"
     "    live_after = live_state_digest()\n"),
])

# 3. Замер умолчания возможен только когда переменная не задана: под изоляцией
#    раннера умолчанием становится отведённый каталог, и проверка была неверной.
patch("tests/test_state_isolation.py", [
    ('        check(default_dir == REPO / "catalog",\n'
     '              "умолчание — каталог установки", str(default_dir))',
     '        if os.environ.get("RAGRAF_CATALOG_DIR"):\n'
     '            # Набор запущен под изоляцией раннера: умолчание здесь — отведённый\n'
     '            # каталог, и проверять «каталог установки» бессмысленно. Об этом\n'
     '            # говорится явно, чтобы пропуск не выглядел тишиной.\n'
     '            print("  [--] умолчание не проверяется: задан RAGRAF_CATALOG_DIR")\n'
     "        else:\n"
     '            check(default_dir == REPO / "catalog",\n'
     '                  "умолчание — каталог установки", str(default_dir))'),
])
