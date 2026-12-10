"""Два уточнения: снимок README сверяется и с АКТИВНОЙ ревизией, и с названной.

Почему обе. Названная ревизия доказывает, что подпись под снимком честная:
числа взяты из её записи. Активная — что снимок описывает ТЕКУЩИЙ размер
продукта, а не состояние неизвестной давности (именно на этом README и
разошёлся: 804 / 4 771 / 61 080 против 810 / 4 814 / 62 162).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
CHECKER = ROOT / "tools/Invoke-ProjectDoctrine.ps1"

OLD = """                    if ($statedFiles -ne [int]$revRow.files -or $statedNodes -ne [int]$revRow.nodes -or $statedEdges -ne [int]$revRow.edges) {
                        $problems.Add("README называет для $($revRow.rev_id) $statedFiles файлов, $statedNodes узлов и $statedEdges рёбер, а в записи ревизии $($revRow.files) / $($revRow.nodes) / $($revRow.edges)")
                    }
"""

NEW = """                    if ($statedFiles -ne [int]$revRow.files -or $statedNodes -ne [int]$revRow.nodes -or $statedEdges -ne [int]$revRow.edges) {
                        $problems.Add("README называет для $($revRow.rev_id) $statedFiles файлов, $statedNodes узлов и $statedEdges рёбер, а в записи ревизии $($revRow.files) / $($revRow.nodes) / $($revRow.edges)")
                    }
                    # И активная ревизия обязана иметь те же числа: подпись под
                    # снимком может быть честной, а сам снимок — описывать размер
                    # продукта месячной давности.
                    $rawActive = & $python.Source $snapshotTool 2>&1
                    $activeRow = $null
                    try { $activeRow = ($rawActive | Out-String) | ConvertFrom-Json } catch { $activeRow = $null }
                    if (-not $activeRow -or -not $activeRow.PSObject.Properties['rev_id']) {
                        $problems.Add('активная ревизия не прочитана: сверить снимок README с текущим состоянием нечем')
                    }
                    elseif ($statedFiles -ne [int]$activeRow.files -or $statedNodes -ne [int]$activeRow.nodes -or $statedEdges -ne [int]$activeRow.edges) {
                        $problems.Add("README публикует $statedFiles файлов, $statedNodes узлов и $statedEdges рёбер, а активная ревизия $($activeRow.rev_id) — $($activeRow.files) / $($activeRow.nodes) / $($activeRow.edges): снимок описывает не текущее состояние")
                    }
"""

# README: снимок приведён к активной ревизии rev-0285.
README_OLD = ("собственный индекс RAGRAF на ревизии rev-0284 — 810 файлов, 4 814 узла и "
              "62 162 ребра")
README_NEW = ("собственный индекс RAGRAF на ревизии rev-0285 — 814 файлов, 4 823 узла и "
              "62 466 рёбер")


def main() -> int:
    text = CHECKER.read_text(encoding="utf-8")
    if text.count(OLD) != 1:
        print(f"ОТКАЗ: блок сверки встречается {text.count(OLD)} раз")
        return 1
    CHECKER.write_bytes(text.replace(OLD, NEW).encode("utf-8"))
    print("  чекер: снимок README сверяется и с активной ревизией")

    readme = ROOT / "README.md"
    doc = readme.read_text(encoding="utf-8")
    if doc.count(README_OLD) != 1:
        print(f"ОТКАЗ: снимок README встречается {doc.count(README_OLD)} раз")
        return 1
    readme.write_bytes(doc.replace(README_OLD, README_NEW).encode("utf-8"))
    print("  README.md: снимок приведён к rev-0285 (814 / 4 823 / 62 466)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
