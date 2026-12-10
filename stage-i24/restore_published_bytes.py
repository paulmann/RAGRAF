"""Возврат доставных файлов этапа к опубликованным байтам (состояние main).

Причина: во время закрытия этапа живое дерево изменилось помимо этого этапа
(замер: tools/Invoke-ProjectDoctrine.ps1 +4 393 б, docs/skills/ragraf-core/SKILL.md
+599 б, новый tools/check_ragraf_ignored.py, в активной ревизии 861 файл). Числа
индекса в шести документах после этого уже не соответствуют активной ревизии, а
публиковать их на таком дереве — значит выложить чужую незавершённую работу.
Поэтому доставные файлы этапа возвращаются к тем байтам, которые опубликованы
коммитом 5d243e0 (файлы, изменённые другим процессом, НЕ трогаются).
"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import sys
from pathlib import Path

LIVE = Path(r"C:\AutoClaw\RAGRAF")
CLONE = Path(os.environ.get("TEMP", ".")) / "ragraf-pub-i24d"

#: Доставные файлы, которые менял ИМЕННО этот этап (в клоне — в корне поставки).
FILES = {
    "README.md": "README.md",
    "community/README.ru.md": "README.ru.md",
    "community/README.de.md": "README.de.md",
    "community/README.es.md": "README.es.md",
    "community/README.hi.md": "README.hi.md",
    "community/README.zh.md": "README.zh.md",
    "docs/03_implementation/translations.json": "docs/03_implementation/translations.json",
    "docs/03_implementation/RELEASE-SOURCES.md": "docs/03_implementation/RELEASE-SOURCES.md",
}


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


problems = 0
for live_name, published_name in FILES.items():
    published = CLONE / published_name
    live = LIVE / live_name
    if not published.is_file():
        print(f"ОТКАЗ: в клоне нет {published_name}")
        problems += 1
        continue
    before = digest(live)
    wanted = digest(published)
    if before == wanted:
        print(f"уже совпадает с main   {live_name}")
        continue
    shutil.copy2(published, live)
    after = digest(live)
    ok = after == wanted
    print(f"{'возвращён к main' if ok else 'РАСХОЖДЕНИЕ'}      {live_name}  "
          f"{before[:12]} → {after[:12]}")
    if not ok:
        problems += 1

print()
print("файлов с проблемой:", problems)
sys.exit(1 if problems else 0)
