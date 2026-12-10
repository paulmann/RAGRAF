# -*- coding: utf-8 -*-
"""X18 (шаг 2): версия известна сразу, предупреждения шагов попадают в итог."""
import pathlib

path = pathlib.Path("tools/release/gate_release.py")
text = path.read_text(encoding="utf-8")

OLD_INIT = '''    if allowed and not str(args.break_reason or "").strip():
        print("FAIL: --allow-breaking требует --break-reason: разрешение без причины не принимается")
        return 2'''
NEW_INIT = '''    if allowed and not str(args.break_reason or "").strip():
        print("FAIL: --allow-breaking требует --break-reason: разрешение без причины не принимается")
        return 2
    # Версия читается сразу: итог должен называть её даже тогда, когда выпуск
    # остановлен на первом же шаге.
    try:
        _version = builder.version_of(source)
    except Exception:  # noqa: BLE001 — версия может быть не прочитана
        _version = ""'''
if text.count(OLD_INIT) != 1:
    raise SystemExit("якорь разрешения не найден один раз")
text = text.replace(OLD_INIT, NEW_INIT)

OLD_STATE = '''    state: dict = {"blocks": [], "warnings": [], "actions": [], "version": "",
                   "ops": "", "tools": "", "behaviour": "", "behaviour_note": ""}'''
NEW_STATE = '''    state: dict = {"blocks": [], "warnings": [], "actions": [], "version": _version,
                   "ops": "", "tools": "", "behaviour": "", "behaviour_note": ""}'''
if text.count(OLD_STATE) != 1:
    raise SystemExit("якорь состояния не найден один раз")
text = text.replace(OLD_STATE, NEW_STATE)

PAIRS = [
    ('''    changes_code, changes_message = check_changes_since(
        tree, Path(args.previous).resolve() if args.previous else None)
    print(("OK: " if changes_code == 0 else "FAIL: ") + changes_message)''',
     '''    changes_code, changes_message = check_changes_since(
        tree, Path(args.previous).resolve() if args.previous else None)
    print(("OK: " if changes_code == 0 else "FAIL: ") + changes_message)
    if changes_message.startswith("WARN"):
        state["warnings"].append(changes_message.replace("WARN: ", ""))'''),
    ('''    behaviour_code, behaviour_message = check_behaviour(tree)
    print(("OK: " if behaviour_code == 0 else "FAIL: ") + behaviour_message)''',
     '''    behaviour_code, behaviour_message = check_behaviour(tree)
    print(("OK: " if behaviour_code == 0 else "FAIL: ") + behaviour_message)
    if behaviour_message.startswith("WARN"):
        state["warnings"].append(behaviour_message.replace("WARN: ", ""))'''),
    ('''    samples_code, samples_message = check_samples_since(
        Path(args.previous).resolve() if args.previous else None,
        tree / builder.PINS_ARTIFACT)
    print(("OK: " if samples_code == 0 else "FAIL: ") + samples_message)''',
     '''    samples_code, samples_message = check_samples_since(
        Path(args.previous).resolve() if args.previous else None,
        tree / builder.PINS_ARTIFACT)
    print(("OK: " if samples_code == 0 else "FAIL: ") + samples_message)
    if samples_message.startswith("WARN"):
        state["warnings"].append(samples_message.replace("WARN: ", ""))'''),
]

for old, new in PAIRS:
    count = text.count(old)
    print(f"{count} × {old.strip().splitlines()[0][:56]}")
    if count != 1:
        raise SystemExit("якорь не найден один раз")
    text = text.replace(old, new)

path.write_text(text, encoding="utf-8", newline="\n")
print("готово")
