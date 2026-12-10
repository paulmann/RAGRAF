# -*- coding: utf-8 -*-
"""Этап И21, шаг 1 (переносимо на любой корень): инструмент, обложка, манифест.

Все три действия — ДОБАВЛЕНИЕ: файл инструмента, файл обложки, блок в манифесте.
Ни один существующий файл не удаляется. Записи идут с явным LF (§6).

Запуск: python stage-i21/apply_tool.py --root <дерево> [--dry]
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

STAGE = Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\stage-i21")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_text(path: Path, text: str) -> None:
    path.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    root = Path(args.root)
    dry = args.dry

    # --- 1. Инструмент проверки --------------------------------------------
    tool_target = root / "tools" / "check_translations.py"
    if tool_target.is_file():
        print("инструмент уже на месте — пропуск")
    else:
        text = (STAGE / "check_translations.py").read_text(encoding="utf-8")
        if not dry:
            write_text(tool_target, text)
        print(f"инструмент: tools/check_translations.py, байт {len(text.encode('utf-8'))}"
              f"{' (репетиция)' if dry else ''}")

    # --- 2. Обложка ---------------------------------------------------------
    image_source = root / "editions/legacy-v0.1.0/assets/social-preview.png"
    image_target = root / "assets/social-preview.png"
    if image_target.exists():
        print("обложка уже на месте")
    elif not image_source.is_file():
        print(f"ОТКАЗ: нет источника обложки {image_source}")
        return 2
    else:
        if not dry:
            (root / "assets").mkdir(parents=True, exist_ok=True)
            shutil.copy2(image_source, image_target)
        print(f"обложка: assets/social-preview.png ← editions/legacy-v0.1.0/assets/, "
              f"байт {image_source.stat().st_size}, sha {sha(image_source)[:16]}…"
              f"{' (репетиция)' if dry else ''}")

    # --- 3. Манифест --------------------------------------------------------
    manifest = root / "tools/release/manifest.toml"
    text = manifest.read_text(encoding="utf-8")
    if "assets/social-preview.png" in text:
        print("манифест уже называет обложку — правка не нужна")
        return 0

    anchor = (
        "# ---------------------------------------------------------------------------\n"
        "# 2. Продукт: код, тесты, панель, измеритель, документация.\n"
    )
    if text.count(anchor) != 1:
        print(f"ОТКАЗ: якорь раздела 2 найден {text.count(anchor)} раз — правка неоднозначна")
        return 1

    block = (
        "# Обложка, на которую ссылаются шапки четырёх переводов README\n"
        "# (`README.de.md:10` и родственные). До этапа И21 файла в поставке не было, и\n"
        "# ни одна проверка этого не видела: живое дерево его не содержало вовсе, а\n"
        "# замер ссылок этапа И20 исключал изображения шаблоном `(?<!!)`.\n"
        "# Измерено 27.10.2026: четыре перевода ссылались на путь, которого в поставке\n"
        "# нет, то есть обложка была битой у читателя. Файл восстановлен из сохранённой\n"
        "# копии `editions/legacy-v0.1.0/assets/` (sha256 сверен) и публикуется ровно\n"
        "# потому, что на него есть ссылка. Каталог `assets/` целиком не публикуется:\n"
        "# `logo.svg` в документах поставки не упоминается.\n"
        "\n"
        "[[include]]\n"
        'from = "assets/social-preview.png"\n'
        'to = "assets/social-preview.png"\n'
        'kind = "file"\n'
        'why = "обложка, на которую ссылаются шапки четырёх переводов README; без неё ссылка в опубликованном документе ведёт в 404"\n'
        "\n"
    )
    updated = text.replace(anchor, block + anchor, 1)
    if not dry:
        manifest.write_bytes(updated.encode("utf-8"))
    print(f"манифест: блок обложки {'будет добавлен' if dry else 'добавлен'}, "
          f"байт {len(text.encode('utf-8'))} → {len(updated.encode('utf-8'))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
