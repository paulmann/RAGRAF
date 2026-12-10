"""И33, этап 7: изоляция наборов и снимок живого состояния в раннере.

Каждая замена — с проверкой «ровно одно вхождение». Файлы копируются в
`.bak-20261030-stage7` перед записью.
"""
from __future__ import annotations

import shutil
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
HERE = Path(__file__).resolve().parent
STAMP = "bak-20261030-stage7"


def patch(rel: str, pairs: list[tuple[str, str]]) -> None:
    path = REPO / rel
    data = path.read_text(encoding="utf-8")
    before = data
    for old, new in pairs:
        count = data.count(old)
        if count != 1:
            raise SystemExit(f"{rel}: ожидалось 1 вхождение, найдено {count}:\n{old[:120]}")
        data = data.replace(old, new)
    if data == before:
        print(f"без изменений: {rel}")
        return
    shutil.copy2(path, path.with_name(path.name + "." + STAMP))
    path.write_text(data, encoding="utf-8", newline="\n")
    print(f"правлен: {rel} (резервная копия .{STAMP})")


# ---------------------------------------------------------------- test_ensure
patch("tests/test_ensure.py", [
    ("import shutil\nimport subprocess\n", "import os\nimport shutil\nimport subprocess\n"),
    (
        "from pathlib import Path\n\nREPO = Path(__file__).resolve().parents[1]\n",
        "from pathlib import Path\n\n"
        "# Состояние прогона — в своём каталоге: реестр разработок и настройки\n"
        "# пишутся туда, а не в живой `catalog/`. Измерено 30.10.2026: прежняя\n"
        "# редакция оставляла записи в живом реестре, и следующий прогон начинался\n"
        "# с изменённого состояния (этап 7). Переменная ставится ДО импорта модулей.\n"
        '_STATE = Path(tempfile.mkdtemp(prefix="ragraf-ensure-state-"))\n'
        'os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)\n\n'
        "REPO = Path(__file__).resolve().parents[1]\n"
        "\n"
        "#: Снимок живого состояния: проверка утверждает, что прогон его не тронул.\n"
        '_LIVE = REPO / "catalog"\n'
        '_LIVE_BEFORE = {name: (_LIVE / name).read_bytes()\n'
        '                for name in ("catalog.json", "settings.json", "registry_history.jsonl")\n'
        "                if (_LIVE / name).exists()}\n",
    ),
    (
        '    tmp = Path(tempfile.mkdtemp(prefix="ragraf_ensure_"))\n    created_category = None\n',
        '    tmp = Path(tempfile.mkdtemp(prefix="ragraf_ensure_"))\n'
        "    created_category = None\n"
        "    inside_home: Path | None = None\n",
    ),
    (
        '        inside_home = home / "_ragraf_ensure_probe"\n'
        "        inside_home.mkdir(exist_ok=True)\n",
        "        # Имя уникально для прогона. Прежняя редакция переиспользовала общий\n"
        "        # каталог `_ragraf_ensure_probe`, и остаток прошлого прогона давал\n"
        "        # `actual` вместо `created`: 12 из 17 проверок не запускались —\n"
        '        # «3 из 17» (воспроизведено 30.10.2026). Остатки снимаются явно\n'
        "        # и называются в выводе, а не убираются молча.\n"
        '        inside_home = home / f"_ragraf_ensure_probe_{os.getpid()}"\n'
        '        for stale in sorted(home.glob("_ragraf_ensure_probe*")):\n'
        "            if stale.name == inside_home.name or not stale.is_dir():\n"
        "                continue\n"
        "            shutil.rmtree(stale, ignore_errors=True)\n"
        "            if stale.exists():\n"
        '                print(f"  [ВНИМАНИЕ] остаток прошлого прогона не убран: {stale}")\n'
        "            else:\n"
        '                print(f"  убран остаток прошлого прогона: {stale.name}")\n'
        "        inside_home.mkdir(parents=True, exist_ok=True)\n",
    ),
    (
        '        for target_dir in (tmp, Path.home() / "_ragraf_ensure_probe"):\n',
        "        for target_dir in [d for d in (tmp, inside_home, _STATE) if d is not None]:\n",
    ),
    (
        '    print("\\n=== ИТОГ ===")\n',
        '    print("\\n=== 7. Живое состояние не изменилось ===")\n'
        "    for name, was in _LIVE_BEFORE.items():\n"
        '        now = (_LIVE / name).read_bytes() if (_LIVE / name).exists() else None\n'
        '        check(now == was, f"живой catalog/{name} не изменён прогоном",\n'
        '              "содержимое отличается от снимка до прогона")\n'
        "\n"
        '    print("\\n=== ИТОГ ===")\n',
    ),
])

# ------------------------------------------------------- test_doc_layer_archive
patch("tests/test_doc_layer_archive.py", [
    (
        "Песочница: глобальные настройки и реестр разработок на время прогона\n"
        "подменяются и восстанавливаются.\n",
        "Песочница: глобальные настройки и реестр разработок прогона живут в своём\n"
        "каталоге (`RAGRAF_CATALOG_DIR`), живой `catalog/` не меняется вовсе. Прежняя\n"
        "редакция правила живой файл и возвращала в него байты; при падении процесса\n"
        "след оставался (измерено 30.10.2026, этап 7).\n",
    ),
    (
        'REPO = pathlib.Path(__file__).resolve().parents[1]\nsys.path.insert(0, str(REPO / "src"))\n',
        'REPO = pathlib.Path(__file__).resolve().parents[1]\n'
        'sys.path.insert(0, str(REPO / "src"))\n'
        "\n"
        "#: Каталог состояния прогона: реестр и настройки пишутся сюда, живой\n"
        "#: `catalog/` не трогается (этап 7). Переменная ставится ДО импорта RAGRAF.\n"
        '_STATE = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-arch-state-"))\n'
        'os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)\n',
    ),
    (
        "def _restore() -> None:\n"
        '    _put_back(CATALOG, _CATALOG_BYTES, "реестр разработок")\n'
        '    _put_back(SETTINGS, _SETTINGS_BYTES, "глобальные настройки")\n',
        "def _verify_live_untouched() -> None:\n"
        '    """Проверить, что живое состояние не изменилось, а не «вернуть» его.\n'
        "\n"
        "    Прежняя редакция записывала живые файлы и возвращала в них байты через\n"
        "    atexit. Возврат — лечение последствия: при падении процесса след\n"
        "    оставался, а сам прогон менял состояние, на котором проверяет\n"
        "    (измерено 30.10.2026, этап 7). Теперь состояние прогона лежит в своём\n"
        "    каталоге, и здесь проверяется именно неизменность живых файлов.\n"
        '    """\n'
        '    for path, snapshot, what in ((CATALOG, _CATALOG_BYTES, "реестр разработок"),\n'
        '                                (SETTINGS, _SETTINGS_BYTES, "глобальные настройки")):\n'
        "        now = path.read_bytes() if path.exists() else None\n"
        "        if now != snapshot:\n"
        '            print(f"[ВНИМАНИЕ] {what} изменился за прогон: {path}", file=sys.stderr)\n',
    ),
    ("atexit.register(_restore)\n", "atexit.register(_verify_live_untouched)\n"),
])

# ------------------------------------------------------------------- раннер
patch("tools/check_all.py", [
    (
        "def run_one(name: str, timeout: int) -> dict:\n    started = time.perf_counter()\n    try:\n",
        "#: Файлы живого состояния, за которыми следит раннер: прогон проверок не\n"
        "#: должен менять состояние, на котором сам же и проверяет (этап 7).\n"
        'LIVE_STATE = ("settings.json", "catalog.json", "registry_history.jsonl",\n'
        '              "sources.json", "access_tokens.json")\n'
        "\n"
        "\n"
        "def live_state_digest() -> dict[str, str]:\n"
        '    """Контрольные суммы живого `catalog/`: снимок до и после каждого набора."""\n'
        "    import hashlib\n"
        "\n"
        '    base = ROOT / "catalog"\n'
        "    out: dict[str, str] = {}\n"
        "    for name in LIVE_STATE:\n"
        "        path = base / name\n"
        "        if path.exists():\n"
        "            out[name] = hashlib.sha256(path.read_bytes()).hexdigest()\n"
        "    return out\n"
        "\n"
        "\n"
        "def run_one(name: str, timeout: int) -> dict:\n"
        "    started = time.perf_counter()\n"
        "    live_before = live_state_digest()\n"
        "    try:\n",
    ),
    (
        "    seconds = time.perf_counter() - started\n    match = re.search(",
        "    seconds = time.perf_counter() - started\n"
        "    live_after = live_state_digest()\n"
        "    live_changed = sorted(key for key in set(live_before) | set(live_after)\n"
        "                          if live_before.get(key) != live_after.get(key))\n"
        "    match = re.search(",
    ),
    (
        '        "summary": tail[-1][:100] if tail else "",\n',
        '        "summary": tail[-1][:100] if tail else "",\n'
        '        "live_changed": live_changed,\n',
    ),
    (
        "        if result[\"exit\"] != 0:\n",
        "        if result.get(\"live_changed\"):\n"
        "            # Живое состояние изменилось за набор: это находка, а не мелочь —\n"
        "            # следующий прогон начнётся с другого состояния (этап 7).\n"
        '            print("      | живое состояние изменено: "\n'
        '                  + ", ".join(result["live_changed"]))\n'
        "        if result[\"exit\"] != 0:\n",
    ),
    (
        '    print("Строка для отчёта: "\n',
        "    writers = [r for r in results if r.get(\"live_changed\")]\n"
        "    if writers:\n"
        "        print(f\"ЖИВОЕ СОСТОЯНИЕ ИЗМЕНЕНО наборами ({len(writers)}): \"\n"
        "              + \"; \".join(f\"{r['name']} [{', '.join(r['live_changed'])}]\"\n"
        "                          for r in writers))\n"
        "    else:\n"
        '        print("живое состояние: ни один набор не изменил catalog/*")\n'
        '    print("Строка для отчёта: "\n',
    ),
    (
        "    return 0 if not bad else 1\n",
        "    return 0 if not bad and not writers else 1\n",
    ),
])

# ------------------------------------------------------------------ новый набор
new_test = HERE / "test_state_isolation.py"
target = REPO / "tests" / "test_state_isolation.py"
text = new_test.read_text(encoding="utf-8")
if target.exists() and target.read_text(encoding="utf-8") == text:
    print(f"без изменений: {target}")
else:
    if target.exists():
        shutil.copy2(target, target.with_name(target.name + "." + STAMP))
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"записан: {target}")
