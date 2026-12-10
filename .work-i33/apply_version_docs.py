"""И33, этап 7: версия, журнал изменений и документ об изоляции состояния."""
from __future__ import annotations

import shutil
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
HERE = Path(__file__).resolve().parent
STAMP = "bak-20261030-stage7"


def patch(rel: str, pairs: list[tuple[str, str]]) -> None:
    path = REPO / rel
    data = path.read_text(encoding="utf-8")
    before = data
    for old, new in pairs:
        count = data.count(old)
        if count != 1:
            raise SystemExit(f"{rel}: ожидалось 1 вхождение, найдено {count}:\n{old[:140]}")
        data = data.replace(old, new)
    if data == before:
        print(f"без изменений: {rel}")
        return
    shutil.copy2(path, path.with_name(path.name + "." + STAMP))
    path.write_text(data, encoding="utf-8", newline="\n")
    print(f"правлен: {rel}")


def write_new(rel: str, source: Path) -> None:
    target = REPO / rel
    text = source.read_text(encoding="utf-8")
    if target.exists() and target.read_text(encoding="utf-8") == text:
        print(f"без изменений: {rel}")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"записан: {rel}")


# --------------------------------------------------------------- версия 0.5.3
patch("src/ragraf/__init__.py", [('__version__ = "0.5.2"', '__version__ = "0.5.3"')])
patch("community/CITATION.cff", [('version: "0.5.2"', 'version: "0.5.3"')])

# ------------------------------------------------------------------ журнал
CHANGELOG_ENTRY = """## [0.5.3] — 2026-10-30

### Fixed — прогон проверок больше не меняет живое состояние

- **Путь состояния выбирается, а не зашит.** `catalog/` собирался независимо в семи
  модулях, и все семь указывали на каталог установки: прогон проверок писал в живой
  `catalog/settings.json` и в живой реестр разработок, то есть менял состояние, на
  котором сам же проверяет. Теперь путь даёт один модуль `src/ragraf/paths.py`:
  `RAGRAF_CATALOG_DIR` отводит весь каталог состояния, `RAGRAF_SETTINGS_PATH` — только
  файл настроек; без переменных поведение прежнее. Замер: `tests/test_state_isolation.py`
  22 проверки, 0 провалов.
- **Плавающий провал `test_ensure` (3 из 17) воспроизведён и закрыт.** Причина — не
  гонка и не Joern: проверка переиспользовала общий каталог `~/_ragraf_ensure_probe`,
  и остаток прошлого прогона давал ответ `actual` вместо `created`, после чего ветка
  `created` не исполнялась и 12 проверок не запускались. Воспроизведено красной пробой
  30.10.2026 (`3 из 17`), после правки та же проба даёт `20 из 20`: каталог пробы
  уникален для прогона (`_ragraf_ensure_probe_<pid>`), остатки снимаются и называются
  в выводе, состояние прогона лежит в своём каталоге.
- **Раннер измеряет живое состояние.** `tools/check_all.py` снимает контрольные суммы
  живого `catalog/*` до и после КАЖДОГО набора и называет наборы, изменившие состояние;
  при находке прогон завершается ненулевым кодом. Проверка отвечает на вопрос «кто
  именно испортил состояние», а не только «состояние изменилось».
- **Набор документного слоя больше не правит живой `catalog/`.** Прежняя редакция
  записывала живые настройки и реестр и возвращала в них байты через `atexit`;
  возврат — лечение последствия, при падении процесса след оставался. Теперь состояние
  прогона в своём каталоге, а живой файл только сверяется (неизменность — проверка).

"""
patch("community/CHANGELOG.md", [
    ("# Changelog\n", "# Changelog\n"),
    ("## [0.5.2] — 2026-10-30\n", CHANGELOG_ENTRY + "## [0.5.2] — 2026-10-30\n"),
])

# ------------------------------------------------------------------ документ
write_new("docs/03_implementation/STATE-ISOLATION.md", HERE / "STATE-ISOLATION.md")
