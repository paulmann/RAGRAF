"""Свойства ПРОМТ-И13 в tests/test_quality_loop.py, раздел 12.

Три свойства, по одному на каждый долг этапа:
  12.4 снимок индекса в README не расходится с записью ревизии;
  12.5 у каждой объявленной нормы копий названа причина;
  12.6 ссылки «файл:строка» ведут в свой объект.

Проверки не переписывают разбор: инструменты `tools/rev_snapshot.py` и
`tools/check_line_refs.py` отвечают за него, тест зовёт их и требует нуля
находок. Две реализации одного правила разошлись бы — в этом проекте так было.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
TEST = ROOT / "tests/test_quality_loop.py"

OLD_IMPORT = "import shutil\nimport sys\nimport tempfile\n"
NEW_IMPORT = "import shutil\nimport subprocess\nimport sys\nimport tempfile\n"

BLOCK = '''
    # 12.4 Снимок индекса в README не расходится с записью ревизии. Измеренный
    # дефект (25.10.2026): документ называл 804 файла, 4 771 узел и 61 080 рёбер
    # при фактических 810 / 4 814 / 62 162 и помечал это «сверено 25.10.2026»,
    # то есть выдавал прошлое состояние за измерение. Числа сверяются с записью
    # ревизии, а не с литералом в тесте.
    readme_text = (REPO / "README.md").read_text(encoding="utf-8").replace("\\u00a0", " ")
    snapshot = re.search(r"на ревизии\\s+(rev-\\d+)\\s*—\\s*([\\d ]+?)\\s*файл\\w*,\\s*"
                         r"([\\d ]+?)\\s*узл\\w*\\s+и\\s+([\\d ]+?)\\s*ребр", readme_text)
    check(snapshot is not None,
          "README называет ревизию вместе с размерами собственного индекса")
    snapshot_tool = REPO / "tools" / "rev_snapshot.py"
    check(snapshot_tool.is_file(),
          "есть tools/rev_snapshot.py: размеры индекса берутся из записи ревизии")
    if snapshot and snapshot_tool.is_file():
        rev_id = snapshot.group(1)
        stated = [int(part.replace(" ", "")) for part in snapshot.groups()[1:]]
        done = subprocess.run([sys.executable, str(snapshot_tool), "--rev", rev_id],
                              capture_output=True, text=True, encoding="utf-8")
        try:
            rev_payload = json.loads(done.stdout)
        except json.JSONDecodeError:
            rev_payload = {}
        actual = [rev_payload.get("files"), rev_payload.get("nodes"), rev_payload.get("edges")]
        check(done.returncode == 0 and None not in actual,
              f"запись ревизии {rev_id} читается из базы графа", done.stdout.strip()[:120])
        check(actual == stated,
              f"снимок в README для {rev_id} совпадает с записью ревизии",
              f"документ {stated}, запись {actual}")

    # 12.5 Объявленная норма копий — это разрешение, и оно не бывает без причины:
    # иначе объявлением можно спрятать копию исходника рядом с рабочим файлом.
    # Свойство проверяет не текст нормы, а её полноту: каталог есть в дереве,
    # образец непустой, причина названа словами.
    rules = re.findall(r"@\\{ Dir = '([^']+)'; Pattern = '([^']+)';\\s*Reason = '([^']*)' \\}",
                       checker_text, re.S)
    check(len(rules) >= 1, "объявленные нормы копий найдены в чекере", str(len(rules)))
    for rule_dir, rule_pattern, rule_reason in rules:
        check((REPO / rule_dir).is_dir(),
              f"каталог объявленной нормы существует: {rule_dir}")
        check(bool(rule_pattern.strip()),
              f"у нормы копий в {rule_dir} задан образец имени")
        check(len(rule_reason.strip()) >= 20,
              f"у нормы копий в {rule_dir} названа причина словами", rule_reason.strip()[:60])

    # 12.6 Ссылки «файл:строка» в документах текущего состояния. Инструмент
    # отвечает за разбор, тест требует нуля находок и ненулевого осмотра: «ноль
    # осмотренных ссылок» не должно выглядеть как PASS.
    refs_tool = REPO / "tools" / "check_line_refs.py"
    check(refs_tool.is_file(),
          "есть tools/check_line_refs.py: адреса документов проверяются")
    if refs_tool.is_file():
        done = subprocess.run([sys.executable, str(refs_tool), "--json"],
                              capture_output=True, text=True, encoding="utf-8")
        try:
            refs_payload = json.loads(done.stdout)
        except json.JSONDecodeError:
            refs_payload = {}
        check(int(refs_payload.get("refs") or 0) > 0,
              "проверка адресов осмотрела хотя бы одну ссылку",
              str(refs_payload.get("refs")))
        check(int(refs_payload.get("pairs") or 0) > 0,
              "проверены пары «утверждение → объект»", str(refs_payload.get("pairs")))
        failures = refs_payload.get("failures") or []
        check(done.returncode == 0 and not failures,
              "все ссылки «файл:строка» ведут в свой объект",
              json.dumps(failures[:3], ensure_ascii=False))
'''


def main() -> int:
    text = TEST.read_text(encoding="utf-8")
    if text.count(OLD_IMPORT) != 1:
        print(f"ОТКАЗ: импорты встречаются {text.count(OLD_IMPORT)} раз")
        return 1
    text = text.replace(OLD_IMPORT, NEW_IMPORT)

    anchor = "\nfinally:\n    clear_env()\n"
    if text.count(anchor) != 1:
        print(f"ОТКАЗ: якорь finally встречается {text.count(anchor)} раз")
        return 1
    text = text.replace(anchor, "\n" + BLOCK.strip("\n") + "\n" + anchor)

    TEST.write_bytes(text.encode("utf-8"))
    print("  tests/test_quality_loop.py: раздел 12 дополнен свойствами 12.4–12.6")
    return 0


if __name__ == "__main__":
    sys.exit(main())
