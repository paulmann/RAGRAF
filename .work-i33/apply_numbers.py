"""И33: числа индекса и хеши таблицы источников — по замеру, не по памяти."""
from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

REPO = Path(r"C:\AutoClaw\RAGRAF")
STAMP = "bak-20261030-stage7-num"

OLD = ("922", "722", "117")
NEW = ("945", "740", "240")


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


# 1. Числа индекса в README и пяти переводах. Разделитель групп разрядов в
#    каждом языке свой (узкий или неразрывный пробел), поэтому он СОХРАНЯЕТСЯ.
def refresh_numbers(rel: str) -> None:
    path = REPO / rel
    if not path.exists():
        print(f"пропуск (нет файла): {rel}")
        return
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(r"(?<!\d)922(?!\d)(\D{1,12}?)5([\s\u00a0\u202f])722(\D{1,12}?)77([\s\u00a0\u202f])117(?!\d)")
    hits = pattern.findall(text)
    if not hits:
        print(f"чисел 922/5 722/77 117 нет: {rel}")
        return
    new_text = pattern.sub(lambda m: f"945{m.group(1)}5{m.group(2)}740{m.group(3)}77{m.group(4)}240", text)
    shutil.copy2(path, path.with_name(path.name + "." + STAMP))
    path.write_text(new_text, encoding="utf-8", newline="\n")
    print(f"правлен: {rel} (чисел заменено: {len(hits)})")


for rel in ("README.md", "community/README.md", "community/README.ru.md",
            "community/README.de.md", "community/README.es.md",
            "community/README.hi.md", "community/README.zh.md"):
    refresh_numbers(rel)

# 2. Таблица источников: живой хеш двух правленых файлов.
sources = REPO / "docs" / "03_implementation" / "RELEASE-SOURCES.md"
text = sources.read_text(encoding="utf-8")
pairs = []
for rel in ("community/CHANGELOG.md", "community/CITATION.cff"):
    actual = hashlib.sha256((REPO / rel).read_bytes()).hexdigest()
    m = re.search(rf"\| {re.escape(rel)} \|[^\n]*", text)
    if not m:
        raise SystemExit(f"строка таблицы не найдена: {rel}")
    row = m.group(0)
    hashes = re.findall(r"\b[0-9a-f]{64}\b", row)
    if not hashes:
        raise SystemExit(f"хешей в строке нет: {rel}")
    old_hash = hashes[-1]
    if old_hash == actual:
        print(f"хеш уже верен: {rel}")
        continue
    pairs.append((f"{rel} |" + row.split(f"{rel} |", 1)[1],
                  f"{rel} |" + row.split(f"{rel} |", 1)[1].replace(old_hash, actual)))
if pairs:
    patch("docs/03_implementation/RELEASE-SOURCES.md", pairs)

# 3. Раздел состояния в плане: ревизия, согласие с корпусом, проверки ядра.
patch("docs/00_plan/PLAN.md", [
    ("| активная ревизия | **rev-0777**: 912 файлов / 5 675 узлов / 76 238 рёбер, `capability=full` | `tools/rev_snapshot.py` |",
     "| активная ревизия | **rev-0867**: 945 файлов / 5 740 узлов / 77 240 рёбер, `capability=full` | `tools/rev_snapshot.py` |"),
    ("| сверка ревизии с корпусом | 912 в записи = 912 в скане = 912 путей | `tools/check_corpus_revision.py` |",
     "| сверка ревизии с корпусом | 945 в записи = 945 в скане = 945 путей | `tools/check_corpus_revision.py` |"),
    ("| проверки ядра | **54 файла** (`test_state_isolation.py` добавлен), число проверок — по замеру прогона | `check_all.py --group core` |",
     "| проверки ядра | **54 файла / 1 477 проверок / 0 провалов** (1 568,5 с; два прогона подряд) | `check_all.py --group core` |"),
])
