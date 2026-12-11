"""Резервные копии хранилища секретов: структура, сроки, дедупликация, восстановление.

Зачем набор. Копия — единственный путь вернуть значения доступа, если хранилище
потеряно; ошибка здесь обнаруживается тогда, когда чинить уже поздно. Поэтому
проверяются не «файл создался», а свойства:

  * структура каталогов задана владельцем: `тип/год/месяц`, у годовой копии
    месяца нет;
  * срок считается ПО ПЕРИОДУ (день, ISO-неделя, месяц, год), а не по времени:
    две копии в один день не нужны;
  * содержимое не изменилось — файл не пишется (дедупликация), но период
    закрывается;
  * архив детерминирован: одинаковое содержимое даёт одинаковый sha256;
  * в архиве только хранилище и ключ, посторонние файлы `catalog/` не попадают
    (приманка: файл-свидетель рядом);
  * восстановление сверяет хэши, не затирает ключ без `force` и сохраняет
    прежнее состояние рядом.

Запуск: python tests/test_backups.py
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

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


def make_vault(catalog: Path, value: str = "v1") -> None:
    """Песочное хранилище: файл базы и «ключ» — содержимое важно, формат нет."""
    catalog.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(catalog / "secrets.sqlite"))
    connection.execute("CREATE TABLE IF NOT EXISTS probe (value TEXT)")
    connection.execute("DELETE FROM probe")
    connection.execute("INSERT INTO probe (value) VALUES (?)", (value,))
    connection.commit()
    connection.close()
    (catalog / "secrets.key").write_text(f"key-{value}", encoding="utf-8", newline="\n")


def main() -> int:
    from ragraf import backups

    print("=== 1. Структура каталогов и периоды ===")
    moment = datetime(2026, 12, 11, 9, 30, 0)
    root = Path(r"X:\Backups.RAGRAF")
    check(backups.target_dir(root, "daily", moment) == root / "daily" / "2026" / "12",
          "daily: тип/год/месяц")
    check(backups.target_dir(root, "weekly", moment) == root / "weekly" / "2026" / "12",
          "weekly: тип/год/месяц")
    check(backups.target_dir(root, "monthly", moment) == root / "monthly" / "2026" / "12",
          "monthly: тип/год/месяц")
    check(backups.target_dir(root, "yearly", moment) == root / "yearly" / "2026",
          "yearly: без месяца (приманка)")
    check(backups.period_of("daily", moment) == "2026-12-11", "период daily — дата")
    check(backups.period_of("weekly", moment).startswith("2026-W"), "период weekly — ISO-неделя")
    check(backups.period_of("monthly", moment) == "2026-12", "период monthly — месяц")
    check(backups.period_of("yearly", moment) == "2026", "период yearly — год")
    check(backups.period_of("daily", datetime(2026, 12, 12, 0, 5)) != backups.period_of("daily", moment),
          "смена суток — новый период")

    print("\n=== 2. Копии в песочнице: создание, дедупликация, восстановление ===")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        catalog = base / "catalog"
        store = base / "Backups"
        make_vault(catalog, "one")
        # Свидетель: файл рядом с хранилищем не должен попасть в архив.
        (catalog / "witness.txt").write_text("не копировать", encoding="utf-8")
        os.environ["RAGRAF_CATALOG_DIR"] = str(catalog)
        os.environ["RAGRAF_SETTINGS_PATH"] = str(catalog / "settings.json")

        import importlib
        from ragraf import paths as paths_mod
        importlib.reload(paths_mod)
        from ragraf import backups as sandbox
        importlib.reload(sandbox)
        from ragraf import settings as settings_mod
        importlib.reload(settings_mod)

        settings_mod.SettingsStore().save({"backup_path": str(store)})
        first = sandbox.run(now=moment)
        check(len(first.get("written") or []) == 4, "первый прогон пишет четыре копии",
              str(first.get("written")))
        folders = sorted(p.relative_to(store).as_posix() for p in store.rglob("*.zip"))
        check(any(f.startswith("daily/2026/12/") for f in folders), "daily в своей папке")
        check(any(f.startswith("yearly/2026/") and f.count("/") == 2 for f in folders),
              "yearly без месяца", str(folders))

        second = sandbox.run(now=moment)
        check(second.get("written") == [], "второй прогон в тот же день не пишет файлов")
        check(not (second.get("skipped") or []), "и не помечает пропуск: периоды уже закрыты")

        # Содержимое изменилось, но период тот же: копии не будет — срок не подошёл.
        make_vault(catalog, "two")
        third = sandbox.run(now=moment)
        check(third.get("written") == [], "смена содержимого внутри периода не создаёт файл")

        # Новый день: содержимое отличается — копии всех типов пишутся снова.
        next_day = datetime(2026, 12, 12, 9, 30, 0)
        fourth = sandbox.run(now=next_day)
        check(len(fourth.get("written") or []) >= 1, "новый период — новая копия",
              str(fourth.get("written")))

        print("\n=== 3. Детерминизм и состав архива ===")
        payload_a, manifest = sandbox.build_payload()
        payload_b, _ = sandbox.build_payload()
        check(sandbox.sha256_bytes(payload_a) == sandbox.sha256_bytes(payload_b),
              "одинаковое содержимое — одинаковый архив (дедупликация возможна)")
        import io
        import zipfile

        with zipfile.ZipFile(io.BytesIO(payload_a)) as bundle:
            names = sorted(bundle.namelist())
        check(names == sorted(["secrets.sqlite", "secrets.key", "manifest.json"]),
              "в архиве только база, ключ и манифест (приманка: witness.txt)", str(names))
        check(manifest.get("files", {}).get("secrets.key"), "манифест хранит хэш ключа")

        print("\n=== 4. Восстановление ===")
        archive = sorted(store.rglob("*.zip"))[0]
        target = base / "restore"
        result = sandbox.restore(archive, target=target)
        check(result.get("ok") is True, "восстановление в пустой каталог проходит",
              str(result.get("reason")))
        check((target / "secrets.sqlite").is_file() and (target / "secrets.key").is_file(),
              "база и ключ на месте")
        connection = sqlite3.connect(str(target / "secrets.sqlite"))
        rows = connection.execute("SELECT COUNT(*) FROM probe").fetchone()[0]
        connection.close()
        check(rows == 1, "база из копии читается")
        again = sandbox.restore(archive, target=target)
        check(again.get("ok") is False and "force" in str(again.get("reason")),
              "существующий ключ без force не затирается (приманка)")
        forced = sandbox.restore(archive, target=target, force=True)
        check(forced.get("ok") is True and forced.get("safeguard"),
              "с force прежнее состояние сохраняется рядом")

        # Порча байта в архиве — отказ по манифесту.
        broken = base / "broken.zip"
        data = bytearray(archive.read_bytes())
        with zipfile.ZipFile(archive) as bundle:
            pass
        broken.write_bytes(bytes(data[:-10]) + b"0123456789")
        check(sandbox.restore(broken, target=base / "restore2").get("ok") is False,
              "битый архив отвергается")

        print("\n=== 5. Настройки ===")
        current = settings_mod.SettingsStore().load()
        check(current.get("backup_daily") is True and current.get("backup_yearly") is True,
              "все четыре включателя по умолчанию включены")
        try:
            settings_mod.SettingsStore().save({"backup_daily": "да"})
            bad = False
        except ValueError:
            bad = True
        check(bad, "нелогическое значение включателя отклоняется")
        check(settings_mod.DEFAULTS.get("backup_path") == "",
              "пустой путь — умолчание, а не заявление владельца")

        del os.environ["RAGRAF_CATALOG_DIR"]
        del os.environ["RAGRAF_SETTINGS_PATH"]

    print(f"\nитог: проверок {PASS + FAIL}, успешно {PASS}, провалов {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
