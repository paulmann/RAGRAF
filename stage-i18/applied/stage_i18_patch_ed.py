# -*- coding: utf-8 -*-
"""Правки этапа И18: проверка раздела roadmap, закрытые модули в манифестах.

Три точечные правки, каждая — с проверкой единственности места:
  1. src/ragraf/edition.py — раздел roadmap базовой линии проверяется так же,
     как features: имя не повторяется, причина названа;
  2. tools/release/manifest-enterprise.toml — брокер и его проверка объявлены
     закрытыми модулями поставки (pro_only);
  3. tools/release/manifest.toml — те же два файла исключены из Community.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")


def replace_once(path: pathlib.Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8", newline="")
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"ОШИБКА: {label}: фрагмент встречается {count} раз (ожидался 1) в {path}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="")
    print(f"правка: {label}")


# --- 1. edition.py: проверка roadmap ---------------------------------------
EDITION = ROOT / "src" / "ragraf" / "edition.py"
ROADMAP_ANCHOR = "            seen_ops.setdefault(op_name, name)\n    return problems\n"
ROADMAP_ADD = (
    "            seen_ops.setdefault(op_name, name)\n"
    "    # Раздел roadmap: снятые из предмета возможности. Проверяется так же, как\n"
    "    # features, и по той же причине: «сняли» — это статус, а не отсутствие\n"
    "    # строки. Возможность, названная сразу в features и в roadmap, имела бы\n"
    "    # два статуса, и читатель не смог бы понять, продаётся она или нет.\n"
    "    roadmap = raw.get(\"roadmap\")\n"
    "    if roadmap is not None:\n"
    "        if not isinstance(roadmap, list):\n"
    "            problems.append(\"раздел roadmap не списком: снятые возможности не читаются\")\n"
    "        else:\n"
    "            seen_roadmap: set[str] = set()\n"
    "            for item in roadmap:\n"
    "                if not isinstance(item, dict):\n"
    "                    problems.append(f\"запись roadmap не объектом: {item!r}\")\n"
    "                    continue\n"
    "                name = str(item.get(\"name\") or \"\").strip()\n"
    "                if not name:\n"
    "                    problems.append(\"запись roadmap без имени\")\n"
    "                    continue\n"
    "                if name in seen_roadmap:\n"
    "                    problems.append(f\"возможность «{name}» в roadmap объявлена дважды\")\n"
    "                seen_roadmap.add(name)\n"
    "                if name in seen_names:\n"
    "                    problems.append(\n"
    "                        f\"возможность «{name}» одновременно в features и в roadmap: \"\n"
    "                        \"у возможности обязан быть ровно один статус\"\n"
    "                    )\n"
    "                if not str(item.get(\"why\") or \"\").strip():\n"
    "                    problems.append(\n"
    "                        f\"возможность «{name}» снята без причины: по roadmap \"\n"
    "                        \"нельзя понять, почему её не обещают\"\n"
    "                    )\n"
    "    return problems\n"
)

# --- 2. manifest-enterprise.toml: закрытые модули ---------------------------
MANIFEST_ENT = ROOT / "tools" / "release" / "manifest-enterprise.toml"
ENT_ANCHOR = '    "src/ragraf/quality_loop.py",\n    "tests/test_quality_loop.py",\n'
ENT_ADD = (
    '    "src/ragraf/quality_loop.py",\n'
    '    "tests/test_quality_loop.py",\n'
    '    # Брокер секретов (этап И18): служба выдачи по запросу и плановой смены.\n'
    '    # Хранилище (`vault.py`) остаётся в Community — платное здесь служба.\n'
    '    "src/ragraf/broker.py",\n'
    '    "tests/test_broker.py",\n'
)

# --- 3. manifest.toml: те же файлы вне Community ----------------------------
MANIFEST = ROOT / "tools" / "release" / "manifest.toml"


def main() -> int:
    edition_text = EDITION.read_text(encoding="utf-8", newline="")
    if "раздел roadmap" in edition_text:
        print("edition.py: проверка roadmap уже есть")
    else:
        replace_once(EDITION, ROADMAP_ANCHOR, ROADMAP_ADD, "edition.py: проверка roadmap")

    ent_text = MANIFEST_ENT.read_text(encoding="utf-8", newline="")
    if '"src/ragraf/broker.py"' in ent_text:
        print("manifest-enterprise.toml: брокер уже объявлен")
    else:
        replace_once(MANIFEST_ENT, ENT_ANCHOR, ENT_ADD,
                     "manifest-enterprise.toml: pro_only += broker")

    man_text = MANIFEST.read_text(encoding="utf-8", newline="")
    print("--- exclузии Community, где назван shared_index:")
    for line_no, line in enumerate(man_text.splitlines(), start=1):
        if "shared_index" in line:
            print(f"{line_no}: {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
