# -*- coding: utf-8 -*-
"""X18: main ворот — состояние выпуска и единый итог."""
import pathlib

path = pathlib.Path("tools/release/gate_release.py")
text = path.read_text(encoding="utf-8")

INIT = '''    allowed = tuple(item.strip() for item in str(args.allow_breaking or "").split(",")
                    if item.strip())
'''
NEW_INIT = '''    allowed = tuple(item.strip() for item in str(args.allow_breaking or "").split(",")
                    if item.strip())
    # Состояние выпуска собирается по ходу и печатается ОДНИМ блоком в конце:
    # пять строк разных шагов требуют, чтобы решение собрал читатель.
    state: dict = {"blocks": [], "warnings": [], "actions": [], "version": "",
                   "ops": "", "tools": "", "behaviour": "", "behaviour_note": ""}

    def finish(code: int) -> int:
        """Напечатать итог (всегда) и, если просили, записать markdown."""
        verdict_code, lines = render_summary(state)
        for line in lines:
            print(line)
        if args.report:
            target = Path(args.report).expanduser()
            if target.parent and str(target.parent):
                target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(summary_markdown(state), encoding="utf-8", newline="\\n")
            print(f"отчёт записан: {target.name}")
        return code or verdict_code
'''
if text.count(INIT) != 1:
    raise SystemExit("якорь инициализации не найден один раз")
text = text.replace(INIT, NEW_INIT)

PAIRS = [
    ('''    if numbers_code != 0:
        print("FAIL: публикация остановлена — числа README не совпадают с активной ревизией")
        return 1''',
     '''    if numbers_code != 0:
        state["blocks"].append("числа README не совпадают с активной ревизией")
        state["actions"].append("выровнять числа README по активной ревизии")
        return finish(1)'''),
    ('''    if registry_code != 0:
        print("FAIL: публикация остановлена — строка реестра не совпадает с реестром")
        return 1''',
     '''    if registry_code != 0:
        state["blocks"].append("строка реестра не совпадает с реестром")
        state["actions"].append("обновить строку реестра в README")
        return finish(1)'''),
    ('''    if words_code != 0:
        print("FAIL: публикация остановлена — числа переводов не совпадают с активной ревизией")
        return 1''',
     '''    if words_code != 0:
        state["blocks"].append("числа переводов не совпадают с активной ревизией")
        state["actions"].append("выровнять числа переводов")
        return finish(1)'''),
    ('''    if pins_code != 0:
        print("FAIL: публикация остановлена — контракт операций не принят или разошёлся")
        return 1''',
     '''    if pins_code != 0:
        state["blocks"].append("контракт операций не принят или разошёлся")
        state["actions"].append(_pin_action(source))
        return finish(1)'''),
    ('''    if code != 0:
        print(output)
        return 1

    # Артефакт описаний проверяется сразу после сборки''',
     '''    if code != 0:
        state["blocks"].append("сборка в песочницу не удалась")
        print(output)
        return finish(1)

    # Артефакт описаний проверяется сразу после сборки'''),
    ('''    if artifact_code != 0:
        print("FAIL: публикация остановлена — описания операций в сборке не совпадают с её кодом")
        return 1''',
     '''    if artifact_code != 0:
        state["blocks"].append("описания операций в сборке не совпадают с её кодом")
        state["actions"].append("пересобрать ops_pins.json")
        return finish(1)
    # Состояния для итога берутся ИЗ АРТЕФАКТА, а не из сообщений шагов: это
    # единственное место, где описания и пробы записаны вместе.
    artifact_doc: dict = {}
    try:
        artifact_doc = json.loads((tree / builder.PINS_ARTIFACT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        artifact_doc = {}
    state["version"] = str(artifact_doc.get("version") or "")
    state["ops"] = str(artifact_doc.get("pin_state_ops") or "")
    state["tools"] = str(artifact_doc.get("pin_state_tools") or "")
    behaviour, behaviour_note = behaviour_state(artifact_doc)
    state["behaviour"] = behaviour
    state["behaviour_note"] = behaviour_note'''),
    ('''    if diff_code != 0:
        print("FAIL: публикация остановлена — ломающее изменение в несовместимой версии")
        return 1''',
     '''    if diff_code != 0:
        state["blocks"].append("ломающее изменение в несовместимой версии")
        state["actions"].append("поднять мажорную версию или разрешить поимённо")
        return finish(1)'''),
    ('''    if samples_code != 0:
        print("FAIL: публикация остановлена — пробы поведения не прочитаны")
        return 1''',
     '''    if samples_code != 0:
        state["blocks"].append("пробы поведения не прочитаны")
        return finish(1)'''),
    ('''    if not targets:
        print("FAIL: манифест не дал ни одного файла — гейт проверять нечего")
        return 1''',
     '''    if not targets:
        state["blocks"].append("манифест не дал ни одного файла")
        return finish(1)'''),
    ('''    if code != 0:
        print(output)
        print("FAIL: годная сборка не признана годной — остальные порчи доказывали бы ничего")
        return 1''',
     '''    if code != 0:
        print(output)
        state["blocks"].append("годная сборка не признана годной")
        return finish(1)'''),
    ('''    if failures:
        for problem in failures:
            print(f"FAIL: {problem}")
        return 1
    if caught != 5:
        print("FAIL: поймано не пять порч — гейт не доказан")
        return 1''',
     '''    if failures:
        for problem in failures:
            print(f"FAIL: {problem}")
        state["blocks"].extend(failures[:3])
        return finish(1)
    if caught != 5:
        state["blocks"].append("поймано не пять порч — гейт не доказан")
        return finish(1)'''),
    ('''    print("гейт: пройден")
    return 0''',
     '''    print("гейт: пройден")
    return finish(0)'''),
]

for old, new in PAIRS:
    count = text.count(old)
    print(f"{count} × {old.strip().splitlines()[0][:60]}")
    if count != 1:
        raise SystemExit("якорь не найден один раз — правка остановлена")
    text = text.replace(old, new)

path.write_text(text, encoding="utf-8", newline="\n")
print("main перестроен")
