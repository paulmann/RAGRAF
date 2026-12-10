# -*- coding: utf-8 -*-
"""Выпуск 0.11.0 в публикуемом дереве: объявления версии, CHANGELOG, README-бейджи.

Правило: историю не переписываем — прежние записи CHANGELOG остаются как есть,
меняются только ОБЪЯВЛЕНИЯ действующей версии и добавляется раздел выпуска.
"""
import pathlib
import sys

NL = chr(10)
ROOT = pathlib.Path(".").resolve()
OLD, NEW, TODAY = "0.10.0", "0.11.0", "2026-11-10"


def patch(rel: str, pairs: list[tuple[str, str, str]], *, expect: int = 1) -> None:
    target = ROOT / rel
    text = target.read_text(encoding="utf-8")
    for old, new, label in pairs:
        count = text.count(old)
        if count != expect:
            print(f"[FAIL] {rel}: {label}: вхождений {count}, ожидалось {expect}")
            sys.exit(1)
        text = text.replace(old, new)
        print(f"[ok ] {rel}: {label}")
    target.write_text(text, encoding="utf-8", newline=NL)


# 1. Объявления версии.
patch("src/ragraf/__init__.py", [(f'__version__ = "{OLD}"', f'__version__ = "{NEW}"',
                                 "версия пакета")])
patch("CITATION.cff", [(f'version: "{OLD}"', f'version: "{NEW}"', "версия в CITATION")])
patch("plugin/.claude-plugin/plugin.json", [(f'"version": "{OLD}"', f'"version": "{NEW}"',
                                            "манифест плагина")])
patch(".claude-plugin/marketplace.json", [(f'"version": "{OLD}"', f'"version": "{NEW}"',
                                          "маркетплейс, обе записи")], expect=2)
patch("docs/00_plan/PLAN.md", [
    (f"| версия | **{OLD}** (`src/ragraf/__init__.py:9`) | чтение файла |",
     f"| версия | **{NEW}** (`src/ragraf/__init__.py:9`) | чтение файла |",
     "строка версии плана"),
])
patch("tools/check_line_refs.py", [
    (f'dict(doc="docs/00_plan/PLAN.md", anchor="| версия | **{OLD}**"',
     f'dict(doc="docs/00_plan/PLAN.md", anchor="| версия | **{NEW}**"',
     "якорь проверки ссылок"),
])

# 2. Статус в ROADMAP: версия и замер поверхности.
patch("ROADMAP.md", [
    ("> **Status 10.11.2026 — version 0.10.0.** Measured surface: **76** facade operations, **83** MCP tools,",
     f"> **Status 10.11.2026 — version {NEW}.** Measured surface: **79** facade operations, **86** MCP tools,",
     "строка статуса"),
])

# 3. Подписи к картинке README (6 языков): они были рассинхронизированы — 83 и 84.
badge = {"README.md": "84 MCP tools", "README.ru.md": "84 инструмента MCP"}
for name in ("README.md", "README.ru.md", "README.de.md", "README.es.md", "README.zh.md",
             "README.hi.md"):
    path = ROOT / name
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    changed = False
    for index, line in enumerate(lines):
        if line.startswith("![RAGRAF"):
            for marker in ("84 MCP tools", "84 инструмента MCP", "83 MCP-Werkzeuge",
                           "83 herramientas MCP", "83 个 MCP 工具", "83 MCP टूल",
                           "83 MCP tools"):
                if marker in line:
                    head = marker.split()[0]
                    lines[index] = line.replace(marker, marker.replace(head, "86", 1))
                    changed = True
                    break
    if changed:
        path.write_text("".join(lines), encoding="utf-8", newline=NL)
        print(f"[ok ] {name}: подпись картинки → 86")
    else:
        print(f"[-- ] {name}: подпись не тронута")

# 4. CHANGELOG: раздел X21 (его не было — правка прошлого этапа не дошла до файла) и
#    закрытие версии.
chang = ROOT / "CHANGELOG.md"
text = chang.read_text(encoding="utf-8")
anchor = "## [Unreleased]" + NL + NL + "### Added — что изменилось с выпуска, в машинном виде (X20)"
if text.count(anchor) != 1:
    sys.exit("CHANGELOG: якорь [Unreleased] не найден один раз")
x21 = ("### Added — отчёт выпуска внутри поставки (X21)" + NL + NL
       + "- **`RELEASE-REPORT.md` — артефакт поставки**: собирается из того же" + NL
       + "  `ops_pins.json`, что лежит рядом, поэтому не может ему противоречить;" + NL
       + "  версия, состояния пинов, поведение, вердикт и (при `--previous`) раздел" + NL
       + "  «что изменилось»." + NL
       + "- **`gate_release.check_report_artifact`**: отчёт обязан совпадать с набором" + NL
       + "  по байтам; подмена версии или вердикта — блокировка. Отчёт, лежащий в" + NL
       + "  сборке без объявления в `artifacts`, — тоже блокировка." + NL
       + "- **`checksums.sha256` покрывает артефакты**: отчёт и `ops_pins.json` входят" + NL
       + "  в суммы." + NL
       + "- `build_release.py --previous` — прошлый выпуск для раздела «что изменилось»;" + NL
       + "  состояние выпуска считается в одном месте (`tools/release/release_report.py`)." + NL
       + "- `tests/test_release_gate.py` — 40 → **51 проверка**." + NL + NL)
text = text.replace(anchor, x21 + anchor)
# Закрытие версии: содержимое Unreleased становится разделом 0.11.0.
head = "## [Unreleased]" + NL + NL
if text.count(head) != 1:
    sys.exit("CHANGELOG: заголовок Unreleased не найден один раз")
text = text.replace(head, "## [Unreleased]" + NL + NL + "—" + NL + NL
                    + f"## [{NEW}] — {TODAY}" + NL + NL)
link_anchor = "[Unreleased]: сравнение ведётся по коммитам"
if text.count(link_anchor) != 1:
    sys.exit("CHANGELOG: ссылочное определение Unreleased не найдено один раз")
lines = text.splitlines(keepends=True)
for index, line in enumerate(lines):
    if line.startswith(link_anchor):
        lines.insert(index + 1,
                     f"[{NEW}]: https://github.com/paulmann/RAGRAF/releases/tag/v{NEW}" + NL)
        break
chang.write_text("".join(lines), encoding="utf-8", newline=NL)
print("[ok ] CHANGELOG.md: раздел X21 и выпуск 0.11.0")
