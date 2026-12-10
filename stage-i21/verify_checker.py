# -*- coding: utf-8 -*-
"""Краснота 33-й проверки НА УРОВНЕ ЧЕКЕРА: три порчи, каждая — ровно одна.

Инструмент проверен отдельно (`verify_corruptions.py`); здесь проверяется то,
что видит человек, запустивший чекер: `checks: 1, errors: 1` и названный файл.
После каждой порчи — откат и повторный прогон: снова PASS.

Запуск: python stage-i21/verify_checker.py --sandbox <каталог>
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_corruptions as cases  # noqa: E402 - модуль этапа рядом

LIVE = cases.LIVE


def run_check(sandbox: Path) -> tuple[int, str]:
    result = subprocess.run(
        ["pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-File",
         str(sandbox / "tools/Invoke-ProjectDoctrine.ps1"), "-Only", "Translation"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return result.returncode, result.stdout + result.stderr


def errors_of(output: str) -> int:
    match = re.search(r"checks:\s*\d+.*?errors:\s*(\d+)", output)
    return int(match.group(1)) if match else -1


def translate(text: str) -> str:
    if not text:
        return ""
    code = int(text, 16)
    return chr(code)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sandbox", required=True)
    args = ap.parse_args()
    sandbox = Path(args.sandbox)

    code, output = run_check(sandbox)
    healthy = code == 0 and errors_of(output) == 0
    print(f"до порч: код {code}, errors {errors_of(output)} — {'PASS' if healthy else 'НЕ PASS'}")
    if not healthy:
        print(output[-2000:])
        return 1

    chosen = [
        ("шапка без признака неполноты (README.de.md)", cases.DE, cases.corrupt_header),
        ("зеркало разошлось на строку (README.ru.md)", cases.RU, cases.corrupt_mirror),
        ("возвращена ссылка docs/ru/** (README.es.md)", cases.ES, cases.corrupt_docsru),
    ]

    problems = 0
    for title, relative, mutate in chosen:
        mutate(sandbox)
        code, output = run_check(sandbox)
        failed = errors_of(output) == 1 and code == 1
        named = relative in output
        print(f"порча «{title}»: код {code}, errors {errors_of(output)}, "
              f"файл назван = {named} — {'КРАСНО ОДНОЙ' if failed and named else 'НЕ ТАК'}")
        for line in output.splitlines():
            if "FAIL" in line or "translation" in line.lower():
                print("   " + line.strip()[:200])
        if not (failed and named):
            print(output[-2000:])
            problems += 1
        shutil.copy2(LIVE / relative, sandbox / relative)
        code, output = run_check(sandbox)
        if code != 0 or errors_of(output) != 0:
            print(f"   откат не вернул PASS: код {code}, errors {errors_of(output)}")
            problems += 1

    print(f"итог: порч {len(chosen)}, отклонений {problems}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
