"""Гейт чисел поверхности покрывает документы живого дерева."""
from __future__ import annotations

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from ragraf import surface  # noqa: E402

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


def main() -> int:
    print("=" * 70)
    print("ПОКРЫТИЕ ГЕЙТА ЧИСЕЛ ПОВЕРХНОСТИ")
    print("=" * 70)
    doctrine = (REPO / "tools" / "Invoke-ProjectDoctrine.ps1").read_text(encoding="utf-8")
    required = [
        ("docs/AGENTS-context.md", "операций фасада (AGENTS-context)"),
        ("docs/03_implementation/INTEGRATION.md", "инструментов MCP (INTEGRATION)"),
        ("docs/03_implementation/HARNESS_INTEGRATION.md", "инструментов MCP (HARNESS)"),
        ("docs/skills/ragraf-core/SKILL.md", "инструментов MCP (SKILL)"),
        ("docs/skills/ragraf-core/reference/operations.md", "инструментов MCP (operations)"),
        ("docs/03_implementation/AUTOCLAW_INTEGRATION.md", "операций фасада (AUTOCLAW)"),
        ("docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md", "инструментов MCP (AGENTS_SETUP)"),
        ("docs/05_article/RAGRAF_ARTICLE.md", "операций фасада (article)"),
        ("plugin/skills/ragraf-core/reference/operations.md", "операций фасада (plugin operations)"),
    ]
    for path, label in required:
        check(path in doctrine and label in doctrine,
              f"доктрина проверяет {path}")
    raw = surface.collect(REPO)
    counts = raw.get("counts") or raw
    check(counts["ops"] == 131 and counts["tools"] == 138
          and counts["cli"] == 28,
          "surface.collect: 131 операций, 138 инструментов, 28 подкоманд",
          str(counts))
    docs = {
        "docs/AGENTS-context.md": (str(counts["ops"]), str(counts["tools"])),
        "docs/03_implementation/HARNESS_INTEGRATION.md": (str(counts["ops"]), str(counts["tools"])),
        "docs/skills/ragraf-core/SKILL.md": (str(counts["ops"]), str(counts["tools"])),
        "docs/skills/ragraf-core/reference/operations.md": (str(counts["ops"]), str(counts["tools"])),
        "docs/03_implementation/AUTOCLAW_INTEGRATION.md": (str(counts["ops"]), str(counts["tools"])),
        "docs/03_implementation/AGENTS_SETUP_AND_CAPABILITIES.md": (str(counts["ops"]), str(counts["tools"])),
        "plugin/skills/ragraf-core/reference/operations.md": (str(counts["ops"]), str(counts["tools"])),
    }
    for path, (ops, tools) in docs.items():
        text = (REPO / path).read_text(encoding="utf-8")
        check(ops in text and tools in text,
              f"{path}: числа {ops}/{tools} совпадают с кодом")
    integration = (REPO / "docs/03_implementation/INTEGRATION.md").read_text(
        encoding="utf-8")
    check(str(counts["tools"]) in integration,
          f"docs/03_implementation/INTEGRATION.md: число {counts['tools']} совпадает с кодом")
    article = (REPO / "docs/05_article/RAGRAF_ARTICLE.md").read_text(
        encoding="utf-8")
    check(f"Фасад: {counts['ops']} операций" in article,
          f"docs/05_article/RAGRAF_ARTICLE.md: число {counts['ops']} совпадает с кодом")
    check("$problems.Add" in doctrine and "Test-DocumentedNumbers" in doctrine,
          "расхождение остаётся ошибкой проверки, не предупреждением")
    print("-" * 70)
    print(f"проверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
