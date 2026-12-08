"""Массовый провал разбора обязан называть причину, а не число задним числом.

Замер 03.12.2026 (свежая установка из git): `ensure` ответил «индекс отставал и
пересобран», ревизия закрепилась, а фактически не разобралось 710 файлов из 958
(74 %). Причина — `tree-sitter-language-pack` 1.29 скачивал грамматики в
`%LOCALAPPDATA%` и падал с `DownloadError … Access is denied` — лежала в
`file.parse_note`, куда никто не смотрел: тонкий индекс (1 289 узлов вместо
6 989) выглядел нормой.

Проверяется ПОВЕДЕНИЕ, а не написание:

  1. порог: единичный провал молчит, массовый — говорит процентом;
  2. причина называется текстом и числом файлов, а не «есть проблемы»;
  3. подсказка «что делать» появляется для измеренной причины и не появляется
     для незнакомой (подсказка не имеет права быть догадкой);
  4. свёртка причин группирует одинаковые и ограничивает вывод;
  5. `parse_health` читает ревизию и не падает, когда таблицы `file` нет;
  6. `index_status` несёт раздел `parse`, и на здоровом корпусе предупреждение
     пустое — иначе предупреждение перестанут читать.

Приманки: 710 из 958 (должно сработать), 1 из 1000 (не должно), `partial`
вместо `failed` (в предупреждении не участвует), неизвестная причина без
подсказки.
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf.indexer import parse_health, parse_warning, summarize_parse_reasons  # noqa: E402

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


def main() -> int:
    print("1. Порог: молчание на единичном провале")
    check(parse_warning(1000, 0) == "", "нет провалов — нет предупреждения")
    check(parse_warning(1000, 3) == "", "0,3 % — ниже порога, шума нет",
          parse_warning(1000, 3))
    check(parse_warning(0, 0) == "", "пустой корпус — нечего считать")
    check(parse_warning(1000, 50) != "", "5 % — ровно порог, предупреждение есть")

    print("\n2. Массовый провал называет процент и причину")
    reasons = [{"status": "failed", "files": 710,
                "note": "парсер недоступен: DownloadError: Failed to create cache directory"}]
    line = parse_warning(958, 710, reasons)
    check("710 из 958" in line and "74.1 %" in line,
          "числа названы: сколько из скольких и доля", line)
    check("DownloadError" in line, "текст причины доходит до читателя", line)
    check("что делать" in line, "подсказка есть для измеренной причины", line)
    check("tree-sitter-language-pack>=1.20,<1.21" in line,
          "подсказка называет конкретное действие, а не «проверьте настройки»", line)

    unknown = parse_warning(100, 40, [{"status": "failed", "files": 40,
                                       "note": "непонятная причина"}])
    check("что делать" not in unknown,
          "незнакомая причина не получает выдуманного совета", unknown)
    check("непонятная причина" in unknown, "но сама причина названа", unknown)

    print("\n3. Свёртка причин")
    summary = summarize_parse_reasons([
        ("failed", "a"), ("partial", "b"), ("failed", "a"), ("failed", "c"),
    ])
    check(summary[0] == {"status": "failed", "note": "a", "files": 2},
          "одинаковые причины свёрнуты в одну строку с числом", str(summary))
    check(len(summarize_parse_reasons([(f"s{i}", f"n{i}") for i in range(9)])) == 3,
          "вывод ограничен тремя причинами по умолчанию")
    check(sum(item["files"] for item in summary) == 4,
          "сумма свёртки равна числу поданных файлов", str(summary))

    print("\n4. parse_health читает ревизию")
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE file (rev_id TEXT, path TEXT, parse_status TEXT, parse_note TEXT)")
    conn.executemany(
        "INSERT INTO file VALUES (?,?,?,?)",
        [("rev-1", f"src/f{i}.py", "failed", "парсер недоступен: ImportError: x")
         for i in range(6)]
        + [("rev-1", "src/ok.py", "ok", None),
           ("rev-0", "src/old.py", "failed", "чужая ревизия")],
    )
    health = parse_health(conn, "rev-1", {"files_total": 7, "files_failed": 6})
    check(health["files_failed"] == 6 and health["files_total"] == 7,
          "счётчики берутся из покрытия", str(health))
    check(health["reasons"] and health["reasons"][0]["files"] == 6,
          "причина с числом файлов названа", str(health["reasons"]))
    check(all("чужая ревизия" not in item["note"] for item in health["reasons"]),
          "чужая ревизия в причины не попадает (приманка)", str(health["reasons"]))
    check(health["warning"] != "", "6 из 7 — предупреждение есть", str(health["warning"]))

    bare = sqlite3.connect(":memory:")
    quiet = parse_health(bare, "rev-1", {"files_total": 0, "files_failed": 0})
    check(quiet["reasons"] == [] and quiet["warning"] == "",
          "нет таблицы file — пусто, а не исключение", str(quiet))

    print("\n5. index_status несёт раздел parse")
    done = subprocess.run(
        [sys.executable, str(REPO / "tools" / "ragraf.py"), "--json",
         "-p", str(REPO / "config" / "ragraf.yaml"), "query", "index_status"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    payload = None
    for line in (done.stdout or "").splitlines():
        if line.strip().startswith("{"):
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                payload = None
    if payload is None:
        start = (done.stdout or "").find("{")
        try:
            payload = json.loads((done.stdout or "")[start:])
        except Exception:  # noqa: BLE001
            payload = None
    block = ((payload or {}).get("result") or {}).get("parse") or {}
    check(bool(block), "раздел parse присутствует в ответе", str((payload or {}).keys()))
    check(isinstance(block.get("files_total"), int) and "warning" in block,
          "раздел называет файлы и предупреждение", str(block))
    check(block.get("warning") == "",
          "на здоровом корпусе предупреждения нет", str(block.get("warning")))

    print(f"\nИТОГ: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
