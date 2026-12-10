# -*- coding: utf-8 -*-
"""Доказательство красноты проверки: порчи в песочнице, по одной.

Каждая порча обязана дать РОВНО одну находку и код 1: свойство, которое она
нарушает, одно, и проверка не должна пересчитывать один дефект дважды. После
каждой порчи — откат (файл возвращается копией из живого дерева) и повторный
прогон: дерево снова зелёное. Пробный пустой вход обязан дать провал и
«осмотрено: 0».

Запуск: python stage-i21/verify_corruptions.py --sandbox <каталог>
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
TOOL = "tools/check_translations.py"

DE = "community/README.de.md"
ES = "community/README.es.md"
HI = "community/README.hi.md"
ZH = "community/README.zh.md"
RU = "community/README.ru.md"


def run_tool(root: Path) -> tuple[int, list[str], str]:
    result = subprocess.run(
        [sys.executable, str(root / TOOL), "--root", str(root)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    lines = [line for line in result.stdout.splitlines() if line.startswith("FAIL:")]
    return result.returncode, lines, result.stdout


def corrupt_header(root: Path) -> None:
    """Убрать из шапки немецкого перевода примечание о неполноте целиком."""
    path = root / DE
    lines = path.read_text(encoding="utf-8").splitlines()
    kept = [line for line in lines if "Diese Übersetzung ist unvollständig" not in line]
    assert len(kept) == len(lines) - 1, "шапка не найдена ровно один раз"
    path.write_bytes(("\n".join(kept) + "\n").encode("utf-8"))


def corrupt_gaps(root: Path) -> None:
    """Оставить в шапке один недостающий пункт вместо перечня."""
    path = root / DE
    lines = path.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        if "Diese Übersetzung ist unvollständig" in line:
            lines[index] = (
                "> **Diese Übersetzung ist unvollständig.** Es fehlen die Lizenzstufen. "
                "Der vollständige Text steht in [`README.md`](README.md)."
            )
            break
    else:
        raise AssertionError("шапка не найдена")
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def corrupt_mirror(root: Path) -> None:
    """Разойтись с основным документом на одну строку."""
    path = root / RU
    lines = path.read_text(encoding="utf-8").splitlines()
    target = next(
        index for index, line in enumerate(lines)
        if index > 40 and line.startswith("## ")
    )
    lines[target + 1] = lines[target + 1] + " (правка в зеркале, которой нет в README.md)"
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def corrupt_docsru(root: Path) -> None:
    """Вернуть ссылку на путь, которого в поставке нет (текст — не русский)."""
    path = root / ES
    text = path.read_text(encoding="utf-8")
    text = text + "\nArchitecture: [`ARCHITECTURE.md`](docs/ru/02_architecture/ARCHITECTURE.md)\n"
    path.write_bytes(text.encode("utf-8"))


def corrupt_link(root: Path) -> None:
    """Сослаться на файл, которого в поставке нет, — в одном месте."""
    path = root / ZH
    text = path.read_text(encoding="utf-8")
    assert "(ROADMAP.md)" in text, "ссылка на ROADMAP.md не найдена"
    path.write_bytes(text.replace("(ROADMAP.md)", "(ROADMAP-OLD.md)", 1).encode("utf-8"))


def corrupt_placeholder(root: Path) -> None:
    """Вернуть русский заполнитель команды внутрь блока команд."""
    path = root / HI
    lines = path.read_text(encoding="utf-8").splitlines()
    started = False
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```"):
            if not started:
                started = True
                continue
            started = False
            if index > 150:
                lines.insert(index, "ragraf -p <конфиг> selftest")
                break
    else:
        raise AssertionError("закрывающий блок команд не найден")
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def corrupt_cyrillic(root: Path) -> None:
    """Вставить кириллицу вне ярлыка «Русский»."""
    path = root / ZH
    text = path.read_text(encoding="utf-8")
    text = text + "\nЭто строка на русском, которой в переводе быть не должно.\n"
    path.write_bytes(text.encode("utf-8"))


CASES = {
    "шапка без признака неполноты": (DE, corrupt_header),
    "шапка называет один недостающий пункт": (DE, corrupt_gaps),
    "зеркало разошлось на одну строку": (RU, corrupt_mirror),
    "возвращена ссылка docs/ru/**": (ES, corrupt_docsru),
    "ссылка на несуществующий файл поставки": (ZH, corrupt_link),
    "русский заполнитель в блоке команд": (HI, corrupt_placeholder),
    "кириллица вне ярлыка": (ZH, corrupt_cyrillic),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sandbox", required=True)
    args = ap.parse_args()
    root = Path(args.sandbox)

    # Инструмент обновляется из рабочего каталога этапа: проверяется тот самый
    # файл, который пойдёт в поставку.
    shutil.copy2(Path(__file__).with_name("check_translations.py"), root / TOOL)

    code, failures, output = run_tool(root)
    if code != 0 or failures:
        print(f"до порч: код {code}, находок {len(failures)} — КРАСНО, дальше проверять нечего")
        print(output)
        return 1
    print("до порч: код 0, находок 0 — зелено")

    problems = 0
    for title, (relative, mutate) in CASES.items():
        mutate(root)
        code, failures, output = run_tool(root)
        ok = code == 1 and len(failures) == 1
        print(f"порча «{title}»: код {code}, находок {len(failures)} — "
              f"{'красно ровно одна' if ok else 'НЕ ТАК'}")
        for line in failures:
            print("   " + line)
        if not ok:
            print(output)
            problems += 1
        shutil.copy2(LIVE / relative, root / relative)
        code, failures, _ = run_tool(root)
        if code != 0 or failures:
            print(f"   откат не вернул зелень: код {code}, находок {len(failures)}")
            problems += 1

    empty = Path(tempfile.mkdtemp(prefix="ragraf-i21-empty-"))
    (empty / "tools").mkdir()
    shutil.copy2(root / TOOL, empty / TOOL)
    code, failures, output = run_tool(empty)
    zero_ok = code == 1 and "осмотрено: 0" in output
    print(f"пустой вход: код {code}, находок {len(failures)}, «осмотрено: 0» = "
          f"{'осмотрено: 0' in output} — {'провал как надо' if zero_ok else 'НЕ ТАК'}")
    for line in failures:
        print("   " + line)
    if not zero_ok:
        problems += 1
    shutil.rmtree(empty, ignore_errors=True)

    print(f"итог: порч {len(CASES)}, отклонений {problems}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
