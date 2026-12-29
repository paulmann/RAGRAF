#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ragraf-review — конвейер проверки кода RAGRAF (по образцу csharp-code-review).

Порядок шагов (менять нельзя):
  1. Среда и рабочая копия: интерпретатор, инструменты, копия дерева во временный каталог
  2. Синтаксис: compile() каждого целевого .py без исполнения — гейт по ошибкам
  3. Автофиксы ruff (safe fixes; опасные правила исключены) + повторный синтаксис-гейт
  4. Безопасность — bandit
  5. Надёжность — pylint (конвенции проекта измеряются, а не предполагаются)
  6. Типы — mypy
  7. Форматирование — ruff format (последним: иначе автофиксы заставят форматировать заново)
  8. Гейты проекта RAGRAF — гигиена текста, ссылки «файл:строка», поверхность, доктрина
  9. Тесты — --test-cmd или tools/check_all.py --group core

Режим по умолчанию — КОПИЯ: проект-оригинал не изменяется, автофиксы применяются в
копии, разница пишется в auto-fixes.patch. --in-place работает в самом проекте
(только по явной просьбе!). --no-autofix — только отчёт, без правок даже в копии.

Гейты проекта и тесты выполняются на ИСХОДНОМ дереве (только чтение): они проверяют
состояние проекта как есть, а патч автофиксов — предложение, а не применённое
изменение. Причина измерена: в копии нет `.work` (1,6 ГБ фикстур) и `.ragraf`
(индекс), и часть наборов check_all падает не по делу (test_ab_metrics, test_cli_agent_env).

Коды возврата:
  0 — конвейер пройден (замечания линтеров — в отчёте; гейты без ошибок, тесты прошли);
  1 — жёсткий провал: синтаксис, гейт проекта, тесты; либо --strict и есть новые находки;
  2 — ошибка запуска/окружения (аргументы, нет интерпретатора/инструмента).

Примеры:
  python ragraf-review.py C:/AutoClaw/RAGRAF
  python ragraf-review.py C:/AutoClaw/RAGRAF --paths src/ragraf/cli.py --fast
  python ragraf-review.py C:/AutoClaw/RAGRAF --in-place --out C:/temp/rr   (только по просьбе!)
  python ragraf-review.py --selftest
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1
SKILL_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = SKILL_ROOT / "assets" / "configs"
BASELINE_DIR = SKILL_ROOT / "baselines"

# Правила ruff, которые НЕ применяются автофиксом (остаются в отчёте).
# F401 (неиспользуемый импорт): автофикс удаляет импорт; в пакете с реэкспортом
# (`from package import Name` в другом модуле, dynamic/getattr, __all__ без
# перечисления) вызов перестанет работать, а тесты поймают это не всегда.
# Остальные безопасные автофиксы (UP009/UP012/UP037/I001 и т.п.) применяются.
DEFAULT_AUTOFIX_EXCLUDED = ("F401",)

# Каталоги, которые не копируются в рабочую копию: состояние, кэши, стенды.
COPY_EXCLUDED_DIRS = {
    ".ragraf", ".staging", ".work", ".work-c0", ".tools", ".venv", "venv", "node_modules",
    ".zwork", ".dev_agent", ".agents", ".pytest_cache", ".ort_gpu_probe", ".media-api",
    ".multitool", ".office-verify", "data-gym-cache", "workspace", "__pycache__",
    ".mypy_cache", ".ruff_cache", ".git", ".blocked", "stage-docgraph",
}

LINT_EXCLUDED_DIRS = {
    "__pycache__", ".venv", "venv", "node_modules", ".git", ".ragraf", ".work", ".staging",
    ".zwork", ".mypy_cache", ".ruff_cache", ".pytest_cache", "build", "dist",
}

# Конвенции: пороги автоопределения (широкий except признаётся конвенцией, если
# он встречается не реже порога и не в одной-двух файлах). Замер 28.12.2026 на
# src/ragraf: ~700 широких except в большинстве файлов -> W0718/W0719 подавляются.
BROAD_EXCEPT_MIN_COUNT = 20
BROAD_EXCEPT_MIN_SHARE = 0.10
LINE_LONG_THRESHOLD = 100
LINE_LONG_MIN_SHARE = 0.20
CONVENTION_SAMPLE_LIMIT = 400

STEP_TITLES = {
    1: "Среда и рабочая копия",
    2: "Синтаксис (compile, без исполнения)",
    3: "Автофиксы ruff (safe, опасные исключены)",
    4: "Безопасность (bandit)",
    5: "Надёжность (pylint)",
    6: "Типы (mypy)",
    7: "Форматирование (ruff format, последним)",
    8: "Гейты проекта RAGRAF",
    9: "Тесты",
}


class StageError(Exception):
    """Ошибка запуска/окружения: отчёт не пишется, выход 2."""


# ------------------------------------------------------------------ utils

def _utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def first_line(text: str, limit: int = 300) -> str:
    for line in (text or "").splitlines():
        line = line.strip()
        if line:
            return line[:limit]
    return ""


def tail_lines(text: str, count: int) -> str:
    lines = [line for line in (text or "").splitlines() if line.strip()]
    return "\n".join(lines[-count:])


def fmt_sec(seconds: float) -> str:
    if seconds is None:
        return "-"
    if seconds < 60:
        return f"{seconds:.1f} с"
    return f"{int(seconds // 60)} мин {int(round(seconds % 60))} с"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def norm_message(text: object) -> str:
    return " ".join(str(text or "").split()).strip()


def rel_posix(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def norm_rel(file_value: object, root: Path) -> str:
    candidate = Path(str(file_value or ""))
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        return candidate.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return candidate.as_posix()


def base_env(extra: dict | None = None) -> dict:
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    if extra:
        env.update(extra)
    return env


def run_cmd(cmd, cwd: Path, timeout: int, extra_env: dict | None = None,
            shell: bool = False) -> dict:
    started = time.monotonic()
    shown = cmd if isinstance(cmd, str) else " ".join(str(part) for part in cmd)
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=base_env(extra_env),
            shell=shell,
        )
        return {
            "exit": proc.returncode,
            "stdout": proc.stdout or "",
            "stderr": proc.stderr or "",
            "seconds": round(time.monotonic() - started, 2),
            "timed_out": False,
            "command": shown,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "exit": 124,
            "stdout": _text(exc.stdout),
            "stderr": f"timeout after {timeout}s",
            "seconds": round(time.monotonic() - started, 2),
            "timed_out": True,
            "command": shown,
        }
    except OSError as exc:
        return {
            "exit": 127,
            "stdout": "",
            "stderr": str(exc),
            "seconds": round(time.monotonic() - started, 2),
            "timed_out": False,
            "command": shown,
        }


# ------------------------------------------------------------------ model

@dataclass
class Finding:
    stage: str
    code: str
    path: str
    line: int
    col: int
    severity: str       # error — жёсткий провал, warning — разбор, info — к сведению
    message: str
    group: str          # security | reliability | types | style | format | syntax | gates | tests
    new: bool = True

    def signature(self) -> str:
        raw = f"{self.stage}|{self.code}|{self.path}|{norm_message(self.message).lower()}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    def to_dict(self) -> dict:
        return {
            "stage": self.stage,
            "code": self.code,
            "path": self.path,
            "line": self.line,
            "col": self.col,
            "severity": self.severity,
            "group": self.group,
            "message": self.message,
            "signature": self.signature(),
            "new": self.new,
        }


@dataclass
class Options:
    target: str = "."
    paths: list = field(default_factory=list)
    out: str | None = None
    in_place: bool = False
    keep_copy: bool = False
    no_autofix: bool = False
    exclude_rules: list | None = None
    suppress: list = field(default_factory=list)
    no_detect_style: bool = False
    python: str | None = None
    tests: str = "auto"          # auto | core | none
    test_cmd: str | None = None
    skip_tests: bool = False
    gates: str = "auto"          # auto | fast | none
    format_scope: str = "auto"   # auto | changed | all | none
    baseline: str | None = None
    no_baseline: bool = False
    save_baseline: str | None = None
    timeout_min: int = 45
    strict: bool = False
    json: bool = False
    fast: bool = False
    selftest: bool = False
    version: bool = False
    help: bool = False


@dataclass
class Context:
    opts: Options
    root: Path
    work: Path
    snapshot: Path | None
    out: Path
    scratch: Path
    py: Path
    py_version: str
    tools: dict
    scope_rel: list             # относительные пути (posix) внутри root, переданные инструментам
    explicit_scope: bool
    scope_py: list              # абсолютные пути целевых .py в root
    work_scope_py: list         # те же файлы в рабочей копии
    timeout: int
    steps: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    suppressed_auto: list = field(default_factory=list)
    suppressed_explicit: list = field(default_factory=list)
    conventions: dict = field(default_factory=dict)
    autofix: dict | None = None
    formatting: dict | None = None
    gates: dict | None = None
    tests: dict | None = None
    baseline_info: dict = field(default_factory=dict)
    changed_files: list = field(default_factory=list)
    artifacts: dict = field(default_factory=dict)

    def add_step(self, number: int, title: str, command: str, res: dict | None,
                 status: str, note: str = "") -> None:
        self.steps.append({
            "id": number,
            "title": title,
            "command": command,
            "exitCode": res.get("exit") if res else None,
            "seconds": round(float(res.get("seconds", 0.0)), 1) if res else 0.0,
            "status": status,
            "note": note,
        })


# ------------------------------------------------------------------ environment

REQUIRED_TOOLS = ("ruff", "bandit", "pylint", "mypy")


def _missing_tools(py: Path, cwd: Path) -> list:
    return [module for module in REQUIRED_TOOLS if tool_version(py, module, cwd) is None]


def resolve_python(root: Path, explicit: str | None) -> tuple:
    """Выбрать интерпретатор. Возвращает (python, notice).

    Маркер `.interpreter` уважается, но не слепо: если он указывает на python,
    в котором нет ruff/bandit/pylint/mypy (так бывает после запуска тестов
    чужим python, например встроенным python AutoClaw), берётся следующий
    кандидат с полным набором инструментов, а расхождение называется.
    """
    if explicit:
        candidate = Path(explicit).expanduser()
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
        if not candidate.is_file():
            raise StageError(f"--python не найден: {explicit}")
        probe = run_cmd([str(candidate.resolve()), "--version"], root, 30)
        if probe["exit"] != 0:
            raise StageError(f"--python не запускается: {explicit}: {first_line(probe['stderr'])}")
        return candidate.resolve(), ""

    candidates: list = []
    interp_file = root / ".interpreter"
    if interp_file.is_file():
        raw = interp_file.read_text(encoding="utf-8", errors="replace").strip()
        if raw:
            candidates.append(Path(raw))
    env_py = os.environ.get("RAGRAF_REVIEW_PYTHON")
    if env_py:
        candidates.append(Path(env_py))
    for rel in (".venv/Scripts/python.exe", "venv/Scripts/python.exe",
                ".venv/bin/python", "venv/bin/python"):
        candidates.append(root / rel)
    candidates.append(Path(sys.executable))

    best = None            # (candidate, missing)
    problems: list = []
    for candidate in candidates:
        if not candidate.is_file():
            continue
        probe = run_cmd([str(candidate.resolve()), "--version"], root, 30)
        if probe["exit"] != 0:
            problems.append(f"{candidate}: не запускается")
            continue
        resolved = candidate.resolve()
        missing = _missing_tools(resolved, root)
        if not missing:
            notice = ""
            if interp_file.is_file():
                raw = interp_file.read_text(encoding="utf-8", errors="replace").strip()
                if raw and Path(raw).resolve() != resolved:
                    notice = (f".interpreter указывает на {raw}, но в нём нет инструментов — "
                              f"выбран {resolved}")
            return resolved, notice
        problems.append(f"{resolved}: нет {', '.join(missing)}")
        if best is None or len(missing) < len(best[1]):
            best = (resolved, missing)

    if best is not None:
        return best[0], ""
    raise StageError("не найден рабочий интерпретатор Python (--python, .interpreter, .venv): "
                     + "; ".join(problems[:4]))


def tool_version(py: Path, module: str, cwd: Path) -> str | None:
    res = run_cmd([str(py), "-m", module, "--version"], cwd, 60)
    if res["exit"] != 0:
        return None
    raw = (res["stdout"] or res["stderr"]).strip()
    line = first_line(raw) or "unknown"
    match = re.match(r"^.*?\s-m\s+([A-Za-z0-9_.-]+\s+[0-9][^\s]*.*)$", line)
    return match.group(1).strip() if match else line


def probe_python_version(py: Path, cwd: Path) -> str:
    res = run_cmd([str(py), "--version"], cwd, 30)
    return first_line(res["stdout"] or res["stderr"]) or "?"


# ------------------------------------------------------------------ copy / scope

def copy_workspace(root: Path, dest: Path) -> int:
    """Копия дерева без состояния/кэшей/секретов. Возвращает число файлов."""
    dest.mkdir(parents=True, exist_ok=False)

    def ignore(dirpath: str, names: list) -> set:
        rel = Path(dirpath).resolve().relative_to(root.resolve())
        out = {name for name in names if name in COPY_EXCLUDED_DIRS}
        if rel == Path("."):
            if "catalog" in names:
                out.add("catalog")
        elif rel == Path("catalog"):
            out.update(name for name in names if name != "settings.json")
        return out

    shutil.copytree(root, dest, ignore=ignore, symlinks=False, dirs_exist_ok=True)

    settings = root / "catalog" / "settings.json"
    if settings.is_file():
        target = dest / "catalog" / "settings.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(settings, target)
    (dest / ".ragraf" / "tmp").mkdir(parents=True, exist_ok=True)
    return sum(1 for item in dest.rglob("*") if item.is_file())


def resolve_scope(root: Path, raw_paths: list) -> tuple[list, bool]:
    """Целевые пути относительно корня. Возвращает (scope_rel, явный ли выбор)."""
    if raw_paths:
        resolved: list = []
        for item in raw_paths:
            candidate = Path(item).expanduser()
            if not candidate.is_absolute():
                candidate = root / candidate
            candidate = candidate.resolve()
            if not candidate.exists():
                raise StageError(f"путь не найден: {item}")
            try:
                candidate.relative_to(root.resolve())
            except ValueError:
                raise StageError(f"путь вне корня проекта: {item}")
            resolved.append(candidate)
        unique: list = []
        for item in resolved:
            if item not in unique:
                unique.append(item)
        return [rel_posix(item, root) for item in unique], True

    for rel in ("src/ragraf", "src"):
        if (root / rel).is_dir():
            return [rel], False
    return ["."], False


def collect_scope_py(root: Path, scope_rel: list) -> list:
    files: set = set()
    for rel in scope_rel:
        base = (root / rel).resolve()
        if base.is_file():
            if base.suffix == ".py":
                files.add(base)
            continue
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(name for name in dirnames if name not in LINT_EXCLUDED_DIRS)
            for filename in filenames:
                if filename.endswith(".py"):
                    files.add((Path(dirpath) / filename).resolve())
    return sorted(files)


# ------------------------------------------------------------------ conventions

def detect_conventions(scope_py: list) -> dict:
    """Замер конвенций по выборке целевых .py (не более 400 файлов).

    Конвенции не предполагаются, а измеряются: сколько широких except, длинных
    строк, ленивых импортов, сколько файлов уже отформатировано и т.п. По этим
    числам принимается решение, какие правила подавлять (см. convention_suppressions).
    """
    sample = scope_py[:CONVENTION_SAMPLE_LIMIT]
    stats: dict = {
        "files_total": len(scope_py),
        "scanned": 0,
        "lines_over_100": 0,
        "files_over_100": 0,
        "broad_except": 0,
        "files_broad_except": 0,
        "lazy_imports": 0,
        "files_future_annotations": 0,
        "noqa": 0,
        "type_ignore": 0,
        "coding_cookie": 0,
        "bom_files": 0,
        "crlf_files": 0,
        "line_max": 0,
        "line_median": 0.0,
        "sampled": False,
    }
    lengths: list = []
    broad_re = re.compile(r"^\s*except\s*(?:\(?\s*(?:Exception|BaseException)\b|\s*:)", re.M)
    lazy_re = re.compile(r"^[ \t]{4,}(?:import\s+[A-Za-z_]|from\s+[\w.]+\s+import\s)", re.M)
    for path in sample:
        try:
            data = path.read_bytes()
        except OSError:
            continue
        stats["scanned"] += 1
        if data.startswith(b"\xef\xbb\xbf"):
            stats["bom_files"] += 1
        if b"\r\n" in data:
            stats["crlf_files"] += 1
        text = data.decode("utf-8", errors="replace")
        lines = text.splitlines()
        lengths.extend(len(line) for line in lines)
        over = sum(1 for line in lines if len(line) > LINE_LONG_THRESHOLD)
        stats["lines_over_100"] += over
        if over:
            stats["files_over_100"] += 1
        broad = len(broad_re.findall(text))
        stats["broad_except"] += broad
        if broad:
            stats["files_broad_except"] += 1
        stats["lazy_imports"] += len(lazy_re.findall(text))
        if "from __future__ import annotations" in text:
            stats["files_future_annotations"] += 1
        stats["noqa"] += text.count("# noqa")
        stats["type_ignore"] += text.count("# type: ignore")
        if re.search(r"coding[:=]\s*utf-8", "\n".join(lines[:2]), re.I):
            stats["coding_cookie"] += 1
    stats["sampled"] = len(scope_py) > len(sample)
    if lengths:
        stats["line_max"] = max(lengths)
        stats["line_median"] = round(statistics.median(lengths), 1)
    return stats


def convention_suppressions(conv: dict) -> list:
    """Правила, которые конфликтуют с измеренными конвенциями проекта."""
    out: list = []
    scanned = max(int(conv.get("scanned") or 0), 1)
    broad = int(conv.get("broad_except") or 0)
    broad_files = int(conv.get("files_broad_except") or 0)
    if broad >= BROAD_EXCEPT_MIN_COUNT and broad_files / scanned >= BROAD_EXCEPT_MIN_SHARE:
        out.append({
            "tool": "pylint",
            "ids": ["W0718", "W0719"],
            "reason": (f"широкие except — конвенция проекта: {broad} в {broad_files} из "
                       f"{scanned} файлов («деградация вместо падения»)"),
        })
    over_files = int(conv.get("files_over_100") or 0)
    if over_files / scanned >= LINE_LONG_MIN_SHARE and conv.get("lines_over_100"):
        out.append({
            "tool": "ruff",
            "ids": ["E501"],
            "reason": (f"длинные строки — конвенция: {conv['lines_over_100']} строк >"
                       f"{LINE_LONG_THRESHOLD} в {over_files} из {scanned} файлов"),
        })
    return out


def split_suppress(ids: list) -> tuple[list, list]:
    """Разделить явные подавления: pylint (буква + 4 цифры) и ruff."""
    pylint_ids: list = []
    ruff_ids: list = []
    for item in ids:
        code = item.strip()
        if not code:
            continue
        if re.match(r"^[A-Z]\d{4}$", code):
            pylint_ids.append(code)
        else:
            ruff_ids.append(code)
    return ruff_ids, pylint_ids


# ------------------------------------------------------------------ stage 2: syntax

def syntax_check(work: Path, work_scope_py: list) -> tuple[list, float, dict]:
    """compile() каждого файла без исполнения. Возвращает (findings, seconds, res)."""
    started = time.monotonic()
    findings: list = []
    for path in work_scope_py:
        try:
            data = path.read_bytes()
        except OSError as exc:
            rel = rel_posix(path, work)
            findings.append(Finding("syntax", "SYNTAX", rel, 0, 0, "error",
                                    f"файл не читается: {exc}", "syntax"))
            continue
        try:
            compile(data, str(path), "exec", dont_inherit=True)
        except SyntaxError as exc:
            rel = rel_posix(path, work)
            findings.append(Finding(
                "syntax", "SYNTAX", rel, int(exc.lineno or 0), int(exc.offset or 0),
                "error", f"{type(exc).__name__}: {exc.msg}", "syntax"))
        except ValueError as exc:
            rel = rel_posix(path, work)
            findings.append(Finding("syntax", "SYNTAX", rel, 0, 0, "error",
                                    f"{type(exc).__name__}: {exc}", "syntax"))
    seconds = round(time.monotonic() - started, 2)
    res = {"exit": 1 if findings else 0, "seconds": seconds}
    return findings, seconds, res


# ------------------------------------------------------------------ stage 3: ruff

def parse_ruff_json(raw: str, work: Path) -> list:
    data = json.loads(raw or "[]")
    if not isinstance(data, list):
        raise ValueError("ruff JSON: ожидался список")
    out: list = []
    for item in data:
        if not isinstance(item, dict):
            continue
        location = item.get("location") or {}
        out.append(Finding(
            "ruff", str(item.get("code") or item.get("name") or "ruff"),
            norm_rel(item.get("filename", ""), work),
            int(location.get("row", 0) or 0), int(location.get("column", 0) or 0),
            "error", norm_message(item.get("message", "")), "style"))
    return out


def _ruff_base(ctx: Context, ruff_ignore: list) -> list:
    cmd = [str(ctx.py), "-m", "ruff", "check", "--config", str(CONFIG_DIR / "ruff.toml"),
           "--no-cache", "--output-format", "json"]
    if ruff_ignore:
        cmd.extend(["--ignore", ",".join(ruff_ignore)])
    cmd.extend(ctx.scope_rel)
    return cmd


def _scope_hashes(work: Path) -> dict:
    return {rel_posix(path, work): sha256_file(path) for path in collect_scope_py(work, [])}


def _hash_scope_files(work: Path, scope_rel: list) -> dict:
    return {rel_posix(path, work): sha256_file(path) for path in collect_scope_py(work, scope_rel)}


def stage_ruff(ctx: Context, ruff_ignore: list, ruff_autofix_ignore: list) -> tuple:
    """Автофиксы ruff (safe) + остаток находок. Возвращает (after_findings, before_count, res)."""
    res = {"exit": 0, "seconds": 0.0, "command": ""}
    before_count = 0

    before = run_cmd(_ruff_base(ctx, ruff_ignore), ctx.work, ctx.timeout)
    res["seconds"] = round(res["seconds"] + before["seconds"], 2)
    if before["exit"] not in (0, 1):
        raise StageError(f"ruff exit {before['exit']}: {first_line(before['stderr'] or before['stdout'])}")
    before_findings = parse_ruff_json(before["stdout"], ctx.work)
    before_count = len(before_findings)

    if ctx.opts.no_autofix:
        res["command"] = before["command"]
        res["exit"] = before["exit"]
        return before_findings, before_count, res

    before_hashes = _hash_scope_files(ctx.work, ctx.scope_rel)

    def run_fix() -> tuple:
        cmd = _ruff_base(ctx, ruff_ignore)
        cmd.insert(4, "--fix")
        cmd.insert(5, "--unfixable")
        cmd.insert(6, ",".join(ruff_autofix_ignore) if ruff_autofix_ignore else "__none__")
        # --unfixable с несуществующим кодом ruff отвергает, поэтому при пустом
        # списке флаг не добавляем вовсе.
        if not ruff_autofix_ignore:
            del cmd[5:7]
        return run_cmd(cmd, ctx.work, ctx.timeout)

    fix = run_fix()
    res["seconds"] = round(res["seconds"] + fix["seconds"], 2)
    res["command"] = fix["command"]
    res["exit"] = fix["exit"]
    if fix["exit"] not in (0, 1):
        raise StageError(f"ruff --fix exit {fix['exit']}: {first_line(fix['stderr'] or fix['stdout'])}")

    after_hashes = _hash_scope_files(ctx.work, ctx.scope_rel)
    changed = sorted(key for key in before_hashes if before_hashes.get(key) != after_hashes.get(key))

    # Гейт: автофиксы не должны ломать синтаксис. Если сломали — откат и повтор
    # с исключением известного опасного правила (F401), иначе полный откат.
    def broken() -> list:
        bad: list = []
        for rel in changed:
            path = ctx.work / rel
            try:
                compile(path.read_bytes(), str(path), "exec", dont_inherit=True)
            except SyntaxError as exc:
                bad.append(f"{rel}:{exc.lineno} {exc.msg}")
            except ValueError as exc:
                bad.append(f"{rel}: {exc}")
        return bad

    def restore() -> None:
        base = ctx.snapshot if ctx.snapshot is not None else ctx.root
        for rel in changed:
            src = base / rel
            if src.is_file():
                (ctx.work / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, ctx.work / rel)

    excluded = list(ctx.opts.exclude_rules or [])
    bad = broken()
    retried = False
    if bad and "F401" not in excluded:
        restore()
        excluded.append("F401")
        ruff_autofix_ignore.append("F401")
        fix = run_fix()
        res["seconds"] = round(res["seconds"] + fix["seconds"], 2)
        after_hashes = _hash_scope_files(ctx.work, ctx.scope_rel)
        changed = sorted(key for key in before_hashes if before_hashes.get(key) != after_hashes.get(key))
        bad = broken()
        retried = True

    rolled_back = False
    if bad:
        restore()
        changed = []
        rolled_back = True

    after_findings = parse_ruff_json(fix["stdout"], ctx.work) if not rolled_back else before_findings
    if rolled_back:
        after_findings = before_findings

    ctx.autofix = {
        "enabled": True,
        "applied": not rolled_back,
        "rolledBack": rolled_back,
        "retried": retried,
        "excluded": excluded,
        "before": before_count,
        "after": len(after_findings),
        "fixed": max(0, before_count - len(after_findings)) if not rolled_back else 0,
        "changedFiles": changed,
        "compileErrors": bad[:20],
    }
    return after_findings, before_count, res


# ------------------------------------------------------------------ stages 4-6: bandit/pylint/mypy

def stage_bandit(ctx: Context) -> tuple:
    artifact = ctx.out / "bandit.json"
    cmd = [str(ctx.py), "-m", "bandit", "-r", *ctx.scope_rel,
           "-c", str(CONFIG_DIR / "bandit.yaml"), "-f", "json", "-o", str(artifact), "-q"]
    res = run_cmd(cmd, ctx.work, ctx.timeout)
    if res["exit"] not in (0, 1):
        raise StageError(f"bandit exit {res['exit']}: {first_line(res['stderr'] or res['stdout'])}")
    if not artifact.is_file():
        raise StageError("bandit не создал JSON-артефакт")
    data = json.loads(artifact.read_text(encoding="utf-8", errors="replace"))
    severity_map = {"HIGH": "error", "CRITICAL": "error", "MEDIUM": "warning", "LOW": "info"}
    work = ctx.work
    findings: list = []
    for item in data.get("results") or []:
        if not isinstance(item, dict):
            continue
        sev = severity_map.get(str(item.get("issue_severity", "")).upper(), "info")
        findings.append(Finding(
            "bandit", str(item.get("test_id") or "bandit"),
            norm_rel(item.get("filename", ""), work),
            int(item.get("line_number", 0) or 0), 0, sev,
            norm_message(item.get("issue_text", "")), "security"))
    return findings, res


def stage_pylint(ctx: Context, pylint_disable: list) -> tuple:
    cmd = [str(ctx.py), "-m", "pylint", "--rcfile", str(CONFIG_DIR / "pylintrc"),
           "--output-format=json", "--score=n", "--jobs", "0"]
    if pylint_disable:
        cmd.extend(["--disable", ",".join(pylint_disable)])
    cmd.extend(ctx.scope_rel)
    res = run_cmd(cmd, ctx.work, ctx.timeout)
    (ctx.out / "pylint.json").write_text(res["stdout"] or "", encoding="utf-8", newline="\n")
    if res["exit"] >= 32:
        raise StageError(f"pylint exit {res['exit']}: {first_line(res['stderr'] or res['stdout'])}")
    raw = (res["stdout"] or "").strip()
    try:
        data = json.loads(raw) if raw else []
    except json.JSONDecodeError as exc:
        raise StageError(f"pylint JSON не разобран: {exc}")
    if not isinstance(data, list):
        raise StageError("pylint JSON: ожидался список")
    findings: list = []
    for item in data:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("type", "")).lower()
        severity = "error" if kind in ("fatal", "error") else ("warning" if kind == "warning" else "info")
        findings.append(Finding(
            "pylint", str(item.get("message-id") or "pylint"),
            norm_rel(item.get("path", ""), ctx.work),
            int(item.get("line", 0) or 0), int(item.get("column", 0) or 0),
            severity, norm_message(item.get("message", "")), "reliability"))
    return findings, res


def stage_mypy(ctx: Context) -> tuple:
    cache_dir = ctx.out / "mypy-cache"
    cmd = [str(ctx.py), "-m", "mypy", "--config-file", str(CONFIG_DIR / "mypy.ini"),
           "--cache-dir", str(cache_dir), "--output", "json", *ctx.scope_rel]
    res = run_cmd(cmd, ctx.work, ctx.timeout)
    (ctx.out / "mypy.ndjson").write_text(res["stdout"] or "", encoding="utf-8", newline="\n")
    if res["exit"] not in (0, 1, 2):
        raise StageError(f"mypy exit {res['exit']}: {first_line(res['stderr'] or res['stdout'])}")
    findings: list = []
    for raw_line in (res["stdout"] or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise StageError(f"mypy JSON-строка не разобрана: {exc}")
        if not isinstance(item, dict):
            continue
        severity = str(item.get("severity", "error")).lower()
        if severity == "warning":
            mapped = "warning"
        elif severity in ("note", "info", "information"):
            mapped = "info"
        else:
            mapped = "error"
        message = str(item.get("message", ""))
        hint = item.get("hint")
        if hint:
            message = f"{message} (hint: {hint})"
        findings.append(Finding(
            "mypy", str(item.get("code") or "mypy"),
            norm_rel(item.get("file", ""), ctx.work),
            int(item.get("line", 0) or 0), int(item.get("column", 0) or 0),
            mapped, norm_message(message), "types"))
    if res["exit"] == 2 and not findings:
        raise StageError(f"mypy fatal (exit 2): {first_line(res['stderr'] or res['stdout'])}")
    return findings, res


# ------------------------------------------------------------------ stage 7: format

FORMAT_ARROW = re.compile(r"^\s*-->\s+(.+?):(\d+):(\d+)\s*$")


def _format_check(ctx: Context) -> tuple:
    cmd = [str(ctx.py), "-m", "ruff", "format", "--check", "--config",
           str(CONFIG_DIR / "ruff.toml"), "--no-cache", *ctx.scope_rel]
    res = run_cmd(cmd, ctx.work, ctx.timeout)
    if res["exit"] not in (0, 1):
        raise StageError(f"ruff format exit {res['exit']}: {first_line(res['stderr'] or res['stdout'])}")
    findings: list = []
    seen: set = set()
    for line in (res["stdout"] or "").splitlines():
        match = FORMAT_ARROW.match(line)
        if not match:
            continue
        rel = norm_rel(match.group(1), ctx.work)
        if rel in seen:
            continue
        seen.add(rel)
        findings.append(Finding("format", "FORMAT", rel, int(match.group(2)), int(match.group(3)),
                                "warning", "Файл не соответствует ruff format", "format"))
    return findings, res


def stage_format(ctx: Context) -> tuple:
    findings, res = _format_check(ctx)
    total = len(ctx.scope_py)
    applied = False
    scope_mode = ctx.opts.format_scope
    targets: list = []
    if findings and not ctx.opts.no_autofix and scope_mode != "none":
        if scope_mode == "all":
            targets = [rel_posix(path, ctx.work) for path in ctx.work_scope_py]
        elif scope_mode == "changed":
            targets = list((ctx.autofix or {}).get("changedFiles") or [])
        else:  # auto
            if ctx.explicit_scope:
                targets = [rel_posix(path, ctx.work) for path in ctx.work_scope_py]
            else:
                targets = list((ctx.autofix or {}).get("changedFiles") or [])
        if targets and ctx.opts.no_autofix:
            targets = []
    if targets:
        cmd = [str(ctx.py), "-m", "ruff", "format", "--config", str(CONFIG_DIR / "ruff.toml"),
               "--no-cache", *targets]
        fmt = run_cmd(cmd, ctx.work, ctx.timeout)
        res["seconds"] = round(res["seconds"] + fmt["seconds"], 2)
        if fmt["exit"] == 0:
            applied = True
            findings, again = _format_check(ctx)
            res["seconds"] = round(res["seconds"] + again["seconds"], 2)
    ctx.formatting = {
        "clean": not findings,
        "applied": applied,
        "appliedTo": targets,
        "unformatted": len(findings),
        "files": total,
        "scope": scope_mode,
    }
    return findings, res


# ------------------------------------------------------------------ stage 8: gates

def _gate_hygiene(ctx: Context) -> dict:
    tool = ctx.root / "tools" / "check_bom_crlf.py"
    if not tool.is_file():
        return {"name": "гигиена", "status": "skipped", "note": "нет tools/check_bom_crlf.py"}
    res = run_cmd([str(ctx.py), str(tool)], ctx.root, 600)
    if res["exit"] == 0:
        return {"name": "гигиена", "status": "ok", "note": "чисто"}
    lines = [line.strip() for line in (res["stdout"] or "").splitlines() if line.strip()]
    detail = lines[-1] if lines else first_line(res["stderr"] or res["stdout"])
    ctx.findings.append(Finding("gates", "HYGIENE", "", 0, 0, "error",
                                f"проверка чистоты текста: {detail[:300]}", "gates"))
    return {"name": "гигиена", "status": "failed", "note": detail[:200]}


def _gate_changed_hygiene(ctx: Context) -> None:
    """BOM/CRLF у файлов, изменённых автофиксами (проверяются в рабочей копии)."""
    for rel in (ctx.autofix or {}).get("changedFiles") or []:
        path = ctx.work / rel
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if data.startswith(b"\xef\xbb\xbf"):
            ctx.findings.append(Finding("gates", "BOM", rel, 0, 0, "error",
                                        "изменённый файл начинается с BOM", "gates"))
        if b"\r\n" in data:
            ctx.findings.append(Finding("gates", "CRLF", rel, 0, 0, "error",
                                        "изменённый файл содержит CRLF (проект требует LF)", "gates"))


def _gate_line_refs(ctx: Context) -> dict:
    tool = ctx.root / "tools" / "check_line_refs.py"
    if not tool.is_file():
        return {"name": "ссылки", "status": "skipped", "note": "нет tools/check_line_refs.py"}
    res = run_cmd([str(ctx.py), str(tool), "--root", str(ctx.root), "--json"], ctx.root, 600)
    payload = None
    try:
        payload = json.loads(res["stdout"] or "")
    except json.JSONDecodeError:
        payload = None
    if res["exit"] == 0 and payload and payload.get("ok"):
        return {"name": "ссылки", "status": "ok",
                "note": f"ссылок {payload.get('refs', '?')}, неверных 0"}
    failures = (payload or {}).get("failures") or []
    if not failures:
        ctx.findings.append(Finding("gates", "LINE-REF", "", 0, 0, "error",
                                    f"check_line_refs exit {res['exit']}: "
                                    f"{first_line(res['stderr'] or res['stdout'])}", "gates"))
        return {"name": "ссылки", "status": "failed", "note": first_line(res["stderr"] or res["stdout"])}
    for item in failures:
        ctx.findings.append(Finding(
            "gates", "LINE-REF", str(item.get("doc", "")), int(item.get("line", 0) or 0), 0,
            "error", f"{item.get('ref', '')} [{item.get('kind', '')}] {item.get('detail', '')}".strip(),
            "gates"))
    return {"name": "ссылки", "status": "failed",
            "note": f"неверных {len(failures)} из {payload.get('refs', '?')}"}


def _gate_surface(ctx: Context) -> dict:
    tool = ctx.root / "tools" / "surface_gen.py"
    if not tool.is_file():
        return {"name": "поверхность", "status": "skipped", "note": "нет tools/surface_gen.py"}
    res = run_cmd([str(ctx.py), str(tool), "--check", "--json", "--root", str(ctx.root)],
                  ctx.root, 600)
    payload = None
    try:
        payload = json.loads(res["stdout"] or "")
    except json.JSONDecodeError:
        payload = None
    if res["exit"] == 0 and payload and payload.get("ok"):
        counts = payload.get("counts") or {}
        return {"name": "поверхность", "status": "ok",
                "note": f"числа совпадают (ops={counts.get('ops')}, tools={counts.get('tools')})"}
    problems = []
    if payload and isinstance(payload.get("findings"), list):
        problems = [str(item) for item in payload["findings"]]
    if not problems:
        problems = [first_line(res["stderr"] or res["stdout"]) or f"exit {res['exit']}"]
    for item in problems:
        ctx.findings.append(Finding("gates", "SURFACE", "", 0, 0, "error", item[:400], "gates"))
    return {"name": "поверхность", "status": "failed", "note": f"находок {len(problems)}"}


DOCTRINE_FAIL = re.compile(r"^\[(PASS|FAIL|WARN|SKIP|N/A)\]\s+(.*?)\s+\(examined\s+(\d+)\)\s*$")
DOCTRINE_SUMMARY = re.compile(r"^checks:\s*(\d+),\s*errors:\s*(\d+),\s*warnings:\s*(\d+)")
DOCTRINE_RESULT = re.compile(r"^Result:\s*(PASS|FAIL)")


def parse_doctrine(output: str) -> dict:
    """Разобрать вывод Invoke-ProjectDoctrine.ps1: FAIL-блоки, сводка, итог."""
    fails: list = []
    passes = 0
    examined_total = 0
    current = None
    summary = None
    result = ""
    for raw in (output or "").splitlines():
        line = raw.rstrip()
        head = DOCTRINE_FAIL.match(line)
        if head:
            status, name, examined = head.group(1), head.group(2).strip(), int(head.group(3))
            examined_total += examined
            current = None
            if status == "PASS":
                passes += 1
            elif status == "FAIL":
                current = {"name": name, "examined": examined, "details": []}
                fails.append(current)
            continue
        if DOCTRINE_SUMMARY.match(line):
            match = DOCTRINE_SUMMARY.match(line)
            summary = {"checks": int(match.group(1)), "errors": int(match.group(2)),
                       "warnings": int(match.group(3))}
            current = None
            continue
        match = DOCTRINE_RESULT.match(line)
        if match:
            result = match.group(1)
            current = None
            continue
        if current is not None:
            text = line.strip()
            if text and not text.startswith("=") and not text.startswith("-"):
                current["details"].append(text)
    return {"passes": passes, "examined": examined_total, "fails": fails,
            "summary": summary, "result": result}


def _gate_doctrine(ctx: Context) -> dict:
    script = ctx.root / "tools" / "Invoke-ProjectDoctrine.ps1"
    if not script.is_file():
        return {"name": "доктрина", "status": "skipped",
                "note": "нет tools/Invoke-ProjectDoctrine.ps1"}
    pwsh = shutil.which("pwsh") or shutil.which("pwsh.exe")
    if not pwsh:
        return {"name": "доктрина", "status": "skipped", "note": "pwsh не найден в PATH"}
    prelude = ("[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false);"
               "[Console]::InputEncoding=[System.Text.UTF8Encoding]::new($false);"
               "$OutputEncoding=[System.Text.UTF8Encoding]::new($false);")
    script_arg = str(script).replace("'", "''")
    root_arg = str(ctx.root).replace("'", "''")
    cmd = [pwsh, "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
           "-Command", f"{prelude} & '{script_arg}' -ProjectRoot '{root_arg}'"]
    timeout = max(ctx.timeout, 45 * 60)
    res = run_cmd(cmd, ctx.root, timeout)
    (ctx.out / "doctrine.log").write_text(res["stdout"] + "\n" + res["stderr"],
                                         encoding="utf-8", newline="\n")
    parsed = parse_doctrine(res["stdout"])
    summary = parsed["summary"] or {}
    checks = summary.get("checks", 0)
    errors = summary.get("errors", len(parsed["fails"]))
    warnings = summary.get("warnings", 0)
    for item in parsed["fails"]:
        detail = ""
        if item["details"]:
            detail = " — " + " | ".join(item["details"][:2])
        ctx.findings.append(Finding(
            "gates", "DOCTRINE", "tools/Invoke-ProjectDoctrine.ps1", 0, 0, "error",
            (f"{item['name']} (examined {item['examined']}){detail}")[:400], "gates"))
    if parsed["result"] == "PASS" and not parsed["fails"] and res["exit"] == 0:
        note = f"проверок {checks}, ошибок {errors}, предупреждений {warnings}"
        return {"name": "доктрина", "status": "ok", "note": note,
                "checks": checks, "errors": errors, "warnings": warnings}
    if not parsed["fails"]:
        detail = first_line(res["stderr"] or res["stdout"]) or f"exit {res['exit']}"
        ctx.findings.append(Finding("gates", "DOCTRINE", "tools/Invoke-ProjectDoctrine.ps1",
                                    0, 0, "error",
                                    f"доктрина не дала разобранного итога: {detail}", "gates"))
    note = f"проверок {checks}, ошибок {errors}, предупреждений {warnings}"
    return {"name": "доктрина", "status": "failed", "note": note,
            "checks": checks, "errors": errors, "warnings": warnings}


def stage_gates(ctx: Context) -> tuple:
    """Гейты проекта RAGRAF на исходном дереве (только чтение)."""
    mode = ctx.opts.gates
    if ctx.opts.fast and mode == "auto":
        mode = "fast"
    if mode == "none" or not (ctx.root / "tools" / "Invoke-ProjectDoctrine.ps1").is_file():
        return [], {"exit": 0, "seconds": 0.0, "command": "—"}, "skipped", "не применимо/--gates none"
    started = time.monotonic()
    results: list = []
    results.append(_gate_hygiene(ctx))
    _gate_changed_hygiene(ctx)
    results.append(_gate_line_refs(ctx))
    results.append(_gate_surface(ctx))
    if mode != "fast":
        results.append(_gate_doctrine(ctx))
    seconds = round(time.monotonic() - started, 2)
    failed = any(item["status"] == "failed" for item in results)
    status = "failed" if failed else "ok"
    note = "; ".join(f"{item['name']}: {item['note']}" for item in results)
    res = {"exit": 1 if failed else 0, "seconds": seconds, "command": "гейты проекта"}
    ctx.gates = {"mode": mode, "results": results, "status": status}
    return [], res, status, note


# ------------------------------------------------------------------ stage 9: tests

def stage_tests(ctx: Context) -> tuple:
    if ctx.opts.skip_tests:
        ctx.tests = {"status": "skipped", "failed": False, "command": "--skip-tests"}
        return [], {"exit": 0, "seconds": 0.0, "command": "—"}, "skipped", "--skip-tests"

    test_cmd = ctx.opts.test_cmd
    mode = ctx.opts.tests
    if ctx.opts.fast and not test_cmd and mode == "auto":
        mode = "none"
    if not test_cmd:
        has_runner = (ctx.root / "tools" / "check_all.py").is_file()
        if mode == "auto":
            mode = "core" if has_runner else "none"
        if mode == "none":
            ctx.tests = {"status": "skipped", "failed": False, "command": "--tests none"}
            return [], {"exit": 0, "seconds": 0.0, "command": "—"}, "skipped", "тесты не запрошены"
        if mode == "core" and not has_runner:
            ctx.tests = {"status": "skipped", "failed": False, "command": "нет tools/check_all.py"}
            return [], {"exit": 0, "seconds": 0.0, "command": "—"}, "skipped", "нет tools/check_all.py"

    if test_cmd:
        res = run_cmd(test_cmd, ctx.root, max(ctx.timeout, 30 * 60), shell=True)
        command = test_cmd
    else:
        cmd = [str(ctx.py), "tools/check_all.py", "--group", "core"]
        res = run_cmd(cmd, ctx.root, max(ctx.timeout, 90 * 60))
        command = " ".join(cmd)
    output = res["stdout"] + "\n" + res["stderr"]
    (ctx.out / "tests.log").write_text(output, encoding="utf-8", newline="\n")
    failed_files: list = []
    summary: dict = {}
    for raw in (res["stdout"] or "").splitlines():
        match = re.search(r"ИТОГ:\s*файлов\s+(\d+),\s*прошло\s+(\d+),\s*провалено\s+(\d+)\s*\|\s*"
                          r"проверок\s+(\d+)\s+пройдено,\s+(\d+)\s+провалено", raw)
        if match:
            summary = {"files": int(match.group(1)), "files_passed": int(match.group(2)),
                       "files_failed": int(match.group(3)), "checks_passed": int(match.group(4)),
                       "checks_failed": int(match.group(5))}
        fail = re.match(r"^\s*ПРОВАЛ:\s+(.+)$", raw)
        if fail:
            failed_files.append(fail.group(1).strip())
    failed = res["exit"] != 0
    for item in failed_files:
        ctx.findings.append(Finding("tests", "TEST-FAIL", "tests", 0, 0, "error",
                                    f"набор провален: {item}"[:400], "tests"))
    if failed and not failed_files:
        ctx.findings.append(Finding("tests", "TEST-FAIL", "tests", 0, 0, "error",
                                    f"команда тестов exit {res['exit']}: "
                                    f"{first_line(res['stderr'] or res['stdout'])}"[:400], "tests"))
    total = summary.get("files")
    note = ""
    if summary:
        note = (f"файлов {summary['files']}: прошло {summary['files_passed']}, "
                f"провалено {summary['files_failed']}")
    elif failed:
        note = f"exit {res['exit']}"
    ctx.tests = {
        "status": "failed" if failed else "passed",
        "failed": failed,
        "command": command,
        "exitCode": res["exit"],
        "seconds": res["seconds"],
        "summary": summary,
        "failed_files": failed_files,
        "output_tail": tail_lines(output, 25),
    }
    return [], res, ("failed" if failed else "ok"), note


# ------------------------------------------------------------------ changed files / patch

def diff_changed(root: Path, work: Path, rel_files: list) -> list:
    changed: list = []
    for rel in rel_files:
        a = root / rel
        b = work / rel
        if not a.is_file() or not b.is_file():
            continue
        if sha256_file(a) != sha256_file(b):
            changed.append(rel)
    return sorted(changed)


def write_patch(base: Path, work: Path, changed: list, patch_path: Path) -> bool:
    chunks: list = []
    for rel in changed:
        try:
            a = (base / rel).read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
            b = (work / rel).read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
        except OSError:
            continue
        diff = list(difflib.unified_diff(a, b, fromfile=f"a/{rel}", tofile=f"b/{rel}"))
        if diff:
            chunks.extend(diff)
    if not chunks:
        return False
    patch_path.write_text("".join(chunks), encoding="utf-8", newline="\n")
    return True


# ------------------------------------------------------------------ baseline

def load_baseline(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    findings = data.get("findings")
    if not isinstance(findings, list):
        raise StageError(f"baseline не разобран (нет findings): {path}")
    counts: Counter = Counter()
    for item in findings:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            counts[str(item[0])] += int(item[1])
    data["_counts"] = counts
    return data


def save_baseline(path: Path, findings: list, ctx: Context) -> dict:
    linter_findings = [f for f in findings if f.stage in BASELINE_STAGES]
    counts = Counter(f.signature() for f in linter_findings)
    stages = Counter(f.stage for f in linter_findings)
    payload = {
        "schema": SCHEMA,
        "profile": "ragraf",
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "root": str(ctx.root),
        "scope": list(ctx.scope_rel),
        "tools": dict(ctx.tools),
        "counts": dict(sorted(stages.items())),
        "total": len(linter_findings),
        "findings": [[sig, count] for sig, count in sorted(counts.items())],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8", newline="\n")
    return payload


# Baseline — ратчет ТОЛЬКО для legacy-долга линтеров. Гейты проекта и тесты в
# baseline не входят никогда: скрытый baseline'ом провал гейта — это ложный
# «новых нет», а гейт обязан быть виден каждый прогон.
BASELINE_STAGES = ("ruff", "bandit", "pylint", "mypy", "format")


def apply_baseline(findings: list, baseline_counts: Counter | None) -> dict:
    """Пометить новые находки (сверх кратности из baseline). Возвращает сводку."""
    ordered = sorted(findings, key=lambda f: (f.path, f.line, f.code, f.message))
    remaining = Counter(baseline_counts or {})
    for item in ordered:
        if item.stage not in BASELINE_STAGES:
            item.new = True
            continue
        sig = item.signature()
        if remaining.get(sig, 0) > 0:
            item.new = False
            remaining[sig] -= 1
        else:
            item.new = True
    new = [item for item in ordered if item.new]
    return {"known": len(ordered) - len(new), "new": len(new)}


# ------------------------------------------------------------------ report

def md_escape(text: object) -> str:
    return str(text).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def group_findings(findings: list) -> list:
    map_: dict = {}
    for item in findings:
        group = map_.setdefault(item.code, {
            "code": item.code, "stage": item.stage, "severity": item.severity,
            "count": 0, "new": 0, "examples": [],
        })
        group["count"] += 1
        if item.new:
            group["new"] += 1
        if len(group["examples"]) < 8:
            line = f"{item.path}:{item.line} — {item.message}" if item.line else f"{item.path} — {item.message}"
            group["examples"].append(line)
    return sorted(map_.values(), key=lambda g: (-g["count"], g["code"]))


def render_group_section(groups: list) -> str:
    if not groups:
        return "_Замечаний нет._\n"
    lines = ["| Правило | Этап | Уровень | Кол-во | Новых |", "|---|---|---|---|---|"]
    for group in groups:
        lines.append(f"| {group['code']} | {group['stage']} | {group['severity']} | "
                     f"{group['count']} | {group['new']} |")
    lines.append("")
    for group in groups:
        lines.append(f"### {group['code']} — {group['stage']} ({group['count']}, новых {group['new']})")
        for example in group["examples"]:
            lines.append(f"- `{md_escape(example)}`")
        if group["count"] > len(group["examples"]):
            lines.append(f"- … ещё {group['count'] - len(group['examples'])}")
        lines.append("")
    return "\n".join(lines)


def render_markdown(report: dict) -> str:
    lines: list = []
    lines.append(f"# Проверка кода RAGRAF — {report['projectName']}")
    lines.append("")
    lines.append(f"- Дата: {report['generatedAt']}")
    lines.append(f"- Цель: `{report['root']}`")
    mode = "копия (проект не изменялся)" if report["mode"] == "copy" else "in-place (изменения внесены в проект)"
    work_note = f", рабочая копия: `{report['workingDir']}`" if report["mode"] == "copy" else ""
    lines.append(f"- Режим: {mode}{work_note}")
    lines.append(f"- Область: {', '.join(f'`{p}`' for p in report['scope'])}")
    lines.append(f"- Python: {report['python']['version']} (`{report['python']['exe']}`)")
    if report["tools"]:
        lines.append("- Инструменты: " + ", ".join(
            f"{name} {ver}" for name, ver in report["tools"].items()))
    lines.append("")
    lines.append("## Последовательность шагов")
    lines.append("")
    lines.append("| # | Шаг | Команда | Результат | Время |")
    lines.append("|---|---|---|---|---|")
    icons = {"ok": "OK", "fixed": "OK", "skipped": "—", "warning": "!", "failed": "ОШИБКА"}
    for step in report["steps"]:
        icon = icons.get(step["status"], step["status"])
        lines.append(f"| {step['id']} | {md_escape(step['title'])} | "
                     f"`{md_escape(step['command'])[:120]}` | {icon}"
                     f"{' ' + md_escape(step['note']) if step['note'] else ''} | "
                     f"{fmt_sec(step['seconds'])} |")
    lines.append("")

    syntax_failed = report.get("syntaxErrors") or []
    if syntax_failed:
        lines.append("## Ошибки синтаксиса — шаг 2 не пройден")
        lines.append("")
        for err in syntax_failed[:80]:
            lines.append(f"- `{err['path']}:{err['line']}:{err['col']}` {err['message']}")
        if len(syntax_failed) > 80:
            lines.append(f"- … ещё {len(syntax_failed) - 80}")
        lines.append("")
        lines.append("Дальнейшие шаги не выполнялись: линтеры работают поверх разобранного кода, "
                     "а разбор рушится на первой синтаксической ошибке.")
        lines.append("")
    else:
        counts = report["counts"]
        lines.append("## Сводка")
        lines.append("")
        autofix = report.get("autofix")
        if autofix:
            if autofix["enabled"]:
                text = (f"- Автофиксы (шаг 3): находок ruff до {autofix['before']} → после "
                        f"{autofix['after']} (исчезло {autofix['fixed']}); файлов изменено: "
                        f"{len(autofix['changedFiles'])}")
                if autofix["rolledBack"]:
                    text += "; АВТОФИКСЫ ОТКАЧЕНЫ (ломали синтаксис)"
                lines.append(text)
                if autofix["excluded"]:
                    lines.append(f"- Исключено из автофиксов: {', '.join(autofix['excluded'])}")
            else:
                lines.append("- Автофиксы (шаг 3): отключены (--no-autofix)")
        lines.append(f"- Безопасность (шаг 4, bandit, ручной разбор): {counts['security']}")
        lines.append(f"- Надёжность (шаг 5, pylint, ручной разбор): {counts['reliability']}")
        lines.append(f"- Типы (шаг 6, mypy): {counts['types']}")
        lines.append(f"- Стиль и code smells (шаг 7, ruff остаток + format): {counts['style']}")
        if report.get("formatting"):
            fmt = report["formatting"]
            state = "чисто" if fmt["clean"] else f"не чисто ({fmt['unformatted']} файлов из {fmt['files']})"
            if fmt["applied"]:
                state += f"; применено к {len(fmt['appliedTo'])} файл(ам)"
            lines.append(f"- Форматирование (шаг 7): {state}")
        if report.get("gates"):
            lines.append(f"- Гейты проекта (шаг 8): {report['gates']['status']} — " + "; ".join(
                f"{item['name']}: {item['note']}" for item in report["gates"]["results"]))
        if report.get("tests"):
            tests = report["tests"]
            lines.append(f"- Тесты (шаг 9): {tests['status']}"
                         + (f" — `{md_escape(tests.get('command') or '')}`" if tests.get("command") else ""))
        base = report.get("baseline") or {}
        if base.get("applied"):
            lines.append(f"- Baseline: `{base['path']}` — известно {base['known']}, "
                         f"новых {base['new']}" + (" (baseline сохранён в этом прогоне)" if base.get("saved") else ""))
        elif base.get("saved"):
            lines.append(f"- Baseline: сохранён в `{base['path']}` ({base.get('total', '?')} находок)")
        else:
            lines.append("- Baseline: не применялся — все находки новые")
        lines.append("")
        if report.get("suppressedAuto"):
            lines.append("Подавлено в рабочей копии по конвенциям проекта (замер, а не предположение):")
            for item in report["suppressedAuto"]:
                lines.append(f"- {', '.join(item['ids'])} ({item['tool']}) — {item['reason']}")
            lines.append("")
        if report.get("suppressedExplicit"):
            lines.append(f"Подавлено явно (--suppress): {', '.join(report['suppressedExplicit'])}")
            lines.append("")
        conv = report.get("conventions") or {}
        if conv.get("scanned"):
            lines.append("### Измеренные конвенции (шаг 5/7)")
            lines.append("")
            lines.append("| Конвенция | Замер |")
            lines.append("|---|---|")
            lines.append(f"| Файлов осмотрено (выборка до {CONVENTION_SAMPLE_LIMIT}) | "
                         f"{conv['scanned']} из {conv['files_total']} |")
            lines.append(f"| Широкий except (`except Exception`/`except:`) | "
                         f"{conv['broad_except']} в {conv['files_broad_except']} файлах |")
            lines.append(f"| Строки длиннее {LINE_LONG_THRESHOLD} символов | "
                         f"{conv['lines_over_100']} в {conv['files_over_100']} файлах "
                         f"(макс {conv['line_max']}, медиана {conv['line_median']}) |")
            lines.append(f"| Импорты внутри функций (ленивые) | {conv['lazy_imports']} |")
            lines.append(f"| `from __future__ import annotations` | "
                         f"{conv['files_future_annotations']} файлов |")
            lines.append(f"| `# noqa` / `# type: ignore` | {conv['noqa']} / {conv['type_ignore']} |")
            lines.append(f"| `# -*- coding: utf-8 -*-` / BOM / CRLF | "
                         f"{conv['coding_cookie']} / {conv['bom_files']} / {conv['crlf_files']} |")
            lines.append("")

        new_findings = report.get("newFindings") or []
        lines.append(f"## Новые находки (сверх baseline): {len(new_findings)}")
        lines.append("")
        if new_findings:
            for item in new_findings[:200]:
                where = f"`{item['path']}:{item['line']}`" if item["line"] else (f"`{item['path']}`" if item["path"] else "—")
                lines.append(f"- {where} [{item['severity']}] {item['stage']}/{item['code']} — "
                             f"{md_escape(item['message'])}")
            if len(new_findings) > 200:
                lines.append(f"- … ещё {len(new_findings) - 200}")
        else:
            lines.append("_Нет новых находок сверх baseline._")
        lines.append("")

        if report.get("tests") and report["tests"].get("failed"):
            lines.append("## Падение тестов")
            lines.append("")
            lines.append("```")
            lines.append(md_escape(report["tests"].get("output_tail") or ""))
            lines.append("```")
            lines.append("")

        lines.append("## 4. Безопасность — ручной разбор (bandit)")
        lines.append("")
        lines.append(render_group_section(report["groups"]["security"]))
        lines.append("## 5. Надёжность — ручной разбор (pylint)")
        lines.append("")
        lines.append(render_group_section(report["groups"]["reliability"]))
        lines.append("## 6. Типы (mypy)")
        lines.append("")
        lines.append(render_group_section(report["groups"]["types"]))
        lines.append("## 7. Стиль и code smells — что осталось после автофиксов (ruff + format)")
        lines.append("")
        lines.append(render_group_section(report["groups"]["style"]))
        if report.get("gates"):
            lines.append("## 8. Гейты проекта RAGRAF (исходное дерево, только чтение)")
            lines.append("")
            lines.append("| Гейт | Результат |")
            lines.append("|---|---|")
            for item in report["gates"]["results"]:
                lines.append(f"| {item['name']} | {item['status']}: {md_escape(item['note'])} |")
            lines.append("")
            lines.append(render_group_section(report["groups"]["gates"]))
        if report.get("tests"):
            lines.append("## 9. Тесты")
            lines.append("")
            tests = report["tests"]
            lines.append(f"- Статус: {tests['status']}")
            if tests.get("command"):
                lines.append(f"- Команда: `{md_escape(tests['command'])}`")
            if tests.get("summary"):
                summary = tests["summary"]
                lines.append(f"- Итог: файлов {summary['files']}, прошло {summary['files_passed']}, "
                             f"провалено {summary['files_failed']}; проверок {summary['checks_passed']} "
                             f"пройдено, {summary['checks_failed']} провалено")
            lines.append("")

    if report.get("changedFiles"):
        lines.append("## Изменённые файлы (автофиксы + форматирование, только в рабочей копии)")
        lines.append("")
        for item in report["changedFiles"][:200]:
            lines.append(f"- M `{item}`")
        if len(report["changedFiles"]) > 200:
            lines.append(f"- … ещё {len(report['changedFiles']) - 200}")
        lines.append("")
        if report["mode"] == "copy":
            lines.append("Оригинал не тронут. Применить изменения: `git apply auto-fixes.patch` "
                         "(или повторить прогон с `--in-place` по явной просьбе владельца).")
            lines.append("")

    lines.append("## Артефакты")
    lines.append("")
    artifacts = report["artifacts"]
    lines.append(f"- JSON-отчёт: `{artifacts.get('reportJson')}`")
    lines.append(f"- Этот отчёт: `{artifacts.get('reportMd')}`")
    lines.append(f"- Полный список замечаний: `{artifacts.get('diagnosticsMd')}`")
    if artifacts.get("patch"):
        lines.append(f"- Патч автофиксов: `{artifacts['patch']}`")
    lines.append("")
    return "\n".join(lines)


def render_diagnostics_md(report: dict) -> str:
    lines: list = []
    lines.append(f"# Все замечания — {report['projectName']}")
    lines.append("")
    lines.append(f"Цель: `{report['root']}`; дата: {report['generatedAt']}; "
                 f"всего: {len(report['findings'])}; новых: {report['baseline'].get('new', '?')}")
    lines.append("")
    titles = {
        "security": ("Безопасность (bandit)", ["bandit"]),
        "reliability": ("Надёжность (pylint)", ["pylint"]),
        "types": ("Типы (mypy)", ["mypy"]),
        "style": ("Стиль и code smells (ruff)", ["ruff"]),
        "format": ("Форматирование (ruff format)", ["format"]),
        "gates": ("Гейты проекта", ["gates"]),
        "tests": ("Тесты", ["tests"]),
        "syntax": ("Синтаксис", ["syntax"]),
    }
    for key, (title, stages) in titles.items():
        items = [f for f in report["findings"] if f["stage"] in stages]
        lines.append(f"## {title}")
        lines.append("")
        if not items:
            lines.append("_Нет._")
            lines.append("")
            continue
        lines.append(f"Всего: {len(items)}; новых: {sum(1 for f in items if f['new'])}")
        lines.append("")
        by_code: dict = {}
        for item in items:
            by_code.setdefault(item["code"], []).append(item)
        for code, group in sorted(by_code.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            lines.append(f"### {code} ({len(group)})")
            for item in group:
                mark = "NEW " if item["new"] else ""
                if item["line"] and item["col"]:
                    where = f"{item['path']}:{item['line']}:{item['col']}"
                elif item["line"]:
                    where = f"{item['path']}:{item['line']}"
                else:
                    where = item["path"] or "-"
                lines.append(f"- {mark}`{where}` {item['severity']} — {item['message']}")
            lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------ selftest

SELFTEST = {"pass": 0, "fail": 0, "lines": []}


def _st_check(condition: bool, label: str, detail: str = "") -> None:
    if condition:
        SELFTEST["pass"] += 1
        SELFTEST["lines"].append(f"  [OK ] {label}")
    else:
        SELFTEST["fail"] += 1
        SELFTEST["lines"].append(f"  [FAIL] {label} {detail}")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def run_selftest(python_exe: str | None) -> int:
    """Проверка конвейера на песочнице с заведомыми дефектами каждого вида."""
    me = str(Path(__file__).resolve())
    py = python_exe or sys.executable
    work_root = Path(tempfile.mkdtemp(prefix="ragraf-review-selftest-"))
    try:
        def run_case(name: str, files: dict, extra: list | None = None,
                     out_sub: str = "out") -> tuple:
            base = work_root / name
            for rel, content in files.items():
                _write(base / rel, content)
            out = work_root / name / out_sub
            cmd = [py, me, str(base), "--out", str(out), "--python", py,
                   "--skip-tests", "--gates", "none"] + (extra or [])
            res = run_cmd(cmd, base, 300)
            report = None
            rp = out / "ragraf-review-report.json"
            if rp.is_file():
                report = json.loads(rp.read_text(encoding="utf-8"))
            return base, out, res, report

        clean_py = ('"""Чистый модуль."""\n\n\ndef add(left: int, right: int) -> int:\n'
                    '    """Сложить два числа."""\n    return left + right\n')

        # 1. чистый проект
        base, out, res, report = run_case("clean", {"src/ragraf/__init__.py": "",
                                                    "src/ragraf/mod.py": clean_py})
        _st_check(res["exit"] == 0, "чистый проект: exit 0", f"exit={res['exit']} {res['stderr'][-200:]}")
        _st_check(report is not None and len(report["findings"]) == 0,
                  "чистый проект: находок 0",
                  f"findings={len(report['findings']) if report else 'нет отчёта'} {report['findings'][:3] if report else ''}")
        _st_check(report is not None and report["formatting"]["clean"],
                  "чистый проект: форматирование чисто")

        # 2. линт: F401 (исключён из автофикса), UP012 (автофикс), форматирование
        lint_py = ('import os\n\n\ndef enc():\n    return "x".encode("utf-8")\n')
        base, out, res, report = run_case("lint", {"src/ragraf/__init__.py": "",
                                                   "src/ragraf/mod.py": lint_py})
        codes = [f["code"] for f in report["findings"]] if report else []
        _st_check("F401" in codes, "линт: F401 остаётся в отчёте (исключён из автофикса)", str(codes))
        _st_check("UP012" not in codes, "линт: UP012 применён автофиксом и исчез", str(codes))
        _st_check(report["autofix"]["fixed"] >= 1, "линт: автофикс уменьшил число находок",
                  str(report["autofix"]))
        _st_check(len(report["changedFiles"]) >= 1, "линт: изменённые файлы названы")
        _st_check((out / "auto-fixes.patch").is_file(), "линт: auto-fixes.patch записан")
        orig = (base / "src/ragraf/mod.py").read_text(encoding="utf-8")
        _st_check("utf-8" in orig, "линт: оригинал не изменён (режим копии)")

        # 3. безопасность: bandit
        sec_py = ('import hashlib\n\n\ndef digest():\n    return hashlib.sha1(b"x").hexdigest()\n')
        base, out, res, report = run_case("security", {"src/ragraf/__init__.py": "",
                                                       "src/ragraf/mod.py": sec_py})
        codes = [(f["stage"], f["code"]) for f in report["findings"]] if report else []
        _st_check(("bandit", "B324") in codes, "безопасность: B324 (sha1) найден", str(codes))
        _st_check(not report["gates"], "гейты не запускались для не-RAGRAF дерева")

        # 4. синтаксис: гейт останавливает конвейер
        bad_syn = "def broken(:\n    pass\n"
        base, out, res, report = run_case("syntax", {"src/ragraf/__init__.py": "",
                                                     "src/ragraf/mod.py": bad_syn})
        _st_check(res["exit"] == 1, "синтаксис: exit 1", f"exit={res['exit']}")
        _st_check(report is not None and report["steps"][-1]["status"] == "failed",
                  "синтаксис: шаг 2 провален", str([s["status"] for s in report["steps"]]) if report else "")
        _st_check(report is not None and len(report["steps"]) < 5,
                  "синтаксис: шаги 3-9 не выполнялись")
        _st_check(report is not None and report["findings"][0]["stage"] == "syntax",
                  "синтаксис: находка stage=syntax")

        # 5. pylint/mypy: undefined name (аннотированная функция: mypy проверяет тела
        # только у функций с аннотациями, по умолчанию check_untyped_defs=False)
        undef_py = '"""Неопределённое имя."""\n\n\ndef get() -> int:\n    return missing_name + 1\n'
        base, out, res, report = run_case("undef", {"src/ragraf/__init__.py": "",
                                                    "src/ragraf/mod.py": undef_py})
        codes = [(f["stage"], f["code"]) for f in report["findings"]] if report else []
        _st_check(("pylint", "E0602") in codes, "надёжность: pylint E0602 найден", str(codes))
        _st_check(any(stage == "mypy" for stage, _code in codes), "типы: mypy найден", str(codes))

        # 6. широкий except в маленьком проекте — находка (конвенция не подтверждена)
        broad_py = ('"""Широкий except."""\n\n\ndef run():\n    try:\n        return 1\n'
                    '    except Exception:\n        return 0\n')
        base, out, res, report = run_case("broad", {"src/ragraf/__init__.py": "",
                                                    "src/ragraf/mod.py": broad_py})
        codes = [f["code"] for f in report["findings"]] if report else []
        _st_check("W0718" in codes, "конвенции: W0718 в маленьком проекте — находка", str(codes))

        # 7. та же конвенция подряд во многих файлах — подавляется замером
        files = {"src/ragraf/__init__.py": ""}
        for idx in range(22):
            files[f"src/ragraf/m{idx:02d}.py"] = (
                f'"""Модуль {idx}."""\n\n\ndef run():\n    try:\n        return {idx}\n'
                '    except Exception:\n        return 0\n')
        base, out, res, report = run_case("broad_mass", files)
        codes = [f["code"] for f in report["findings"]] if report else []
        _st_check("W0718" not in codes, "конвенции: 22 широких except — W0718 подавлен", str(codes[:5]))
        sup = report.get("suppressedAuto") if report else None
        _st_check(bool(sup) and any("W0718" in item["ids"] for item in sup),
                  "конвенции: подавление названо в отчёте", str(sup))

        # 8. --no-detect-style: без автоопределения W0718 снова в отчёте
        base, out, res, report = run_case("broad_mass", files, extra=[])
        base2 = work_root / "broad_mass2"
        for rel, content in files.items():
            _write(base2 / rel, content)
        out2 = work_root / "broad_mass2" / "out"
        cmd = [py, me, str(base2), "--out", str(out2), "--python", py, "--skip-tests",
               "--gates", "none", "--no-detect-style"]
        res2 = run_cmd(cmd, base2, 300)
        report2 = json.loads((out2 / "ragraf-review-report.json").read_text(encoding="utf-8"))
        codes2 = [f["code"] for f in report2["findings"]]
        _st_check("W0718" in codes2, "--no-detect-style: W0718 не подавляется", str(codes2[:5]))

        # 9. baseline: сохранение, повтор, новые находки, --strict
        bfile = work_root / "baseline.json"
        base, out, res, report = run_case("baseline", {"src/ragraf/__init__.py": "",
                                                       "src/ragraf/mod.py": lint_py},
                                          extra=["--no-baseline", "--save-baseline", str(bfile)])
        _st_check(bfile.is_file(), "baseline: файл сохранён")
        _st_check(report["baseline"].get("saved") is True, "baseline: сохранение отмечено в отчёте")
        out0 = work_root / "baseline" / "out0"
        res0 = run_cmd([py, me, str(base), "--out", str(out0), "--python", py, "--skip-tests",
                        "--gates", "none", "--baseline", str(bfile)], base, 300)
        report0 = json.loads((out0 / "ragraf-review-report.json").read_text(encoding="utf-8"))
        _st_check(report0["baseline"]["new"] == 0, "baseline: после сохранения новых нет",
                  str(report0["baseline"]))
        _write(base / "src/ragraf/extra.py", "import sys\n\n\ndef f():\n    return 1\n")
        out3 = work_root / "baseline" / "out3"
        cmd = [py, me, str(base), "--out", str(out3), "--python", py, "--skip-tests",
               "--gates", "none", "--baseline", str(bfile), "--strict"]
        res3 = run_cmd(cmd, base, 300)
        report3 = json.loads((out3 / "ragraf-review-report.json").read_text(encoding="utf-8"))
        _st_check(report3["baseline"]["new"] >= 1, "baseline: новая находка замечена",
                  str(report3["baseline"]))
        _st_check(res3["exit"] == 1, "--strict: новые находки дают exit 1", f"exit={res3['exit']}")

        # 10. гейты и тесты: подставные инструменты проекта
        fake_gate_ok = {
            "tools/check_bom_crlf.py": "import sys\nprint('РЕЗУЛЬТАТ: чисто')\nsys.exit(0)\n",
            "tools/check_line_refs.py": ("import json, sys\nprint(json.dumps({'ok': True, 'refs': 3, "
                                         "'failed': 0, 'failures': []}))\nsys.exit(0)\n"),
            "tools/surface_gen.py": ("import json, sys\nprint(json.dumps({'ok': True, 'findings': [], "
                                     "'counts': {'ops': 1, 'tools': 1}}))\nsys.exit(0)\n"),
            "tools/Invoke-ProjectDoctrine.ps1": ("Write-Output '[PASS] demo check (examined 1)'\n"
                                                  "Write-Output 'checks: 1, errors: 0, warnings: 0, not-applicable: 0'\n"
                                                  "Write-Output 'Result: PASS'\nexit 0\n"),
            "tools/check_all.py": ("print('  ok  test_demo.py  0.1 с  2 пройдено, 0 провалено')\n"
                                   "print('ИТОГ: файлов 1, прошло 1, провалено 0 | проверок 2 пройдено, "
                                   "0 провалено | 0.1 с')\nraise SystemExit(0)\n"),
        }
        sandbox = dict(fake_gate_ok)
        sandbox["src/ragraf/__init__.py"] = ""
        sandbox["src/ragraf/mod.py"] = clean_py
        base = work_root / "gates"
        for rel, content in sandbox.items():
            _write(base / rel, content)
        out = work_root / "gates" / "out"
        cmd = [py, me, str(base), "--out", str(out), "--python", py]
        res = run_cmd(cmd, base, 600)
        report = json.loads((out / "ragraf-review-report.json").read_text(encoding="utf-8"))
        _st_check(res["exit"] == 0, "гейты+RAGRAF: чистый проект проходит", f"exit={res['exit']} {res['stderr'][-300:]}")
        _st_check(report["gates"] and report["gates"]["status"] == "ok",
                  "гейты: статус ok", str(report["gates"])[:300])
        _st_check(report["tests"] and report["tests"]["status"] == "passed",
                  "тесты: --tests auto запускает check_all и видит passed",
                  str(report["tests"])[:300])

        # 11. гейты падают: строка доктрины и ссылки
        sandbox_fail = dict(fake_gate_ok)
        sandbox_fail["tools/Invoke-ProjectDoctrine.ps1"] = (
            "Write-Output '[FAIL] demo check (examined 1)'\n"
            "Write-Output '         demo detail line'\n"
            "Write-Output 'checks: 1, errors: 1, warnings: 0, not-applicable: 0'\n"
            "Write-Output 'Result: FAIL'\nexit 1\n")
        sandbox_fail["tools/check_line_refs.py"] = (
            "import json, sys\nprint(json.dumps({'ok': False, 'refs': 3, 'failed': 1, "
            "'failures': [{'doc': 'AGENTS.md', 'line': 5, 'ref': 'src/x.py:1', "
            "'kind': 'out_of_range', 'detail': 'строк в файле 0'}]}))\nsys.exit(1)\n")
        sandbox_fail["tools/check_all.py"] = (
            "print('ИТОГ: файлов 2, прошло 1, провалено 1 | проверок 2 пройдено, 1 провалено | 0.1 с')\n"
            "print('  ПРОВАЛ: test_bad.py: [FAIL] упало')\nraise SystemExit(1)\n")
        sandbox_fail["src/ragraf/__init__.py"] = ""
        sandbox_fail["src/ragraf/mod.py"] = clean_py
        base = work_root / "gates_fail"
        for rel, content in sandbox_fail.items():
            _write(base / rel, content)
        out = work_root / "gates_fail" / "out"
        res = run_cmd([py, me, str(base), "--out", str(out), "--python", py], base, 600)
        report = json.loads((out / "ragraf-review-report.json").read_text(encoding="utf-8"))
        codes = [(f["stage"], f["code"]) for f in report["findings"]]
        _st_check(res["exit"] == 1, "провал гейтов/тестов: exit 1", f"exit={res['exit']}")
        _st_check(("gates", "DOCTRINE") in codes, "доктрина: FAIL разобран", str(codes))
        _st_check(("gates", "LINE-REF") in codes, "ссылки: failure разобран", str(codes))
        _st_check(("tests", "TEST-FAIL") in codes, "тесты: ПРОВАЛ разобран", str(codes))
        _st_check(report["tests"]["failed"], "тесты: failed=True")

        # 12. in-place: правка попадает в проект и в патч
        base = work_root / "inplace"
        _write(base / "src/ragraf/__init__.py", "")
        _write(base / "src/ragraf/mod.py", lint_py)
        out = work_root / "inplace" / "out"
        res = run_cmd([py, me, str(base), "--out", str(out), "--python", py, "--in-place",
                       "--skip-tests", "--gates", "none"], base, 300)
        after = (base / "src/ragraf/mod.py").read_text(encoding="utf-8")
        _st_check("utf-8" not in after, "in-place: автофикс применён к оригиналу", after[:80])
        _st_check((out / "auto-fixes.patch").is_file(), "in-place: патч записан")

        # 13. --no-autofix: ни автофиксов, ни форматирования
        base = work_root / "noautofix"
        _write(base / "src/ragraf/__init__.py", "")
        _write(base / "src/ragraf/mod.py", lint_py)
        out = work_root / "noautofix" / "out"
        res = run_cmd([py, me, str(base), "--out", str(out), "--python", py, "--no-autofix",
                       "--skip-tests", "--gates", "none"], base, 300)
        report = json.loads((out / "ragraf-review-report.json").read_text(encoding="utf-8"))
        codes = [f["code"] for f in report["findings"]]
        _st_check("UP012" in codes and "F401" in codes,
                  "--no-autofix: обе находки на месте", str(codes))
        _st_check(not report["changedFiles"], "--no-autofix: файлы не менялись")
        _st_check(not (out / "auto-fixes.patch").exists(), "--no-autofix: патча нет")

        # 14. baseline не скрывает находки гейтов (только линтеры)
        f_gate = Finding("gates", "LINE-REF", "AGENTS.md", 5, 0, "error", "ссылка неверна", "gates")
        f_lint = Finding("ruff", "F401", "a.py", 1, 0, "error", "unused import", "style")
        apply_baseline([f_gate, f_lint], Counter({f_gate.signature(): 1, f_lint.signature(): 1}))
        _st_check(f_gate.new is True and f_lint.new is False,
                  "baseline: гейт не скрывается, линтер скрывается",
                  f"gate.new={f_gate.new} lint.new={f_lint.new}")
    finally:
        shutil.rmtree(work_root, ignore_errors=True)

    for line in SELFTEST["lines"]:
        print(line)
    print(f"\nИТОГ selftest: пройдено {SELFTEST['pass']}, провалено {SELFTEST['fail']}")
    return 0 if SELFTEST["fail"] == 0 else 1


# ------------------------------------------------------------------ main flow

def build_report(ctx: Context) -> dict:
    counts = {
        "security": sum(1 for f in ctx.findings if f.group == "security"),
        "reliability": sum(1 for f in ctx.findings if f.group == "reliability"),
        "types": sum(1 for f in ctx.findings if f.group == "types"),
        "style": sum(1 for f in ctx.findings if f.group in ("style", "format")),
    }
    groups = {
        "security": group_findings([f for f in ctx.findings if f.group == "security"]),
        "reliability": group_findings([f for f in ctx.findings if f.group == "reliability"]),
        "types": group_findings([f for f in ctx.findings if f.group == "types"]),
        "style": group_findings([f for f in ctx.findings if f.group in ("style", "format")]),
        "gates": group_findings([f for f in ctx.findings if f.group == "gates"]),
        "tests": group_findings([f for f in ctx.findings if f.group == "tests"]),
    }
    new_sorted = sorted([f for f in ctx.findings if f.new],
                        key=lambda f: (f.severity != "error", f.path, f.line, f.code))
    return {
        "schema": SCHEMA,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "projectName": ctx.root.name,
        "root": str(ctx.root),
        "workingDir": str(ctx.work),
        "mode": "in-place" if ctx.opts.in_place else "copy",
        "scope": list(ctx.scope_rel),
        "python": {"exe": str(ctx.py), "version": ctx.py_version},
        "tools": dict(ctx.tools),
        "options": {
            "out": str(ctx.out), "noAutofix": ctx.opts.no_autofix,
            "excludeRules": list(ctx.opts.exclude_rules or []),
            "suppress": list(ctx.opts.suppress), "noDetectStyle": ctx.opts.no_detect_style,
            "gates": ctx.opts.gates, "tests": ctx.opts.tests, "formatScope": ctx.opts.format_scope,
            "strict": ctx.opts.strict, "fast": ctx.opts.fast,
        },
        "steps": list(ctx.steps),
        "conventions": dict(ctx.conventions),
        "suppressedAuto": list(ctx.suppressed_auto),
        "suppressedExplicit": list(ctx.suppressed_explicit),
        "autofix": ctx.autofix,
        "formatting": ctx.formatting,
        "gates": ctx.gates,
        "tests": ctx.tests,
        "baseline": dict(ctx.baseline_info),
        "counts": counts,
        "groups": groups,
        "newFindings": [f.to_dict() for f in new_sorted],
        "findings": [f.to_dict() for f in sorted(ctx.findings, key=lambda f: (f.path, f.line, f.code))],
        "changedFiles": list(ctx.changed_files),
        "artifacts": dict(ctx.artifacts),
        "syntaxErrors": [f.to_dict() for f in ctx.findings if f.group == "syntax"],
    }


def write_reports(ctx: Context) -> dict:
    report = build_report(ctx)
    out = ctx.out
    out.mkdir(parents=True, exist_ok=True)
    artifacts = {
        "reportJson": str(out / "ragraf-review-report.json"),
        "reportMd": str(out / "ragraf-review-report.md"),
        "diagnosticsMd": str(out / "diagnostics.md"),
    }
    if ctx.artifacts.get("patch"):
        artifacts["patch"] = ctx.artifacts["patch"]
    ctx.artifacts = artifacts
    report["artifacts"] = artifacts
    (out / "ragraf-review-report.md").write_text(render_markdown(report), encoding="utf-8", newline="\n")
    (out / "diagnostics.md").write_text(render_diagnostics_md(report), encoding="utf-8", newline="\n")
    (out / "ragraf-review-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return report


def run_pipeline(opts: Options) -> int:
    started_at = datetime.now(timezone.utc)
    target = Path(opts.target).expanduser()
    if not target.is_absolute():
        target = Path.cwd() / target
    target = target.resolve()
    if not target.is_dir():
        raise StageError(f"путь не найден: {target}")
    root = target

    py, py_notice = resolve_python(root, opts.python)
    py_version = probe_python_version(py, root)
    tools: dict = {}
    missing: list = []
    for module in ("ruff", "bandit", "pylint", "mypy"):
        version = tool_version(py, module, root)
        if version:
            tools[module] = version
        else:
            missing.append(module)
    if missing:
        raise StageError(f"в {py} нет инструментов: {', '.join(missing)} (установите их в проект)")
    tools["python"] = py_version

    out = Path(opts.out).expanduser() if opts.out else (root / ".ragraf" / "code-review")
    if not out.is_absolute():
        out = Path.cwd() / out
    out = out.resolve()

    scope_rel, explicit_scope = resolve_scope(root, opts.paths)
    scope_py = collect_scope_py(root, scope_rel)
    if not scope_py:
        raise StageError(f"в области {', '.join(scope_rel)} нет .py файлов — проверять нечего")

    timeout = max(60, int(opts.timeout_min * 60))
    scratch = Path(tempfile.mkdtemp(prefix="ragraf-review-")).resolve()

    if opts.in_place:
        work = root
        snapshot_dir = scratch / "snapshot"
        copy_workspace(root, snapshot_dir)
        snapshot = snapshot_dir
    else:
        work = scratch / "work"
        copy_workspace(root, work)
        snapshot = root

    work_scope_py = [work / rel_posix(path, root) for path in scope_py]
    ctx = Context(
        opts=opts, root=root, work=work, snapshot=snapshot, out=out, scratch=scratch,
        py=py, py_version=py_version, tools=tools, scope_rel=scope_rel,
        explicit_scope=explicit_scope, scope_py=scope_py, work_scope_py=work_scope_py,
        timeout=timeout,
    )
    out.mkdir(parents=True, exist_ok=True)

    print(f"ragraf-review: {root}")
    print(f"  python: {py} ({py_version})")
    if py_notice:
        print(f"  внимание: {py_notice}")
    print(f"  инструменты: " + ", ".join(f"{name} {ver}" for name, ver in tools.items() if name != "python"))
    print(f"  область: {', '.join(scope_rel)} ({len(scope_py)} .py)")
    print(f"  режим: {'in-place (проект будет изменён!)' if opts.in_place else 'копия (оригинал не тронут)'}"
          f"; рабочая копия: {work}")

    had_failure = False
    try:
        # ---- Шаг 1: среда
        t0 = time.monotonic()
        copy_seconds = round(time.monotonic() - t0, 2)
        ctx.add_step(1, STEP_TITLES[1], "копия дерева" if not opts.in_place else "in-place",
                     {"exit": 0, "seconds": copy_seconds},
                     "ok", f"файлов в копии: {sum(1 for p in work.rglob('*') if p.is_file())}")
        print(f"[1/9] среда и рабочая копия... ok ({fmt_sec(copy_seconds)})")

        # ---- Шаг 2: синтаксис
        print("[2/9] синтаксис (compile, без исполнения)...")
        syn_findings, _syn_seconds, syn_res = syntax_check(work, work_scope_py)
        ctx.findings.extend(syn_findings)
        ctx.add_step(2, STEP_TITLES[2], f"compile({len(work_scope_py)} файлов)", syn_res,
                     "ok" if not syn_findings else "failed",
                     "" if not syn_findings else f"ошибок {len(syn_findings)}")
        print(f"      {'ok' if not syn_findings else 'ОШИБКА'}: файлов {len(work_scope_py)}, "
              f"ошибок {len(syn_findings)} ({fmt_sec(_syn_seconds)})")

        if syn_findings:
            had_failure = True
        else:
            # ---- Конвенции (замер по выборке целевых файлов)
            ctx.conventions = detect_conventions(scope_py)
            suppress_ruff, suppress_pylint = split_suppress(opts.suppress)
            auto = [] if opts.no_detect_style else convention_suppressions(ctx.conventions)
            if auto:
                ctx.suppressed_auto = auto
                for item in auto:
                    if item["tool"] == "pylint":
                        suppress_pylint.extend(item["ids"])
                    elif item["tool"] == "ruff":
                        suppress_ruff.extend(item["ids"])
            if opts.suppress:
                ctx.suppressed_explicit = list(opts.suppress)

            # ---- Шаг 3: автофиксы ruff
            print("[3/9] автофиксы ruff...")
            excluded = list(DEFAULT_AUTOFIX_EXCLUDED) if opts.exclude_rules is None else list(opts.exclude_rules)
            if any(item == "none" or item == "-" for item in excluded):
                excluded = []
            opts.exclude_rules = excluded
            ruff_findings, _before, ruff_res = stage_ruff(ctx, suppress_ruff, list(excluded))
            ctx.findings.extend(ruff_findings)
            autofix = ctx.autofix or {"enabled": False, "rolledBack": False, "changedFiles": [],
                                      "excluded": excluded, "before": len(ruff_findings),
                                      "after": len(ruff_findings), "fixed": 0}
            if opts.no_autofix:
                ctx.add_step(3, STEP_TITLES[3], "ruff check (--no-autofix)", ruff_res, "skipped",
                             f"находок {len(ruff_findings)}")
                print(f"      пропущено (--no-autofix): находок {len(ruff_findings)}")
            else:
                note = (f"{autofix['before']} → {autofix['after']}, изменено файлов "
                        f"{len(autofix['changedFiles'])}")
                if autofix["excluded"]:
                    note += f"; исключено: {', '.join(autofix['excluded'])}"
                if autofix["rolledBack"]:
                    note += "; откат (ломали синтаксис)"
                ctx.add_step(3, STEP_TITLES[3], "ruff check --fix (safe)", ruff_res,
                             "fixed" if autofix["fixed"] else "ok", note)
                print(f"      {'ok' if autofix['applied'] else 'ОТКАТ'}: {note} ({fmt_sec(ruff_res['seconds'])})")

            # ---- Шаг 4: bandit
            print("[4/9] bandit (безопасность)...")
            bandit_findings, bandit_res = stage_bandit(ctx)
            ctx.findings.extend(bandit_findings)
            ctx.add_step(4, STEP_TITLES[4], "bandit -r -c bandit.yaml -f json", bandit_res,
                         "ok", f"находок {len(bandit_findings)}")
            print(f"      ok: находок {len(bandit_findings)} ({fmt_sec(bandit_res['seconds'])})")

            # ---- Шаг 5: pylint
            print("[5/9] pylint (надёжность)...")
            pylint_findings, pylint_res = stage_pylint(ctx, suppress_pylint)
            ctx.findings.extend(pylint_findings)
            disable_note = f"; подавлено: {','.join(suppress_pylint)}" if suppress_pylint else ""
            ctx.add_step(5, STEP_TITLES[5], "pylint --output-format=json", pylint_res,
                         "ok", f"находок {len(pylint_findings)}{disable_note}")
            print(f"      ok: находок {len(pylint_findings)}{disable_note} ({fmt_sec(pylint_res['seconds'])})")

            # ---- Шаг 6: mypy
            print("[6/9] mypy (типы)...")
            mypy_findings, mypy_res = stage_mypy(ctx)
            ctx.findings.extend(mypy_findings)
            ctx.add_step(6, STEP_TITLES[6], "mypy --output json", mypy_res,
                         "ok", f"находок {len(mypy_findings)}")
            print(f"      ok: находок {len(mypy_findings)} ({fmt_sec(mypy_res['seconds'])})")

            # ---- Шаг 7: форматирование
            print("[7/9] форматирование (ruff format, последним)...")
            fmt_findings, fmt_res = stage_format(ctx)
            ctx.findings.extend(fmt_findings)
            fmt = ctx.formatting or {}
            fmt_status = "ok" if fmt.get("clean") else ("fixed" if fmt.get("applied") else "warning")
            fmt_note = ("чисто" if fmt.get("clean") else f"не чисто: {fmt.get('unformatted')} из {fmt.get('files')}")
            if fmt.get("applied"):
                fmt_note += f"; применено к {len(fmt.get('appliedTo') or [])} файл(ам)"
            ctx.add_step(7, STEP_TITLES[7], "ruff format --check", fmt_res, fmt_status, fmt_note)
            print(f"      {fmt_status}: {fmt_note} ({fmt_sec(fmt_res['seconds'])})")

            # ---- Шаг 8: гейты проекта
            print("[8/9] гейты проекта RAGRAF...")
            _g, gate_res, gate_status, gate_note = stage_gates(ctx)
            ctx.add_step(8, STEP_TITLES[8], "гигиена + ссылки + поверхность + доктрина",
                         gate_res, gate_status, gate_note)
            print(f"      {gate_status}: {gate_note} ({fmt_sec(gate_res['seconds'])})")
            if gate_status == "failed":
                had_failure = True

            # ---- Шаг 9: тесты
            print("[9/9] тесты...")
            _t, test_res, test_status, test_note = stage_tests(ctx)
            ctx.add_step(9, STEP_TITLES[9], (ctx.tests or {}).get("command", "—"),
                         test_res, test_status, test_note)
            print(f"      {test_status}: {test_note} ({fmt_sec(test_res['seconds'])})")
            if test_status == "failed":
                had_failure = True

            # ---- Изменённые файлы и патч
            ctx.changed_files = diff_changed(snapshot, work, [rel_posix(p, root) for p in scope_py]) \
                if snapshot is not None else []
            if ctx.changed_files:
                patch_path = out / "auto-fixes.patch"
                if write_patch(snapshot, work, ctx.changed_files, patch_path):
                    ctx.artifacts["patch"] = str(patch_path)
                    print(f"Патч автофиксов: {ctx.artifacts['patch']} "
                          f"({len(ctx.changed_files)} файл(ов))")

        # ---- Baseline
        baseline_path: Path | None = None
        if opts.baseline:
            baseline_path = Path(opts.baseline).expanduser()
            if not baseline_path.is_absolute():
                baseline_path = Path.cwd() / baseline_path
        elif not opts.no_baseline:
            default = BASELINE_DIR / "ragraf.json"
            if default.is_file() and (root / "src" / "ragraf").is_dir():
                baseline_path = default

        baseline_counts: Counter | None = None
        info: dict = {"applied": False}
        if baseline_path and baseline_path.is_file() and not opts.no_baseline:
            loaded = load_baseline(baseline_path)
            baseline_counts = loaded["_counts"]
            info = {"applied": True, "path": str(baseline_path),
                    "signatures": len(baseline_counts), "known_total": sum(baseline_counts.values())}

        if opts.save_baseline and not syn_findings:
            save_path = Path(opts.save_baseline).expanduser()
            if not save_path.is_absolute():
                save_path = Path.cwd() / save_path
            save_payload = save_baseline(save_path, ctx.findings, ctx)
            if not opts.no_baseline:
                baseline_counts = Counter(
                    f.signature() for f in ctx.findings if f.stage in BASELINE_STAGES)
                info = {"applied": True, "path": str(save_path),
                        "signatures": len(baseline_counts), "known_total": sum(baseline_counts.values())}
            info["saved"] = True
            info.setdefault("path", str(save_path))
            info["total"] = save_payload.get("total", 0)

        summary = apply_baseline(ctx.findings, baseline_counts)
        info.update(summary)
        if baseline_path and not info.get("path"):
            info["path"] = str(baseline_path)
        ctx.baseline_info = info

        report = write_reports(ctx)

        new_count = summary["new"]
        print()
        print(f"ИТОГ: находок {len(ctx.findings)} (новых {new_count}; "
              f"security {report['counts']['security']}, reliability {report['counts']['reliability']}, "
              f"types {report['counts']['types']}, style {report['counts']['style']})")
        if info.get("applied"):
            print(f"      baseline: {info['path']} — известно {summary['known']}, новых {new_count}")
        if ctx.gates:
            print(f"      гейты: {ctx.gates['status']}")
        if ctx.tests:
            print(f"      тесты: {ctx.tests['status']}")
        print(f"Отчёт: {report['artifacts']['reportMd']}")
        print(f"JSON:  {report['artifacts']['reportJson']}")
        print(f"Все замечания: {report['artifacts']['diagnosticsMd']}")
        if report["artifacts"].get("patch"):
            print(f"Патч:  {report['artifacts']['patch']}")
        if opts.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        if opts.strict and new_count > 0:
            had_failure = True
        return 1 if had_failure else 0
    finally:
        if not opts.keep_copy:
            shutil.rmtree(ctx.scratch, ignore_errors=True)
        else:
            print(f"Рабочая копия сохранена: {ctx.scratch}")


# ------------------------------------------------------------------ CLI

def usage() -> str:
    return "\n".join([
        "ragraf-review — конвейер проверки кода RAGRAF "
        "(синтаксис → автофиксы ruff → bandit → pylint → mypy → ruff format → гейты → тесты)",
        "",
        "Использование:",
        "  python ragraf-review.py [<path>] [options]",
        "",
        "  <path>                 корень проекта RAGRAF (по умолчанию текущий каталог)",
        "",
        "Опции:",
        "  --paths <a,b,...>      ограничить проверку файлами/каталогами (относительно корня)",
        "  --out <dir>            каталог отчёта (по умолчанию <корень>/.ragraf/code-review)",
        "  --in-place             работать в самом проекте (автофиксы изменят файлы!), не копировать",
        "  --keep-copy            не удалять временную копию после прогона",
        "  --no-autofix           только отчёт: не применять ни автофиксы, ни форматирование",
        "  --exclude-rules <ids>  коды ruff, исключённые из автофиксов (по умолчанию F401; none — все)",
        "  --suppress <ids>       коды, подавленные в прогоне (ruff или pylint; например W0718,E501)",
        "  --no-detect-style      не определять конвенции автоматически (не подавлять W0718/W0719)",
        "  --format-scope <m>     auto | changed | all | none — к каким файлам применять ruff format",
        "  --gates <m>            auto | fast | none — гейты проекта (fast: без доктрины)",
        "  --tests <m>            auto | core | none — набор тестов шага 9 (auto: check_all core)",
        "  --test-cmd <cmd>       своя команда тестов (в корне проекта)",
        "  --skip-tests           пропустить шаг 9",
        "  --fast                 быстрый режим: --gates fast --skip-tests",
        "  --baseline <file>      baseline (новые находки — сверх него)",
        "  --no-baseline          не применять baseline (показать все находки)",
        "  --save-baseline <f>    сохранить baseline из текущих находок (осознанное действие)",
        "  --strict               exit 1, если есть новые находки сверх baseline",
        "  --python <exe>         интерпретатор (по умолчанию .interpreter → .venv → PATH)",
        "  --timeout-min <N>      таймаут одной команды в минутах (по умолчанию 45)",
        "  --json                 в конце напечатать полный JSON-отчёт",
        "  --selftest             проверить конвейер на временной песочнице с дефектами",
        "  --version              показать версии инструментов",
        "  --help                 эта справка",
    ])


def parse_args(argv: list) -> Options:
    o = Options()

    def split_ids(value: str) -> list:
        return [item.strip() for item in re.split(r"[,\s]+", value) if item.strip()]

    i = 0
    while i < len(argv):
        arg = argv[i]
        key = arg
        inline = None
        if arg.startswith("--") and "=" in arg:
            key, inline = arg.split("=", 1)

        def need() -> str:
            nonlocal i
            if inline is not None:
                return inline
            if i + 1 >= len(argv):
                raise StageError(f"для {key} нужно значение")
            i += 1
            return argv[i]

        if key in ("--help", "-h"):
            o.help = True
        elif key == "--version":
            o.version = True
        elif key == "--selftest":
            o.selftest = True
        elif key == "--out":
            o.out = need()
        elif key == "--paths":
            o.paths.extend(split_ids(need()))
        elif key == "--in-place":
            o.in_place = True
        elif key == "--keep-copy":
            o.keep_copy = True
        elif key == "--no-autofix":
            o.no_autofix = True
        elif key == "--exclude-rules":
            o.exclude_rules = split_ids(need())
        elif key == "--suppress":
            o.suppress.extend(split_ids(need()))
        elif key == "--no-detect-style":
            o.no_detect_style = True
        elif key == "--format-scope":
            value = need()
            if value not in ("auto", "changed", "all", "none"):
                raise StageError("--format-scope: auto | changed | all | none")
            o.format_scope = value
        elif key == "--gates":
            value = need()
            if value not in ("auto", "fast", "none"):
                raise StageError("--gates: auto | fast | none")
            o.gates = value
        elif key == "--tests":
            value = need()
            if value not in ("auto", "core", "none"):
                raise StageError("--tests: auto | core | none")
            o.tests = value
        elif key == "--test-cmd":
            o.test_cmd = need()
        elif key == "--skip-tests":
            o.skip_tests = True
        elif key == "--fast":
            o.fast = True
        elif key == "--baseline":
            o.baseline = need()
        elif key == "--no-baseline":
            o.no_baseline = True
        elif key == "--save-baseline":
            o.save_baseline = need()
        elif key == "--strict":
            o.strict = True
        elif key == "--python":
            o.python = need()
        elif key == "--timeout-min":
            o.timeout_min = int(need() or 45)
        elif key == "--json":
            o.json = True
        elif key.startswith("-"):
            raise StageError(f"неизвестная опция: {arg}")
        else:
            if o.target != ".":
                raise StageError(f"лишний аргумент: {arg}")
            o.target = arg
        i += 1
    return o


def main(argv: list) -> int:
    _utf8_stdio()
    try:
        opts = parse_args(argv)
    except StageError as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        return 2
    if opts.help:
        print(usage())
        return 0
    if opts.selftest:
        return run_selftest(opts.python)
    if opts.fast:
        if opts.gates == "auto":
            opts.gates = "fast"
        opts.skip_tests = True
    if opts.version:
        root = Path(opts.target).expanduser().resolve()
        py, _notice = resolve_python(root, opts.python)
        for module in ("ruff", "bandit", "pylint", "mypy"):
            print(f"{module}: {tool_version(py, module, root) or 'нет'}")
        return 0
    try:
        return run_pipeline(opts)
    except StageError as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
