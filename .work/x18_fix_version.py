# -*- coding: utf-8 -*-
"""X18 (шаг 3): версия считается через helper до инициализации состояния."""
import pathlib

path = pathlib.Path("tools/release/gate_release.py")
text = path.read_text(encoding="utf-8")

MISPLACED = '''    # Версия читается сразу: итог должен называть её даже тогда, когда выпуск
    # остановлен на первом же шаге.
    try:
        _version = builder.version_of(source)
    except Exception:  # noqa: BLE001 — версия может быть не прочитана
        _version = ""

'''
if text.count(MISPLACED) != 1:
    raise SystemExit("смещённый блок версии не найден один раз")
text = text.replace(MISPLACED, "")

HELPER_ANCHOR = "def behaviour_state(document: dict) -> tuple[str, str]:"
HELPER = '''def safe_version(source: Path) -> str:
    """Версия без исключения: итог обязан назвать её даже при остановке на шаге 1."""
    try:
        return builder.version_of(source)
    except Exception:  # noqa: BLE001 — версия может быть не прочитана
        return ""


def behaviour_state(document: dict) -> tuple[str, str]:'''
if text.count(HELPER_ANCHOR) != 1:
    raise SystemExit("якорь helper не найден один раз")
text = text.replace(HELPER_ANCHOR, HELPER)

OLD = '''    state: dict = {"blocks": [], "warnings": [], "actions": [], "version": _version,'''
NEW = '''    state: dict = {"blocks": [], "warnings": [], "actions": [],
                   "version": safe_version(source),'''
if text.count(OLD) != 1:
    raise SystemExit("строка состояния не найдена один раз")
text = text.replace(OLD, NEW)

path.write_text(text, encoding="utf-8", newline="\n")
print("готово")
