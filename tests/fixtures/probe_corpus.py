"""Помощник пробных проверок: маленький корпус и вызов CLI.

ПОЧЕМУ ОТДЕЛЬНЫМ ФАЙЛОМ И ПОЧЕМУ В `fixtures`. Проверки RAGRAF — самостоятельные
скрипты в `tests/*.py`, и раннер (`tools/check_all.py`) считает КАЖДЫЙ `.py`
в корне `tests/` проверкой, требуя для него группу. Помощник проверкой не
является, поэтому живёт в `tests/fixtures/` — там его раннер не ищет.

ИЗОЛЯЦИЯ. Реестр разработок и каталог конфигураций уводятся в песочницу
переменными `RAGRAF_CATALOG_DIR` и `RAGRAF_CONFIG_DIR` — их обязан выставить
ПРОВЕРЯЮЩИЙ ФАЙЛ ДО импорта модулей RAGRAF. Иначе прогон добавит корпус в живой
реестр, и следующий запуск начнётся с изменённого состояния (этап 7).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CLI = REPO / "tools" / "ragraf.py"

MARKERS = ".gitignore"


def make_project(tmp: Path, files: dict[str, str], name: str = "proj") -> Path:
    """Создать каталог проекта с файлами (пути через `/`) и маркером проекта."""
    root = Path(tmp) / name
    root.mkdir(parents=True, exist_ok=True)
    (root / MARKERS).write_text("probe\n", encoding="utf-8")
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
    return root


def index_project(root: Path, *, joern: bool | None = None) -> tuple[str, object]:
    """Завести корпус и построить индекс. Возвращает (путь конфига, отчёт).

    `joern=False` выключает граф свойств кода ДО индексации: наборы, которые
    проверяют поведение БЕЗ CPG, иначе зависели бы от машины — на машине с
    установленным Joern такой набор строил CPG и падал на ожидании
    `proven=false` (замер 03.12.2026: `test_callers_proven`, 3 свойства).

    Порядок из трёх шагов именно такой: конфигурацию корпуса пишет `ensure`,
    поэтому сначала создание без индексации, потом правка поля, потом сборка.
    """
    from ragraf import ensure as ensure_mod

    if joern is not None:
        # Двухшаговый путь только там, где надо вмешаться в конфигурацию ДО сборки.
        outcome = ensure_mod.ensure(Path(root), create=True, index=False)
        config = str(getattr(outcome, "config", "") or "")
        if joern is False and config:
            path = Path(config)
            text = path.read_text(encoding="utf-8")
            if "joern_enabled" in text:
                text = text.replace("joern_enabled: true", "joern_enabled: false")
            elif "index:" in text:
                text = text.replace("index:", "index:\n  joern_enabled: false", 1)
            else:
                text += "\nindex:\n  joern_enabled: false\n"
            path.write_text(text, encoding="utf-8", newline="\n")
        if config:
            # Сборка — явным `index`: `ensure` с уже заведённым корпусом отвечает
            # «actual» и не отличает «индекса ещё нет» от «индекс актуален»
            # (проверено 03.12.2026: корпус оставался пустым, запросы давали код 3).
            run_cli(["-p", config, "index"])
            outcome = ensure_mod.ensure(Path(root), create=False, index=False)
        return config, outcome

    outcome = ensure_mod.ensure(Path(root), create=True, index=True)
    return str(getattr(outcome, "config", "") or ""), outcome


def run_cli(args: list[str], *, timeout: int = 300) -> subprocess.CompletedProcess:
    """Вызов CLI тем же интерпретатором, что и проверка."""
    env = dict(os.environ)
    env.setdefault("RAGRAF_AGENT", "probe")
    env.setdefault("RAGRAF_AGENT_KIND", "internal")
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, cwd=str(REPO), env=env,
    )


def run_json(args: list[str], *, timeout: int = 300) -> dict:
    """Вызов CLI с `--json` (глобальный флаг идёт ПЕРЕД подкомандой)."""
    done = run_cli(["--json", *args], timeout=timeout)
    try:
        return json.loads(done.stdout or "{}")
    except ValueError:
        return {"_stdout": done.stdout, "_stderr": done.stderr, "_code": done.returncode}


def counter() -> tuple:
    """Счётчик проверок вида [PASS, FAIL] с функцией `check`."""
    state = {"pass": 0, "fail": 0}

    def check(condition: bool, title: str, detail: str = "") -> None:
        if condition:
            state["pass"] += 1
            print(f"  [OK ] {title}")
        else:
            state["fail"] += 1
            print(f"  [FAIL] {title}" + (f"\n      {detail}" if detail else ""))

    return state, check


def finish(state: dict) -> int:
    print()
    print(f"итог: пройдено {state['pass']}, провалено {state['fail']}")
    return 0 if state["fail"] == 0 else 1
