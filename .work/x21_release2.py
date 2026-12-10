# -*- coding: utf-8 -*-
"""X21: release.py — шаг сборки необязательно знает про --previous; tree_state общий."""
import pathlib

NL = chr(10)
path = pathlib.Path("tools/release/release.py")
text = path.read_text(encoding="utf-8")

OLD_CALL = '''    code, output = build(out, source, manifest, previous=previous)
    if code != 0:'''
NEW_CALL = '''    # Прошлый выпуск передаётся только когда он есть: протокол шага остаётся
    # трёхаргументным, чтобы подставленные шаги в проверках не переписывались.
    code, output = (build(out, source, manifest, previous=previous) if previous
                    else build(out, source, manifest))
    if code != 0:'''
if text.count(OLD_CALL) != 1:
    raise SystemExit("якорь вызова сборки не найден")
text = text.replace(OLD_CALL, NEW_CALL)

start = text.index("def release_state(")
end = text.index("def report(")
head = text[:start]
tail = text[end:]
NEW_STATE = '''def release_state(source: Path, out: Path, *, previous: str | None) -> tuple[dict, str]:
    """Состояние выпуска для отчёта — ТО ЖЕ, что у ворот и у поставки.

    Одна сборка состояния на три потребителя (сборщик, ворота, отчёт выпуска):
    пока их было две, тексты расходились формулировками. Источник состояния —
    `ops_pins.json` в поставке, а не переменные прогона: отчёт обязан описывать
    то, что уезжает клиенту.
    """
    state = report_mod.tree_state(out, previous=Path(previous).resolve() if previous else None,
                                  source=source)
    return state, ""


'''
path.write_text(head + NEW_STATE + tail, encoding="utf-8", newline=NL)
print("release_state заменён на общую сборку состояния")

# Импорт модуля отчёта.
file_text = path.read_text(encoding="utf-8")
anchor = "import relcommon as rel" if "import relcommon as rel" in file_text else None
if anchor is None:
    print("импорт relcommon не найден — проверь вручную")
else:
    line = [item for item in file_text.splitlines() if item.startswith(anchor)][0]
    if "import release_report as report_mod" not in file_text:
        file_text = file_text.replace(line, line + NL + "import release_report as report_mod  # noqa: E402 - общий отчёт (X21)", 1)
        path.write_text(file_text, encoding="utf-8", newline=NL)
        print("импорт report_mod добавлен")
