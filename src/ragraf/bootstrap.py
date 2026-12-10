"""Запуск из исходников: хватает ли зависимостей и каким интерпретатором работать.

Зачем этот модуль
    Пакет можно запустить, не устанавливая его: `python tools/ragraf.py ...`,
    `python tools/ragraf-admin.py`, `python -m ragraf.cli`. Тогда всё зависит от
    того, ЧЕМ запустили. Если у интерпретатора нет PyYAML, `config.load` бросает
    `ConfigError` на КАЖДОМ корпусе, а панель показывает только имя класса
    исключения — «проверить не удалось: ConfigError» без причины.

Измерено 11.12.2026
    Панель, запущенная `C:\\Program Files\\Python314\\python.exe` (полная сборка
    Python 3.14.7 без зависимостей проекта), показала «проверить не удалось:
    ConfigError» у 62 разработок из 70. Те же конфиги через CLI грузились:
    причина не в корпусах, а в интерпретаторе.

Почему требуется ровно PyYAML
    Остальные зависимости деградируют честно и названы в ответе: без tree-sitter
    нет разбора, без sqlite-vec нет вектора, без fastembed нет модели, без
    PyNaCl — `crypto_missing`. Без PyYAML не читается ни один конфигурационный
    файл корпуса, то есть не работает НИЧЕГО, и деградировать некуда. Поэтому
    гейт стоит по нему одному: список `REQUIRED` — это «без чего нельзя»,
    а не «что нужно для полной функциональности».

Что делает `ensure_runtime()`
    Точки входа (CLI, MCP-сервер, панель) зовут её первой строкой. Если
    зависимостей хватает — это стоит одну проверку `find_spec`. Если нет —
    процесс ПЕРЕЗАПУСКАЕТСЯ интерпретатором, у которого они есть: `.venv`
    рабочей копии, окружение установки `~/.ragraf/venv` или явно названный
    `RAGRAF_PYTHON`. Перезапуск безопасен: `os.execv` заменяет образ процесса и
    сохраняет открытые файлы, поэтому stdio-канал MCP-сервера не рвётся, а
    панель не теряет порт. Когда перезапускаться некуда — печатается причина и
    точная команда установки, код выхода 3 (`EXIT_UNAVAILABLE` в CLI).

    Перезапуск делается один раз: переменная `RAGRAF_BOOTSTRAP_REEXEC` не даёт
    зациклиться, если «правильный» интерпретатор сам окажется без зависимостей.
    Отключить сторож целиком можно переменной `RAGRAF_NO_BOOTSTRAP=1` — это
    нужно проверкам, которые изучают отказ, а не чинят его.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

# Код выхода: «сейчас выполнить нельзя» (тот же смысл, что у EXIT_UNAVAILABLE в
# cli.py). Отдельная константа, потому что модуль обязан работать без импорта
# пакета: его зовут ДО того, как станет ясно, что пакет вообще работоспособен.
EXIT_UNAVAILABLE = 3

DISABLE_ENV = "RAGRAF_NO_BOOTSTRAP"
REEXEC_ENV = "RAGRAF_BOOTSTRAP_REEXEC"
PYTHON_ENV = "RAGRAF_PYTHON"

# (имя модуля, имя пакета для человека). Список короткий намеренно: см. докстроку.
REQUIRED: tuple[tuple[str, str], ...] = (("yaml", "PyYAML"),)

# Предел на пробный запуск интерпретатора: локальный python отвечает мгновенно,
# а зависший (сетевой каталог, антивирус) не должен подвешивать точку входа.
PROBE_TIMEOUT_SEC = 30.0

# Результат проверки запоминается: CLI зовёт main() один раз за процесс, но
# тесты и вложенные вызовы могут звать чаще.
_checked = False
_ready = False
_stderr_ready = False


def repo_root() -> Path | None:
    """Корень рабочей копии — если это ДЕЙСТВИТЕЛЬНО копия, а не установка.

    `None` важен: у установленного пакета (site-packages) рядом нет ни
    `requirements.txt`, ни `.venv`, и предлагать их было бы ложью. Признак
    копии — `pyproject.toml` и `src/ragraf` рядом с пакетом.
    """
    root = Path(__file__).resolve().parents[2]
    try:
        if (root / "pyproject.toml").is_file() and (root / "src" / "ragraf").is_dir():
            return root
    except OSError:
        return None
    return None


def missing_required(required: tuple[tuple[str, str], ...] = REQUIRED) -> list[str]:
    """Пакеты из `required`, которых нет у ТЕКУЩЕГО интерпретатора."""
    missing: list[str] = []
    for module, _package in required:
        try:
            found = importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            # Сломанный или частично установленный пакет: для нас это «нет».
            found = False
        if not found:
            missing.append(module)
    return missing


def required_names(missing: list[str]) -> str:
    """Имена для человека: `yaml` → `PyYAML`."""
    by_module = {module: package for module, package in REQUIRED}
    return ", ".join(by_module.get(name, name) for name in missing)


def _venv_python(base: Path) -> Path:
    if os.name == "nt":
        return base / "Scripts" / "python.exe"
    return base / "bin" / "python"


def known_interpreter() -> Path | None:
    """Интерпретатор из маркера `.interpreter` — тот, которым RAGRAF УЖЕ работал.

    Маркер пишет сам продукт после успешного выполнения (`cli._remember_interpreter`):
    это свидетельство, а не след последней попытки. Поэтому он сильнее выбора
    «первый venv, который нашли»: неизвестно, доведён ли тот venv до состояния
    «зависимости стоят».
    """
    marker_root = repo_root()
    if marker_root is None:
        return None
    marker = marker_root / ".interpreter"
    try:
        if not marker.is_file():
            return None
        value = marker.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not value:
        return None
    path = Path(value)
    try:
        return path if path.is_file() else None
    except OSError:
        return None


def candidate_interpreters() -> list[Path]:
    """Интерпретаторы, которыми можно перезапуститься, в порядке доверия.

    Порядок: явное указание (`RAGRAF_PYTHON`) → маркер `.interpreter` → `.venv`
    рабочей копии → окружение установки `~/.ragraf/venv`. Интерпретатор из PATH
    сюда НЕ входит: мы уже запущены им, и перезапуск в него же ничего не изменит.
    """
    out: list[Path] = []
    explicit = str(os.environ.get(PYTHON_ENV) or "").strip()
    if explicit:
        out.append(Path(explicit))
    known = known_interpreter()
    if known is not None:
        out.append(known)
    root = repo_root()
    if root is not None:
        out.append(_venv_python(root / ".venv"))
    home = Path(os.environ.get("RAGRAF_HOME") or (Path.home() / ".ragraf"))
    out.append(_venv_python(home / "venv"))
    return out


def _probe_env() -> dict[str, str]:
    env = dict(os.environ)
    # Пробный запуск не должен сам пытаться перезапуститься.
    env[REEXEC_ENV] = "1"
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


def interpreter_has(exe: Path, required: tuple[tuple[str, str], ...] = REQUIRED) -> bool:
    """Есть ли у интерпретатора `exe` все модули из `required`.

    Проверка идёт отдельным процессом: чужой интерпретатор нельзя проверить
    изнутри текущего, а `import` в текущем процессе подмешал бы свои пути.
    """
    modules = [module for module, _package in required]
    code = (
        "import importlib.util, sys\n"
        f"modules = {modules!r}\n"
        "missing = [m for m in modules if importlib.util.find_spec(m) is None]\n"
        "sys.exit(0 if not missing else 3)\n"
    )
    try:
        proc = subprocess.run(
            [str(exe), "-c", code],
            capture_output=True, text=True, timeout=PROBE_TIMEOUT_SEC,
            env=_probe_env(),
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def reexec_argv(exe: Path) -> list[str]:
    """Командная строка перезапуска: тот же вызов, другой интерпретатор.

    `sys.orig_argv` сохраняет исходную форму запуска (`-m ragraf.cli`,
    `tools/ragraf.py`, консольная команда), поэтому замена первого элемента
    воспроизводит вызов один в один. Склейка `sys.argv` вручную потеряла бы
    `-m` и превратила бы модуль в файл.
    """
    argv = list(getattr(sys, "orig_argv", []) or [])
    if not argv:
        argv = [sys.executable, *sys.argv]
    argv[0] = str(exe)
    return argv


def _same_interpreter(left: Path, right: str) -> bool:
    try:
        return left.resolve() == Path(right).resolve()
    except OSError:
        return False


def _line(text: str) -> None:
    # Диагностика идёт в stderr: у MCP-сервера stdout занят протоколом, и любая
    # строка там ломает поток. Кодировка ставится здесь же: сторож работает ДО
    # `force_utf8_stdio`/`console_utf8` точек входа, и на консоли cp437 русский
    # текст упал бы с UnicodeEncodeError вместо объяснения.
    _utf8_stderr()
    print(text, file=sys.stderr, flush=True)


def _utf8_stderr() -> None:
    """Перевести stderr в UTF-8 один раз за процесс, если он это умеет."""
    global _stderr_ready
    if _stderr_ready:
        return
    _stderr_ready = True
    reconfigure = getattr(sys.stderr, "reconfigure", None)
    if reconfigure is None:
        return
    try:
        reconfigure(encoding="utf-8", errors="replace")
    except (ValueError, OSError):
        # Перенаправленный в объект без reconfigure поток — не ошибка.
        pass


def refusal_message(prog: str, missing: list[str], candidates: list[tuple[Path, bool]]) -> str:
    """Текст отказа: причина, что делать и чем именно это сделать.

    Сообщение называет ТРИ вещи, которых не хватало в исходной ошибке: какой
    интерпретатор виноват, чего именно в нём нет и какую команду выполнить.
    """
    root = repo_root()
    requirements = (f'"{root / "requirements.txt"}"' if root is not None
                    else "ragraf[secrets]")
    lines = [
        f"{prog}: интерпретатор не готов к работе",
        f"  интерпретатор: {sys.executable}",
        f"  python:        {sys.version.split()[0]}",
        f"  не хватает:    {required_names(missing)}",
        "",
    ]
    if sys.version_info < (3, 13):
        lines += [f"  нужен Python 3.13 или новее (в pyproject.toml requires-python >=3.13)", ""]
    lines += [
        "Без этого модуля не читается ни один конфигурационный файл корпуса:",
        "каждая операция вернула бы ConfigError без причины.",
        "",
        "Поставить зависимости в этот интерпретатор:",
        f'  "{sys.executable}" -m pip install -r {requirements}',
        "или запускать интерпретатором, у которого они уже есть:",
        *([f'  "{_venv_python(root / ".venv")}" (рабочая копия)'] if root is not None else []),
        f'  "{_venv_python(Path.home() / ".ragraf" / "venv")}" (окружение установки)',
        f"  переменная {PYTHON_ENV}=<путь к python> называет интерпретатор явно",
    ]
    known = [(path, ok) for path, ok in candidates if ok]
    rejected = [path for path, ok in candidates if not ok]
    if known:
        lines += ["", "Интерпретаторы с зависимостями есть — запустите ими:",
                  *[f"  {path}" for path, _ in known]]
    elif rejected:
        lines += [
            "",
            "Найденные окружения тоже без зависимостей:",
            *[f"  {path}" for path in rejected],
        ]
    lines += ["", f"Отключить проверку целиком: {DISABLE_ENV}=1 (диагностика, не работа)."]
    return "\n".join(lines)


def ensure_runtime(prog: str = "ragraf", argv: list[str] | None = None) -> None:
    """Гарантировать, что точка входа работает интерпретатором с зависимостями.

    Вызывается первой строкой `main()` — до разбора аргументов и до чтения
    конфигурации. Либо возвращает управление (всё в порядке), либо перезапускает
    процесс, либо завершает его кодом 3 с названной причиной.
    """
    global _checked, _ready

    if _checked:
        if _ready:
            return
        # Повторный вызов после отказа в одном процессе: отказ уже напечатан,
        # второй раз шуметь не нужно.
        raise SystemExit(EXIT_UNAVAILABLE)

    _checked = True

    request = list(sys.argv[1:] if argv is None else argv)
    # Справка и версия конфигурацию не читают: пусть печатаются даже «не тем»
    # интерпретатором — иначе установщик и человек теряют единственный способ
    # узнать версию.
    if any(arg in ("-h", "--help", "--version") for arg in request):
        _ready = True
        return

    if os.environ.get(DISABLE_ENV):
        _ready = True
        return

    missing = missing_required()
    if not missing and sys.version_info >= (3, 13):
        _ready = True
        return

    candidates = candidate_interpreters()
    probe: list[tuple[Path, bool]] = []
    reexec_allowed = not os.environ.get(REEXEC_ENV)
    for exe in candidates:
        try:
            exists = exe.is_file()
        except OSError:
            exists = False
        if not exists or _same_interpreter(exe, sys.executable):
            continue
        ok = interpreter_has(exe)
        probe.append((exe, ok))
        if ok and reexec_allowed:
            _line(f"{prog}: у интерпретатора {sys.executable} нет "
                  f"{required_names(missing) or 'подходящей версии Python'} — "
                  f"перезапуск через {exe}")
            os.execv(str(exe), reexec_argv(exe))

    _line(refusal_message(prog, missing or ["python"], probe))
    _ready = False
    raise SystemExit(EXIT_UNAVAILABLE)
