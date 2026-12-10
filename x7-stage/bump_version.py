"""Версия 0.10.0: одно объявление в коде, повторы там, где формат требует."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
OLD, NEW = "0.9.0", "0.10.0"
TODAY = "2026-11-10"


def patch(rel: str, pairs: list[tuple[str, str, str]]) -> None:
    target = ROOT / rel
    text = target.read_bytes().decode("utf-8")
    for old, new, label in pairs:
        count = text.count(old)
        if count != 1:
            print(f"[FAIL] {rel}: {label}: вхождений {count}")
            sys.exit(1)
        text = text.replace(old, new)
        print(f"[ok ] {rel}: {label}")
    target.write_bytes(text.encode("utf-8"))


patch("src/ragraf/__init__.py", [(f'__version__ = "{OLD}"',
                                  f'__version__ = "{NEW}"', "версия пакета")])
patch("community/CITATION.cff", [(f'version: "{OLD}"', f'version: "{NEW}"',
                                  "версия в CITATION")])
patch("plugin/.claude-plugin/plugin.json", [(f'"version": "{OLD}"',
                                             f'"version": "{NEW}"',
                                             "манифест плагина")])
patch(".claude-plugin/marketplace.json", [
    (f'"version": "{OLD}"', f'"version": "{NEW}"', "маркетплейс, запись плагина"),
])
# Второе вхождение в marketplace.json — версия самого каталога.
text = (ROOT / ".claude-plugin" / "marketplace.json").read_bytes().decode("utf-8")
if text.count(f'"version": "{OLD}"') == 1:
    text = text.replace(f'"version": "{OLD}"', f'"version": "{NEW}"', 1)
    (ROOT / ".claude-plugin" / "marketplace.json").write_bytes(text.encode("utf-8"))
    print("[ok ] .claude-plugin/marketplace.json: версия каталога")

patch("community/CHANGELOG.md", [(
    "## [Unreleased]\n\nЭтапы X7 и X8:",
    f"## [Unreleased]\n\n—\n\n## [{NEW}] — {TODAY}\n\nЭтапы X7 и X8:",
    "раздел выпуска",
), (
    "[Unreleased]: сравнение ведётся по коммитам; теги прежних выпусков сняты с публикации\n",
    "[Unreleased]: сравнение ведётся по коммитам; теги прежних выпусков сняты с публикации\n"
    f"[{NEW}]: https://github.com/paulmann/RAGRAF/releases/tag/v{NEW}\n",
    "ссылка версии",
)])

# Версия в плане: документ текущего состояния обязан называть действующую.
patch("docs/00_plan/PLAN.md", [
    ("| версия | **0.5.3** (`src/ragraf/__init__.py:9`) | чтение файла |",
     f"| версия | **{NEW}** (`src/ragraf/__init__.py:9`) | чтение файла |",
     "строка версии в плане"),
    ("| версия | 0.5.6 | `src/ragraf/__init__.py` (строка 9) |",
     f"| версия | {NEW} | `src/ragraf/__init__.py` (строка 9) |",
     "историческая строка версии"),
])
print("[done]")
