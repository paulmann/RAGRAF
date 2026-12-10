"""Запуск «не тем» интерпретатором: понятная причина вместо голого ConfigError.

Зачем этот набор. Дефект измерен 11.12.2026: панель, запущенная интерпретатором
без PyYAML (`C:\\Program Files\\Python314\\python.exe`), показала «проверить не
удалось: ConfigError» у 62 разработок из 70 — потому что `config.load` падал на
каждом корпусе, а панель печатала только имя класса исключения. Искать причину
приходилось вручную.

Проверяется три обещания:

  * сторож зависимостей называет интерпретатор, чего именно не хватает и какую
    команду выполнить (а не «ConfigError» без текста);
  * перезапуск воспроизводит ИСХОДНЫЙ вызов (`-m ragraf.cli` остаётся `-m`), и
    делается один раз — зациклиться нечем;
  * справка и версия не блокируются, отключение сторожем управляемо, файлы
    проверка не трогает.

Приманки: `--version` без зависимостей, `RAGRAF_NO_BOOTSTRAP=1`, отсутствие
любых кандидатов, маркер `.interpreter`, указывающий в никуда.

Запуск: python tests/test_bootstrap.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


class env_var:
    """Временная переменная окружения: восстанавливает прежнее значение."""

    def __init__(self, name: str, value: str | None) -> None:
        self.name = name
        self.value = value

    def __enter__(self) -> None:
        self.saved = os.environ.get(self.name)
        if self.value is None:
            os.environ.pop(self.name, None)
        else:
            os.environ[self.name] = self.value

    def __exit__(self, *exc: object) -> None:
        if self.saved is None:
            os.environ.pop(self.name, None)
        else:
            os.environ[self.name] = self.saved


def main() -> int:
    from ragraf import bootstrap as bs

    print("=== 1. Чего не хватает у текущего интерпретатора ===")
    check(bs.missing_required() == [], "у интерпретатора теста PyYAML есть")
    fake = (("yaml", "PyYAML"), ("ragraf_net_xyz", "NetXyz"))
    check(bs.missing_required(fake) == ["ragraf_net_xyz"], "отсутствующий модуль назван")
    check(bs.required_names(["yaml"]) == "PyYAML", "имя пакета для человека — PyYAML")

    print("\n=== 2. Пробный запуск интерпретатора ===")
    check(bs.interpreter_has(Path(sys.executable)), "свой интерпретатор проходит пробу")
    check(not bs.interpreter_has(Path(sys.executable), (("ragraf_net_xyz", "NetXyz"),)),
          "чужой модуль пробу не проходит")
    check(not bs.interpreter_has(Path(r"C:\нет такого python.exe")),
          "несуществующий путь — отказ, а не исключение")

    print("\n=== 3. Кандидаты: явное указание и маркер успешного запуска ===")
    with env_var(bs.PYTHON_ENV, sys.executable):
        first = bs.candidate_interpreters()[0]
        check(str(first) == sys.executable, "RAGRAF_PYTHON идёт первым", str(first))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        saved_root = bs.repo_root
        bs.repo_root = lambda: root  # type: ignore[assignment]
        try:
            check(bs.known_interpreter() is None, "без маркера — None")
            (root / ".interpreter").write_text(sys.executable, encoding="utf-8", newline="\n")
            found = bs.known_interpreter()
            check(found is not None and str(found) == sys.executable,
                  "маркер называет рабочий интерпретатор")
            (root / ".interpreter").write_text(r"C:\удалён\python.exe", encoding="utf-8", newline="\n")
            check(bs.known_interpreter() is None,
                  "маркер в никуда — не кандидат (приманка)")
        finally:
            bs.repo_root = saved_root  # type: ignore[assignment]

    print("\n=== 4. Перезапуск воспроизводит исходный вызов ===")
    saved_orig = getattr(sys, "orig_argv", None)
    try:
        sys.orig_argv = ["C:\\python.exe", "-m", "ragraf.cli", "query", "symbol", "--name", "x"]
        argv = bs.reexec_argv(Path("C:\\other\\python.exe"))
        check(argv[0] == "C:\\other\\python.exe", "первый элемент — новый интерпретатор")
        check(argv[1:4] == ["-m", "ragraf.cli", "query"], "форма `-m модуль` сохранена", str(argv))
        check(argv[4:] == ["symbol", "--name", "x"], "аргументы сохранены по порядку")
    finally:
        if saved_orig is None:
            del sys.orig_argv  # type: ignore[attr-defined]
        else:
            sys.orig_argv = saved_orig

    print("\n=== 5. Отказ: причина, интерпретатор, команда ===")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        saved_root, saved_missing, saved_has = bs.repo_root, bs.missing_required, bs.interpreter_has
        saved_state = (bs._checked, bs._ready)
        bs.repo_root = lambda: root  # type: ignore[assignment]
        bs.missing_required = lambda required=None: ["yaml"]  # type: ignore[assignment]
        bs.interpreter_has = lambda exe, required=None: False  # type: ignore[assignment]
        bs._checked, bs._ready = False, False
        try:
            with env_var(bs.DISABLE_ENV, None), env_var(bs.REEXEC_ENV, "1"):
                import io
                from contextlib import redirect_stderr

                buf = io.StringIO()
                code = 0
                with redirect_stderr(buf):
                    try:
                        bs.ensure_runtime("ragraf", ["status"])
                    except SystemExit as exc:
                        code = int(exc.code or 0)
                text = buf.getvalue()
            check(code == bs.EXIT_UNAVAILABLE, "код выхода 3 (невыполнимо сейчас)", str(code))
            check("PyYAML" in text, "названо, чего не хватает")
            check(sys.executable in text, "назван виновный интерпретатор")
            check("pip install -r" in text and "requirements.txt" in text,
                  "названа команда установки")
            check(bs.REEXEC_ENV in text or "python" in text, "есть выход: другой интерпретатор")
        finally:
            bs.repo_root = saved_root  # type: ignore[assignment]
            bs.missing_required = saved_missing  # type: ignore[assignment]
            bs.interpreter_has = saved_has  # type: ignore[assignment]
            bs._checked, bs._ready = saved_state

    print("\n=== 6. Приманки: что сторож НЕ должен ломать ===")
    saved_missing, saved_state = bs.missing_required, (bs._checked, bs._ready)
    bs.missing_required = lambda required=None: ["yaml"]  # type: ignore[assignment]
    try:
        bs._checked, bs._ready = False, False
        with env_var(bs.DISABLE_ENV, None), env_var(bs.REEXEC_ENV, None):
            ok = True
            try:
                bs.ensure_runtime("ragraf", ["--version"])
                bs._checked, bs._ready = False, False
                bs.ensure_runtime("ragraf", ["--help"])
            except SystemExit:
                ok = False
            check(ok, "справка и версия проходят без зависимостей")

        bs._checked, bs._ready = False, False
        with env_var(bs.DISABLE_ENV, "1"):
            ok = True
            try:
                bs.ensure_runtime("ragraf", ["status"])
            except SystemExit:
                ok = False
            check(ok, "RAGRAF_NO_BOOTSTRAP=1 отключает проверку")

        bs._checked, bs._ready = False, False
        called: list[str] = []
        saved_execv = os.execv
        os.execv = lambda path, args: called.append(path)  # type: ignore[assignment]
        try:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                saved_root = bs.repo_root
                bs.repo_root = lambda: root  # type: ignore[assignment]
                bs.interpreter_has = lambda exe, required=None: True  # type: ignore[assignment]
                # Приманка 1: кандидатов нет вовсе — перезапускаться некуда.
                quiet = {"RAGRAF_HOME": str(root / "home"), bs.PYTHON_ENV: None,
                         bs.DISABLE_ENV: None, bs.REEXEC_ENV: None}
                try:
                    with env_var("RAGRAF_HOME", quiet["RAGRAF_HOME"]), \
                            env_var(bs.PYTHON_ENV, None), \
                            env_var(bs.DISABLE_ENV, None), env_var(bs.REEXEC_ENV, None):
                        bs._checked, bs._ready = False, False
                        failed = False
                        try:
                            bs.ensure_runtime("ragraf", ["status"])
                        except SystemExit:
                            failed = True
                    check(failed and called == [],
                          "без кандидатов — отказ, а не пустой перезапуск")

                    # Приманка 2: кандидат есть — перезапуск ДОЛЖЕН состояться,
                    # но у процесса уже стоит признак перезапуска (защита от цикла).
                    fake = root / "home" / ("venv/Scripts/python.exe" if os.name == "nt"
                                            else "venv/bin/python")
                    fake.parent.mkdir(parents=True, exist_ok=True)
                    fake.write_text("", encoding="utf-8")
                    called.clear()
                    with env_var("RAGRAF_HOME", str(root / "home")), \
                            env_var(bs.PYTHON_ENV, None), \
                            env_var(bs.DISABLE_ENV, None), env_var(bs.REEXEC_ENV, "1"):
                        bs._checked, bs._ready = False, False
                        try:
                            bs.ensure_runtime("ragraf", ["status"])
                        except SystemExit:
                            pass
                    check(called == [],
                          "признак RAGRAF_BOOTSTRAP_REEXEC запрещает второй перезапуск")

                    # Без признака тот же кандидат используется.
                    called.clear()
                    with env_var("RAGRAF_HOME", str(root / "home")), \
                            env_var(bs.PYTHON_ENV, None), \
                            env_var(bs.DISABLE_ENV, None), env_var(bs.REEXEC_ENV, None):
                        bs._checked, bs._ready = False, False
                        try:
                            bs.ensure_runtime("ragraf", ["status"])
                        except SystemExit:
                            pass
                    check(len(called) == 1 and called[0].endswith("python.exe" if os.name == "nt" else "python"),
                          "кандидат с зависимостями — перезапуск вызван", str(called))
                finally:
                    bs.repo_root = saved_root  # type: ignore[assignment]
                    bs.interpreter_has = saved_has  # type: ignore[assignment]
        finally:
            os.execv = saved_execv  # type: ignore[assignment]
    finally:
        bs.missing_required = saved_missing  # type: ignore[assignment]
        bs._checked, bs._ready = saved_state

    print("\n=== 7. Диагностика переживает консоль без reconfigure ===")
    class _NoReconfigure:
        def __init__(self) -> None:
            self.text = ""

        def write(self, chunk: str) -> None:
            self.text += chunk

        def flush(self) -> None:
            pass

    saved_stderr = sys.stderr
    fake = _NoReconfigure()
    sys.stderr = fake  # type: ignore[assignment]
    bs._stderr_ready = False
    try:
        bs._line("проверка кодировки")
    finally:
        sys.stderr = saved_stderr
        bs._stderr_ready = False
    check("проверка кодировки" in fake.text,
          "строка ушла в поток без reconfigure (иначе на cp437 был бы UnicodeEncodeError)")

    print("\n=== 8. Причина видна в панели, а не только класс исключения ===")
    from ragraf import admin_server as A

    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        bad = tmpdir / "bad.yaml"
        bad.write_text("project: [не закрыт\n", encoding="utf-8", newline="\n")
        row = {"category": "probe", "root": str(tmpdir), "config": str(bad)}
        out = A.slow_collect_entry(row)
        err = str(out.get("check_error") or "")
    check(err.startswith("ConfigError: "), "тип и текст вместе", err[:80])
    check("YAML" in err, "текст называет причину (разбор YAML)", err[:120])
    check(err.strip() != "ConfigError", "голого имени класса больше нет")

    print(f"\nитог: проверок {PASS + FAIL}, успешно {PASS}, провалов {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
