"""`-p` и каталог: аргумент разрешается, а не читается как файл.

Что проверяется — свойства, а не написание:

  1. путь к обычному файлу возвращается без изменений;
  2. `None` остаётся `None` (команда сама скажет, что конфиг не задан);
  3. КАТАЛОГ зарегистрированного корпуса разрешается в его конфиг из реестра
     (замер 13.12.2026: клиент MultiTool передал каталог корпуса в `-p` и
     получил «Permission denied» — на Windows так выглядит открытие каталога);
  4. каталог, чьё имя совпадает с конфигом рядом с деревом, разрешается по
     `config/<имя>.yaml` — второй путь, когда реестр недоступен;
  5. каталог без конфига — отказ, который называет оба способа задать корпус,
     и НЕ содержит слов «Permission denied»;
  6. `config.load(<каталог>)` тоже отказывает словами «каталог, а не файл
     конфигурации», а не сообщением про YAML и права;
  7. настоящий конфиг по-прежнему загружается.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf.cli import _resolve_project_arg  # noqa: E402
from ragraf.config import ConfigError, load as load_config  # noqa: E402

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


real_config = REPO / "config" / "ragraf.yaml"

print("=" * 78)
print("1. ОБЫЧНЫЙ ПУТЬ И ПУСТОЕ ЗНАЧЕНИЕ")
print("=" * 78)
check(_resolve_project_arg(str(real_config)) == str(real_config),
      "путь к файлу не меняется", repr(_resolve_project_arg(str(real_config))))
check(_resolve_project_arg(None) is None, "None остаётся None")

print()
print("=" * 78)
print("2. КАТАЛОГ ЗАРЕГИСТРИРОВАННОГО КОРПУСА РАЗРЕШАЕТСЯ В КОНФИГ")
print("=" * 78)
resolved = None
try:
    resolved = _resolve_project_arg(str(REPO))
except ConfigError as exc:
    print("  отказ:", exc)
check(resolved is not None and resolved.endswith("ragraf.yaml"),
      "каталог собственного корпуса → его конфиг", repr(resolved))
if resolved:
    check(load_config(resolved).project == "ragraf",
          "разрешённый конфиг действительно загружается")

print()
print("=" * 78)
print("3. ВТОРОЙ ПУТЬ: КАТАЛОГ С ИМЕНЕМ КОНФИГА РЯДОМ С ДЕРЕВОМ")
print("=" * 78)
sandbox = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-projarg-"))
try:
    named = sandbox / "ragraf"
    named.mkdir()
    by_name = None
    try:
        by_name = _resolve_project_arg(str(named))
    except ConfigError as exc:
        print("  отказ:", exc)
    check(by_name is not None and by_name.endswith("ragraf.yaml"),
          "каталог с именем конфига → config/ragraf.yaml", repr(by_name))

    print()
    print("=" * 78)
    print("4. КАТАЛОГ БЕЗ КОНФИГА: ОТКАЗ С ПУТЯМИ, А НЕ «Permission denied»")
    print("=" * 78)
    empty = sandbox / "no-such-corpus-xyz"
    empty.mkdir()
    text = ""
    try:
        _resolve_project_arg(str(empty))
    except ConfigError as exc:
        text = str(exc)
    check(bool(text), "отказ получен")
    check("каталог" in text and "config/" in text,
          "отказ называет оба способа задать корпус", text[:120])
    check("Permission denied" not in text and "permission denied" not in text.lower(),
          "в отказе нет ложного намёка на права", text[:120])

    print()
    print("=" * 78)
    print("5. config.load НА КАТАЛОГЕ ГОВОРИТ ПРАВДУ")
    print("=" * 78)
    load_text = ""
    try:
        load_config(str(empty))
    except ConfigError as exc:
        load_text = str(exc)
    check(bool(load_text), "загрузчик отказал")
    check("каталог" in load_text and "не файл конфигурации" in load_text,
          "сказано «каталог, а не файл конфигурации»", load_text[:140])
    check("Permission denied" not in load_text,
          "нет сообщения про YAML и права", load_text[:140])
finally:
    import shutil

    shutil.rmtree(sandbox, ignore_errors=True)

print()
print("=" * 78)
print(f"ИТОГО: проверок {PASS + FAIL}, успешно {PASS}, провалено {FAIL}")
print("=" * 78)
raise SystemExit(0 if FAIL == 0 else 1)
