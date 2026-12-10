"""И33: раннер отводит каждому набору свой каталог состояния."""
from __future__ import annotations

import shutil
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
STAMP = "bak-20261030-stage7-runner"
path = REPO / "tools" / "check_all.py"
data = path.read_text(encoding="utf-8")
before = data

OLD_HEAD = '''def run_one(name: str, timeout: int) -> dict:
    started = time.perf_counter()
    live_before = live_state_digest()
    try:
        proc = subprocess.run([PYTHON, str(ROOT / "tests" / name)], cwd=str(ROOT),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout)
'''
NEW_HEAD = '''def suite_state_dir(name: str) -> Path:
    """Каталог состояния ОДНОГО набора: копия реестра, а не живой файл.

    Замер 30.10.2026: одиннадцать наборов из пятидесяти четырёх писали в живой
    `catalog/` — через CLI, MCP-сервер и админ-панель, которые наследуют
    окружение процесса. Поэтому раннер даёт каждому набору свой каталог
    состояния: содержимое живого реестра копируется туда (набор видит те же
    разработки), а записи уходят в копию и убираются вместе с ней.
    """
    import tempfile

    base = Path(tempfile.mkdtemp(prefix=f"ragraf-state-{name.replace('.py', '')}-"))
    live = ROOT / "catalog"
    for fname in LIVE_STATE:
        source = live / fname
        if source.exists():
            try:
                shutil.copy2(source, base / fname)
            except OSError:
                pass
    return base


def run_one(name: str, timeout: int) -> dict:
    started = time.perf_counter()
    live_before = live_state_digest()
    state_dir = suite_state_dir(name)
    env = dict(os.environ, RAGRAF_CATALOG_DIR=str(state_dir))
    try:
        proc = subprocess.run([PYTHON, str(ROOT / "tests" / name)], cwd=str(ROOT),
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, env=env)
'''

OLD_TAIL = '''    seconds = time.perf_counter() - started
    live_after = live_state_digest()
'''
NEW_TAIL = '''    seconds = time.perf_counter() - started
    live_after = live_state_digest()
    shutil.rmtree(state_dir, ignore_errors=True)
    state_left = state_dir.exists()
'''

OLD_RET = '''        "live_changed": live_changed,
'''
NEW_RET = '''        "live_changed": live_changed,
        "state_left": state_left,
'''

for old, new in ((OLD_HEAD, NEW_HEAD), (OLD_TAIL, NEW_TAIL), (OLD_RET, NEW_RET)):
    count = data.count(old)
    if count != 1:
        raise SystemExit(f"ожидалось 1 вхождение, найдено {count}:\n{old[:120]}")
    data = data.replace(old, new)

# В итогах называть и неубранные каталоги состояния.
OLD_SUM = """    writers = [r for r in results if r.get("live_changed")]
"""
NEW_SUM = """    stale_states = [r["name"] for r in results if r.get("state_left")]
    if stale_states:
        print(f"каталоги состояния не убраны ({len(stale_states)}): "
              + ", ".join(stale_states))
    writers = [r for r in results if r.get("live_changed")]
"""
if data.count(OLD_SUM) != 1:
    raise SystemExit("блок итогов не найден")
data = data.replace(OLD_SUM, NEW_SUM)

shutil.copy2(path, path.with_name(path.name + "." + STAMP))
path.write_text(data, encoding="utf-8", newline="\n")
print("правлен: tools/check_all.py (изоляция состояния набора)")
