#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Активация издания RAGRAF Enterprise на установке пользователя.

Зачем отдельный файл, а не одна команда. Активация — это не «вписать ключ»:
продукт читает ПОДПИСАННЫЙ файл лицензии, проверяет подпись ключом Ed25519 и
сверяет автора подписи с ДОВЕРЕННЫМ открытым ключом, который лежит рядом
(`catalog/edition.pub`). Без доверенного ключа подпись подтверждает только
целостность файла, и издание остаётся Community — молча, без ошибки. Поэтому
шагов три, и все три обязательны:

    1) лицензия   -> <установка>/catalog/edition.license (+ .sig рядом)
    2) доверие    -> <установка>/catalog/edition.pub (одна строка публичного ключа)
    3) проверка   -> python tools/ragraf.py edition  -> ожидается enterprise

Режимы:

    (без ключей)      активировать: разложить лицензию и ключ, проверить издание
    --request         сделать заявку на СВОЮ установку (для строгой привязки)
    --bind            строгая сверка: подпись + отпечаток установки + заявка
    --status          только показать, что сейчас действует

Коды возврата: 0 — издание enterprise действует (или шаг выполнен),
               1 — активация не удалась, причина названа,
               2 — не найдена установка RAGRAF или нет Python-инструментов.

Ничего секретного в этом файле нет: открытый ключ лицензии публичен, закрытый
ключ подписи остаётся у правообладателя и на машину пользователя не попадает.

Правообладатель: Mikhail Deynekin, Mikhail@Deynekin.com
"""

from __future__ import annotations

import argparse
import pathlib
import shutil
import subprocess
import sys
import tempfile

# Доверенный открытый ключ лицензии RAGRAF (Ed25519, публичная часть).
# Им проверяется авторство лицензии; подделать подпись без закрытого ключа нельзя.
TRUSTED_PUBLIC_KEY = "0np6aQckXEcGX+Y5ROSLnl2VyVL0ljRg2jmn4gJALPY="

KIT = pathlib.Path(__file__).resolve().parent
LICENSE_NAME = "edition.license"
SIG_NAME = "edition.license.sig"
PUB_NAME = "edition.pub"
REQUEST_NAME = "edition-request.json"


def say(text: str = "") -> None:
    print(text, flush=True)


def trusted_key() -> str:
    """Доверенный ключ: файл `edition.pub` рядом с комплектом, иначе встроенный.

    Файл первым — не ради удобства: ключ, лежащий рядом с комплектом, можно
    сверить глазами и сравнить с эталоном у правообладателя, не читая исходник
    скрипта. Встроенное значение остаётся, чтобы комплект работал, если файл
    потеряли при пересылке.
    """
    candidate = KIT / PUB_NAME
    if candidate.is_file():
        text = candidate.read_text(encoding="utf-8").strip()
        if text:
            return text
    return TRUSTED_PUBLIC_KEY


def _utf8_console() -> None:
    """Консоль Windows по умолчанию не UTF-8: без этого русский текст ломается."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001 — старая консоль просто останется как есть
            pass


def find_root(explicit: str) -> pathlib.Path:
    """Каталог установки: тот, где лежат `src/ragraf` и `tools/ragraf.py`."""
    if explicit:
        root = pathlib.Path(explicit).expanduser().resolve()
        if not (root / "src" / "ragraf" / "__init__.py").is_file():
            raise SystemExit(f"в каталоге нет установки RAGRAF: {root}")
        return root
    start = KIT
    for candidate in (start, start.parent, start.parent.parent, pathlib.Path.cwd()):
        if (candidate / "src" / "ragraf" / "__init__.py").is_file():
            return candidate.resolve()
    raise SystemExit(
        "не найдена установка RAGRAF: положите этот комплект в каталог установки "
        "(рядом с папками src и tools) или укажите --root <каталог>"
    )


def run(root: pathlib.Path, script: pathlib.Path, *args: str) -> tuple[int, str]:
    """Запуск инструмента RAGRAF тем же Python, которым запущен этот файл."""
    cmd = [sys.executable, str(script), *args]
    done = subprocess.run(
        cmd, cwd=str(root), capture_output=True, text=True,
        encoding="utf-8", errors="replace",
    )
    out = (done.stdout or "") + (done.stderr or "")
    return done.returncode, out.strip()


def edition_state(root: pathlib.Path) -> tuple[int, str]:
    return run(root, root / "tools" / "ragraf.py", "edition")


def show_state(root: pathlib.Path) -> int:
    code, out = edition_state(root)
    say(out or "(пустой ответ от tools/ragraf.py edition)")
    return code


def product_version(root: pathlib.Path) -> str:
    init = root / "src" / "ragraf" / "__init__.py"
    for line in init.read_text(encoding="utf-8").splitlines():
        if line.startswith("__version__"):
            return line.split("=", 1)[1].strip().strip('"\'')
    return "(неизвестна)"


def write_public_key(root: pathlib.Path, force: bool) -> bool:
    """Записать доверенный ключ. Возвращает True, если файл записан сейчас."""
    catalog = root / "catalog"
    catalog.mkdir(parents=True, exist_ok=True)
    target = catalog / PUB_NAME
    if target.exists() and not force:
        current = target.read_text(encoding="utf-8").strip()
        if current == trusted_key():
            return False
        # Чужой ключ не перетираем молча: это отключило бы прежнюю лицензию.
        backup = target.with_name(PUB_NAME + ".bak")
        shutil.copy2(target, backup)
        say(f"    прежний ключ сохранён: {backup.name}")
    target.write_text(trusted_key() + "\n", encoding="utf-8", newline="\n")
    return True


def apply(root: pathlib.Path, license_file: pathlib.Path, force: bool) -> int:
    sig_file = license_file.with_name(license_file.name + ".sig")
    say(f"  установка: {root}")
    say(f"  версия:    {product_version(root)}")
    say(f"  лицензия:  {license_file}")
    if not license_file.is_file():
        say("")
        say(f"ОТКАЗ: рядом с этим файлом нет {LICENSE_NAME}.")
        say("Положите лицензию (два файла: edition.license и edition.license.sig)")
        say("в ту же папку, где лежит activate_ragraf.py, и запустите снова.")
        say("Лицензии нет — сначала сделайте заявку: Activate-RAGRAF.bat --request")
        return 1
    if not sig_file.is_file():
        say("")
        say(f"ОТКАЗ: нет файла подписи {SIG_NAME}. Он передаётся вместе с лицензией;")
        say("без него продукт лицензию отвергнет (состояние forged).")
        return 1

    catalog = root / "catalog"
    catalog.mkdir(parents=True, exist_ok=True)
    target = catalog / LICENSE_NAME
    if target.exists() and not force:
        backup = target.with_name(LICENSE_NAME + ".bak-pred")
        shutil.copy2(target, backup)
        say(f"[0/3] прежняя лицензия сохранена: {backup.name}")
    shutil.copy2(license_file, target)
    shutil.copy2(sig_file, catalog / SIG_NAME)
    say(f"[1/3] лицензия разложена: catalog/{LICENSE_NAME} + catalog/{SIG_NAME}")

    if write_public_key(root, force):
        say(f"[2/3] доверенный ключ записан: catalog/{PUB_NAME}")
    else:
        say(f"[2/3] доверенный ключ на месте: catalog/{PUB_NAME}")

    code, out = edition_state(root)
    say("[3/3] проверка издания:")
    for line in (out or "(пустой ответ)").splitlines():
        say("      " + line)
    effective = ""
    for line in (out or "").splitlines():
        if line.startswith("издание:"):
            effective = line.split(":", 1)[1].strip()
            break
    say("")
    if effective == "enterprise":
        say("ГОТОВО: издание enterprise действует.")
        say("Проверить в любой момент: python tools\\ragraf.py edition")
        return 0
    say(f"НЕ АКТИВИРОВАНО: действует издание «{effective or 'неизвестно'}».")
    say("Причина названа в строке «лицензия:» выше. Частые случаи:")
    say("  untrusted  — нет доверенного ключа (catalog/edition.pub) или он чужой;")
    say("  forged     — лицензия подписана другим ключом либо правлена после подписи;")
    say("  expired    — истёк срок; нужен новый файл лицензии;")
    say("  absent     — лицензия не попала в catalog (проверьте права на запись).")
    return 1


def request(root: pathlib.Path, licensee: str, days: int, host: str) -> int:
    catalog = root / "catalog"
    catalog.mkdir(parents=True, exist_ok=True)
    out = catalog / REQUEST_NAME
    args = ["--mode", "request", "--out", str(out),
            "--licensee", licensee, "--days", str(days)]
    if host:
        args += ["--host", host]
    code, text = run(root, root / "tools" / "offline_license.py", *args)
    say(text or "(пустой ответ)")
    say("")
    if code != 0:
        say("ОТКАЗ: заявка не создана, причина выше.")
        return code
    say(f"Заявка создана: {out}")
    say("Отправьте этот файл правообладателю (Mikhail@Deynekin.com) — он выпустит")
    say("лицензию для ЭТОЙ установки и пришлёт два файла: edition.license и .sig.")
    say("Положите их рядом с activate_ragraf.py и запустите Activate-RAGRAF.bat снова.")
    return 0


def bind(root: pathlib.Path, license_file: pathlib.Path) -> int:
    """Строгая сверка: подпись, доверенный ключ, отпечаток установки, заявка."""
    args = ["--mode", "accept", "--license", str(license_file)]
    req = root / "catalog" / REQUEST_NAME
    if req.is_file():
        args += ["--request", str(req)]
    args += ["--public-key", trusted_key()]
    code, text = run(root, root / "tools" / "offline_license.py", *args)
    say(text or "(пустой ответ)")
    say("")
    if code == 0 and '"state": "accepted"' in text:
        say("ПРИНЯТО: подпись, ключ, отпечаток установки и заявка сошлись.")
        return 0
    say("НЕ ПРИНЯТО: см. поле state выше (foreign-install — лицензия выпущена")
    say("для другой установки: другой хост или другой путь каталога).")
    return 1 if code == 0 else code


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    parser = argparse.ArgumentParser(
        prog="activate_ragraf.py",
        description="Активация издания RAGRAF Enterprise: лицензия, доверенный ключ, проверка",
    )
    parser.add_argument("--root", default="", help="каталог установки RAGRAF")
    parser.add_argument("--request", action="store_true", help="сделать заявку на эту установку")
    parser.add_argument("--bind", action="store_true", help="строгая сверка с заявкой")
    parser.add_argument("--status", action="store_true", help="только показать состояние")
    parser.add_argument("--license", default="", help="файл лицензии (по умолчанию рядом с комплектом)")
    parser.add_argument("--licensee", default='ООО "БСГ"', help="лицензиат для заявки")
    parser.add_argument("--days", type=int, default=365, help="срок заявки в днях")
    parser.add_argument("--host", default="", help="имя хоста в отпечатке (по умолчанию своё)")
    parser.add_argument("--force", action="store_true",
                        help="перезаписать действующие лицензию и ключ без резервной копии")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    root = find_root(args.root)
    say("RAGRAF: активация издания Enterprise")
    say("")
    if args.status:
        return show_state(root)
    if args.request:
        return request(root, args.licensee, args.days, args.host)

    license_file = pathlib.Path(args.license).expanduser() if args.license else KIT / LICENSE_NAME
    license_file = license_file.resolve()
    if args.bind:
        return bind(root, license_file)
    return apply(root, license_file, args.force)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 — причина называется, а не глотается
        print(f"ОШИБКА: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(2)
