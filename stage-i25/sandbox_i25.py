# -*- coding: utf-8 -*-
"""Песочница этапа И25: копия нужных частей дерева, правки и проверка ДО боевого прогона.

Песочница собирается копией ЖИВОГО дерева по списку частей: проверка ссылок
разрешает их против состава поставки из манифеста, а манифест описывает пути
живого дерева (`community/README.hi.md`). В собранном дереве переводы лежат
в корне, и те же правила нашли бы «файла нет» там, где он есть.

Приманки: остальные четыре перевода (ru, de, es — полные; zh — частичный) и
`community/README.zh.md` в частности остаются в песочнице нетронутыми — правка
одного языка не должна менять состояние другого.

Запуск: python sandbox_i25.py [--keep]
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
PROJECT = LIVE / "config" / "ragraf.yaml"
SANDBOX = LIVE / ".ragraf" / "ragraf-i25-sandbox"
PARTS = [
    "community",
    "docs",
    "assets",
    "bench",
    "examples",
    "tools",
    "src",
    "README.md",
    "LICENSE",
    "NOTICE",
    "CLA.md",
    "SUPPORT.md",
    "pyproject.toml",
]


def build() -> None:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    SANDBOX.mkdir(parents=True)
    for part in PARTS:
        origin = LIVE / part
        if not origin.exists():
            raise SystemExit(f"ОТКАЗ: в живом дереве нет {part}")
        target = SANDBOX / part
        if origin.is_dir():
            shutil.copytree(origin, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(origin, target)


def run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=False)


def check(root: Path, strict: bool = False) -> tuple[int, list[str], str]:
    command = [sys.executable, str(root / "tools" / "check_translations.py"),
               "--root", str(root), "--project", str(PROJECT)]
    if strict:
        command.append("--strict")
    done = run(command)
    text = (done.stdout or "") + (done.stderr or "")
    failures = [l.strip() for l in text.splitlines() if l.startswith("FAIL: ")]
    return done.returncode, failures, text


def main() -> int:
    build()
    print(f"песочница: {SANDBOX}")
    here = Path(__file__).resolve().parent

    code, failures, text = check(SANDBOX)
    examined = re.search(r"осмотрено: (\d+)", text)
    print(f"[до правки] код {code}, находок {len(failures)}, наблюдений "
          f"{examined.group(1) if examined else '?'}")
    print(f"  hi: {'полный' if 'community/README.hi.md\nсостояние: partial' not in text else 'частичный'}")

    done = run([sys.executable, str(here / "apply_i25.py"), "--root", str(SANDBOX)])
    print("--- apply ---")
    print((done.stdout or "").strip())
    if done.returncode != 0:
        print("ОТКАЗ: правка в песочнице не применилась")
        return 1

    code, failures, text = check(SANDBOX)
    examined = re.search(r"осмотрено: (\d+)", text)
    print(f"[после правки] код {code}, находок {len(failures)}, наблюдений "
          f"{examined.group(1) if examined else '?'}")
    for line in failures:
        print("   ", line[:200])
    for line in [l for l in text.splitlines() if l.startswith("WARN: ")]:
        print("   ", line[:200])
    print("--- приманки ---")
    zh = (SANDBOX / "community" / "README.zh.md").read_bytes()
    live_zh = (LIVE / "community" / "README.zh.md").read_bytes()
    print(f"  README.zh.md не изменён: {zh == live_zh}")
    for name in ("README.ru.md", "README.de.md", "README.es.md"):
        same = (SANDBOX / "community" / name).read_bytes() == (LIVE / "community" / name).read_bytes()
        print(f"  {name} не изменён: {same}")
    return 0 if code == 0 and not failures else 1


if __name__ == "__main__":
    sys.exit(main())
