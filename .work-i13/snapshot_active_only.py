"""Снимок README: сверка с АКТИВНОЙ ревизией, без подписи «на ревизии rev-XXXX».

Причина измерена: ротация оставляет в таблице `rev` только последние ревизии
(из rev-0282…rev-0287 в базе остались три), поэтому подпись «на ревизии
rev-0286» переживает два пересбора, и дальше сверять нечего — проверка начала бы
падать на честной подписи. Активная ревизия есть всегда, и её числа — это
текущий размер продукта.

Заодно снимается вечная гонка «правка README → переиндексация → новая ревизия →
подпись устарела»: числа сравниваются с текущей записью, а не с меткой.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
CHECKER = ROOT / "tools/Invoke-ProjectDoctrine.ps1"
TEST = ROOT / "tests/test_quality_loop.py"
README = ROOT / "README.md"

CHECKER_START = "    # Снимок индекса в README — против ЗАПИСИ РЕВИЗИИ, а не против литерала."
CHECKER_END = "    # Бюджет инструкций агента: заявление в AGENTS.md сравнивается с ФАКТИЧЕСКИМ"

CHECKER_BLOCK = '''    # Снимок индекса в README — против АКТИВНОЙ записи ревизии, а не литерала.
    # Измеренный дефект (25.10.2026): README называл 804 файла, 4 771 узел и
    # 61 080 рёбер при фактических 810 / 4 814 / 62 162, а пометка «сверены
    # 25.10.2026» выдавала прошлое состояние за измерение текущего.
    #
    # Почему сверка идёт с активной ревизией, а не с названной в документе:
    # ротация оставляет в таблице `rev` только последние ревизии (замер: из
    # rev-0282…rev-0287 осталось три), поэтому подпись «на ревизии rev-XXXX»
    # переживает два пересбора, и сверять становится не с чем. Активная запись
    # есть всегда, и её числа — это и есть текущий размер продукта.
    $readmeForSnapshot = Join-Path $script:ProjectRoot 'README.md'
    if (Test-Path -LiteralPath $readmeForSnapshot) {
        $examined++
        $readmeText = (Get-ProjectText $readmeForSnapshot) -replace [char]0x00A0, ' '
        $snapshot = [regex]::Match($readmeText, 'индекс RAGRAF — ([\\d ]+?)\\s*файл\\w*,\\s*([\\d ]+?)\\s*узл\\w*\\s+и\\s+([\\d ]+?)\\s*р[её]б\\w*')
        if (-not $snapshot.Success) {
            $problems.Add('README не называет размеры собственного индекса: снимок нельзя сверить с фактом, а значит он не измерение')
        }
        else {
            $snapshotTool = Join-Path $script:ProjectRoot 'tools/rev_snapshot.py'
            $python = Get-Command python -ErrorAction SilentlyContinue
            if (-not (Test-Path -LiteralPath $snapshotTool) -or -not $python) {
                $problems.Add('нет tools/rev_snapshot.py или python: размеры индекса в README сверить не с чем')
            }
            else {
                $rawActive = & $python.Source $snapshotTool 2>&1
                $activeRow = $null
                try { $activeRow = ($rawActive | Out-String) | ConvertFrom-Json } catch { $activeRow = $null }
                if (-not $activeRow -or -not $activeRow.PSObject.Properties['rev_id']) {
                    $problems.Add('активная ревизия не прочитана: сверить снимок README с текущим состоянием нечем')
                }
                else {
                    $statedFiles = [int](($snapshot.Groups[1].Value) -replace '\\s', '')
                    $statedNodes = [int](($snapshot.Groups[2].Value) -replace '\\s', '')
                    $statedEdges = [int](($snapshot.Groups[3].Value) -replace '\\s', '')
                    if ($statedFiles -ne [int]$activeRow.files -or $statedNodes -ne [int]$activeRow.nodes -or $statedEdges -ne [int]$activeRow.edges) {
                        $problems.Add("README публикует $statedFiles файлов, $statedNodes узлов и $statedEdges рёбер, а активная ревизия $($activeRow.rev_id) — $($activeRow.files) / $($activeRow.nodes) / $($activeRow.edges): снимок описывает не текущее состояние")
                    }
                }
            }
        }
    }

'''

TEST_START = "    # 12.4 Снимок индекса в README"
TEST_END = "    # 12.5 Объявленная норма копий"

TEST_BLOCK = '''    # 12.4 Снимок индекса в README не расходится с записью ревизии. Измеренный
    # дефект (25.10.2026): документ называл 804 файла, 4 771 узел и 61 080 рёбер
    # при фактических 810 / 4 814 / 62 162 и помечал это «сверено 25.10.2026»,
    # то есть выдавал прошлое состояние за измерение. Числа сверяются с АКТИВНОЙ
    # записью ревизии: ротация оставляет в таблице `rev` только последние
    # ревизии, поэтому подпись «на ревизии rev-XXXX» проверяема лишь два пересбора.
    readme_text = (REPO / "README.md").read_text(encoding="utf-8").replace("\\u00a0", " ")
    snapshot = re.search(r"индекс RAGRAF — ([\\d ]+?)\\s*файл\\w*,\\s*([\\d ]+?)\\s*узл\\w*"
                         r"\\s+и\\s+([\\d ]+?)\\s*р[её]б\\w*", readme_text)
    check(snapshot is not None,
          "README называет размеры собственного индекса")
    snapshot_tool = REPO / "tools" / "rev_snapshot.py"
    check(snapshot_tool.is_file(),
          "есть tools/rev_snapshot.py: размеры индекса берутся из записи ревизии")
    if snapshot and snapshot_tool.is_file():
        stated = [int(part.replace(" ", "")) for part in snapshot.groups()[:3]]
        done = subprocess.run([sys.executable, str(snapshot_tool)],
                              capture_output=True, text=True, encoding="utf-8")
        try:
            rev_payload = json.loads(done.stdout)
        except json.JSONDecodeError:
            rev_payload = {}
        actual = [rev_payload.get("files"), rev_payload.get("nodes"), rev_payload.get("edges")]
        check(done.returncode == 0 and None not in actual,
              f"активная ревизия {rev_payload.get('rev_id')} читается из базы графа",
              done.stdout.strip()[:120])
        check(actual == stated,
              f"снимок в README совпадает с активной ревизией {rev_payload.get('rev_id')}",
              f"документ {stated}, запись {actual}")

'''

README_OLD = ("собственный индекс RAGRAF на ревизии rev-0286 — 814 файлов, 4 823 узла и "
              "62 468 рёбер (снимок сверяется с записью ревизии проверкой "
              "`Test-DocumentedNumbers`; действующие числа — "
              "`python tools/ragraf.py -p config/ragraf.yaml status`).")
README_NEW = ("собственный индекс RAGRAF — 814 файлов, 4 823 узла и 62 468 рёбер "
              "(снимок сверяется с активной записью ревизии проверкой "
              "`Test-DocumentedNumbers`; действующие числа — "
              "`python tools/ragraf.py -p config/ragraf.yaml status`).")


def replace_span(path: Path, start: str, end: str, block: str) -> None:
    text = path.read_text(encoding="utf-8")
    first = text.find(start)
    second = text.find(end, first + 1) if first >= 0 else -1
    if first < 0 or second < 0:
        raise SystemExit(f"ОТКАЗ {path.name}: границы блока не найдены ({first}, {second})")
    path.write_bytes((text[:first] + block + text[second:]).encode("utf-8"))


def main() -> int:
    replace_span(CHECKER, CHECKER_START, CHECKER_END, CHECKER_BLOCK)
    print("  чекер: снимок сверяется с активной ревизией")
    replace_span(TEST, TEST_START, TEST_END, TEST_BLOCK)
    print("  tests/test_quality_loop.py: свойство 12.4 переписано")

    text = README.read_text(encoding="utf-8")
    if text.count(README_OLD) != 1:
        print(f"ОТКАЗ README: снимок встречается {text.count(README_OLD)} раз")
        return 1
    README.write_bytes(text.replace(README_OLD, README_NEW).encode("utf-8"))
    print("  README.md: подпись ревизии снята, числа сверяются с активной записью")
    return 0


if __name__ == "__main__":
    sys.exit(main())
