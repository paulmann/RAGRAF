# -*- coding: utf-8 -*-
"""Показать все вхождения блока «Facade(...) … if not rev:» в cli.py."""

from __future__ import annotations

from pathlib import Path

CLI = Path(r"C:\AutoClaw\RAGRAF\src\ragraf\cli.py")


def main() -> int:
    lines = CLI.read_text(encoding="utf-8").splitlines()
    head = [i for i, line in enumerate(lines, 1)
            if line.strip().startswith('facade = Facade(cfg, tool="cli"')]
    print("Facade(cfg, tool=\"cli\" ...):", head)
    guard = [i for i, line in enumerate(lines, 1) if line.strip() == "if not rev:"]
    print("if not rev::", guard)
    for number in head:
        print(f"--- контекст около {number}")
        for k in range(number - 3, number + 12):
            if 1 <= k <= len(lines):
                print(f"  {k}: {lines[k - 1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
