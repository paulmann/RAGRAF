"""Обёртка CLI-плагина RAGRAF для Claude Code.

Зачем обёртка, а не прямой путь к RAGRAF. Плагин ставится в каталог клиента
(`~/.claude/plugins/...`), а сам RAGRAF живёт в рабочей копии (`RAGRAF_HOME`
или известное место) либо установлен пакетом. Обёртка находит установку,
выбирает интерпретатор с зависимостями и передаёт аргументы CLI.

Использование:

    ragraf.py where                    # что найдено (JSON)
    ragraf.py hook <стадия>            # хук клиента (JSON на stdin)
    ragraf.py <аргументы CLI>          # catalog, ensure, -p ... query ...

Вызовы CLI помечаются агентом `claude-code` (RAGRAF_AGENT/RAGRAF_AGENT_KIND),
если вызывающий не назвался сам. Хук идёт в единственную реализацию стадий
`tools/harness_gate.py` с признаком канала `RAGRAF_GATE_CHANNEL=cli`, чтобы
подсказки сеанса говорили о CLI, а не о MCP-сервере.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

#: Известные места рабочей копии. Порядок: сначала машинный каталог проекта,
#: затем домашние варианты, затем системные — от самого вероятного к редкому.
KNOWN_HOMES = (
    Path(r"C:\AutoClaw\RAGRAF"),
    Path.home() / "RAGRAF",
    Path.home() / "src" / "RAGRAF",
    Path("/opt/ragraf"),
    Path("/usr/local/share/ragraf"),
)

CHANNEL = "cli"


def _is_checkout(path: Path | None) -> bool:
    """Похож ли каталог на рабочую копию: есть CLI-обёртка и пакет исходников."""
    if not path:
        return False
    return ((path / "tools" / "ragraf.py").is_file()
            and (path / "src" / "ragraf" / "__init__.py").is_file())


def _package_available() -> dict | None:
    """Установленный пакет: путь к нему и версия (для отчёта)."""
    try:
        import ragraf  # noqa: PLC0415 — импорт нужен только здесь
    except Exception:  # noqa: BLE001 — отсутствие пакета не ошибка, а факт
        return None
    return {"root": str(Path(ragraf.__file__).resolve().parent),
            "version": str(getattr(ragraf, "__version__", ""))}


def locate() -> dict:
    """Что найдено: рабочая копия, пакет либо ничего."""
    env_home = os.environ.get("RAGRAF_HOME")
    if env_home:
        candidate = Path(env_home).expanduser()
        if _is_checkout(candidate):
            return {"mode": "checkout", "root": str(candidate),
                    "why": "RAGRAF_HOME"}
        # Явное указание сильнее догадок: если оно неверно, честнее сказать
        # об этом, чем молча взять другое место.
        return {"mode": "none", "root": "",
                "why": f"RAGRAF_HOME={env_home} не похож на RAGRAF"}
    for candidate in KNOWN_HOMES:
        if _is_checkout(candidate):
            return {"mode": "checkout", "root": str(candidate),
                    "why": f"известное место {candidate}"}
    package = _package_available()
    if package:
        return {"mode": "package", "root": package["root"], "why": "пакет ragraf",
                "version": package["version"]}
    return {"mode": "none", "root": "",
            "why": "ни RAGRAF_HOME, ни известных мест, ни пакета ragraf"}


def pick_python(root: str) -> str:
    """Интерпретатор для RAGRAF: явный выбор, .venv рабочей копии, затем свой.

    Клиент запускает обёртку тем `python`, который нашёлся в PATH, и это может
    быть чужой интерпретатор без зависимостей RAGRAF (`fastembed`,
    `tree_sitter`, `sqlite_vec`). Поэтому первым берётся `.venv` рабочей копии.
    """
    forced = os.environ.get("RAGRAF_PYTHON")
    if forced and Path(forced).exists():
        return forced
    if root:
        base = Path(root) / ".venv"
        for candidate in (base / "Scripts" / "python.exe", base / "bin" / "python"):
            if candidate.exists():
                return str(candidate)
    return sys.executable


def _run(argv: list[str], env_extra: dict | None = None) -> int:
    """Запустить дочерний процесс, наследуя stdio."""
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    try:
        return subprocess.call(argv, env=env)
    except Exception as exc:  # noqa: BLE001 — отказ должен быть назван
        sys.stderr.write(f"[RAGRAF] запуск не удался: {type(exc).__name__}: {exc}\n")
        return 3


def run_cli(found: dict, rest: list[str]) -> int:
    """Передать аргументы в CLI RAGRAF с атрибуцией агента claude-code."""
    python = pick_python(found.get("root") or "")
    env_extra = {
        "RAGRAF_AGENT": os.environ.get("RAGRAF_AGENT") or "claude-code",
        "RAGRAF_AGENT_KIND": os.environ.get("RAGRAF_AGENT_KIND") or "external",
    }
    if found["mode"] == "checkout":
        cli = str(Path(found["root"]) / "tools" / "ragraf.py")
        return _run([python, cli, *rest], env_extra)
    if found["mode"] == "package":
        return _run([python, "-m", "ragraf.cli", *rest], env_extra)
    sys.stderr.write("[RAGRAF] CLI не запущен: " + found["why"]
                     + ". Установите RAGRAF (`pip install ragraf`) или укажите "
                       "RAGRAF_HOME на рабочую копию.\n")
    return 3


def run_hook(found: dict, rest: list[str]) -> int:
    """Стадия хука через tools/harness_gate.py (только рабочая копия).

    В пакетной установке этого файла нет; хук не подменяется суррогатом:
    завершается кодом 0 и пишет в stderr, чего не хватает, — сеанс не ломан.
    """
    if found["mode"] == "checkout":
        gate = str(Path(found["root"]) / "tools" / "harness_gate.py")
        python = pick_python(found["root"])
        return _run([python, gate, *(rest or ["pre-tool"])],
                    {"RAGRAF_GATE_CHANNEL": CHANNEL})
    sys.stderr.write("[RAGRAF] хук пропущен: " + found["why"]
                     + ". Стадии хука есть только в рабочей копии RAGRAF; "
                       "CLI, навык и команды при этом работают.\n")
    return 0


def main(argv: list[str]) -> int:
    args = argv[1:]
    command = (args[0].strip().lower() if args else "")
    found = locate()
    if command == "where":
        report = dict(found)
        if found["mode"] != "none":
            report["python"] = pick_python(found.get("root") or "")
        sys.stdout.write(json.dumps(report, ensure_ascii=False) + "\n")
        return 0 if found["mode"] != "none" else 1
    if command == "hook":
        return run_hook(found, args[1:])
    return run_cli(found, args)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
