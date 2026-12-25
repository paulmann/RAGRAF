"""Пассаж по структуре документа (passage-from-outline): Markdown и JSON.

Замер/идея 02.12.2026 (GitHub, graphme.io): окно по длине рвёт раздел
посередине, а ссылка ведёт в середину абзаца. Правило: раздел, который
влезает, — один пассаж; крупный раздел — между пунктами под его заголовками;
единица крупнее — между строками; у пассажа два обязательных поля — адрес
(файл и строки) и оценка важности.

Проверяется:
  1. маленький Markdown/JSON — один пассаж на файл;
  2. Markdown с разделами: адреса = разделы, label — путь заголовков,
     важность по уровню (H1 1.0 → H6 0.25), покрытие строк без пропусков;
  3. приманки: `#` внутри ``` не заголовок; раздел H2 не захватывает
     следующий H2; преамбула не теряется; крупный лист режется окнами;
  4. JSON: члены верхнего уровня = пассажи со своим label и важностью 0.9;
     строки с `{`/`}`/`,` внутри не сбивают границы; массив верхнего уровня;
     невалидный JSON/JSONL → окна (None);
  5. сквозной: ensure временного проекта пишет в chunk_map importance/адреса
     для .md/.json, у чанков кода importance NULL;
  6. миграция старой базы без колонки importance (LexVecStore).

Набор герметичен: временные файлы и база, живое состояние не трогается.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile

TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-outline-"))
STATE = TMP / "state"
(STATE / "config").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_CATALOG_DIR"] = str(STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(STATE / "config")

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import indexer as ix  # noqa: E402
from ragraf import ensure as ensure_mod  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402
from ragraf.lexvec import LexVecStore  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


try:
    print("=== 1. Маленький Markdown и JSON — один пассаж ===")
    small_md = "# Заголовок\n\nодин абзац\n"
    out = ix._outline_chunks("a.md", small_md.splitlines(), "markdown",
                             120, 24000, 3)
    check(len(out) == 1, "маленький md — один пассаж", str(len(out)))
    check(out[0].start_line == 1 and out[0].end_line == 3,
          "адрес 1..3", f"{out[0].start_line}.{out[0].end_line}")
    check(out[0].text == small_md.strip("\n"), "текст пассажа = файл")
    small_js = '{\n  "a": 1,\n  "b": [2, 3]\n}\n'
    out = ix._outline_chunks("a.json", small_js.splitlines(), "json",
                             120, 24000, 3)
    check(len(out) == 1 and out[0].importance == 0.9,
          "маленький json — один пассаж 0.9",
          f"{len(out)} / {out[0].importance if out else None}")

    print()
    print("=== 2. Markdown с разделами: адреса, label, важность ===")
    md = ("# Заголовок\n\nвступление\n\n"
          "## Раздел A\nстрока 1\nстрока 2\n\n"
          "### Подраздел A1\nтекст A1\n\n"
          "## Раздел B\n```md\n# не заголовок\n```\nконец B\n")
    lines = md.splitlines()
    chs = ix._outline_chunks("doc.md", lines, "markdown", 3, 24000, 2)
    labels = [c.label for c in chs]
    check(any("Раздел A" in x for x in labels) and
          any("Подраздел A1" in x for x in labels),
          "label — путь заголовков", str(labels))
    check(all("# не заголовок" not in c.label for c in chs),
          "приманка: # внутри ``` не заголовок")
    imp = {c.label: c.importance for c in chs}
    check(imp.get("Заголовок") == 1.0, "важность H1 = 1.0", str(imp))
    check(any(v == 0.85 for v in imp.values()), "важность H2 = 0.85")
    check(any(v == 0.7 for v in imp.values()), "важность H3 = 0.7")
    check(ix._outline_importance(6) == 0.25, "важность H6 = 0.25")
    check(ix._outline_importance(0) == 0.5, "преамбула/без заголовков = 0.5")
    covered = [ln for c in chs for ln in range(c.start_line, c.end_line + 1)]
    check(sorted(covered) == list(range(1, len(lines) + 1)),
          "покрытие строк без пропусков и дублей",
          f"покрыто {len(covered)} из {len(lines)}")
    by_range = {(c.start_line, c.end_line): c for c in chs}
    a = by_range.get((5, 8))
    check(a is not None and a.text == "\n".join(lines[4:8]),
          "пассаж раздела A = его строки", str(a.text[:40] if a else None))
    check("Раздел B" in " ".join(c.label for c in chs
                                 if c.start_line >= 12),
          "раздел B отделён от A")
    for c in chs:
        rng = lines[c.start_line - 1:c.end_line]
        check(c.text == "\n".join(rng),
              f"текст пассажа {c.start_line}-{c.end_line} = строки файла")

    print()
    print("=== 3. Приманки Markdown: длинный лист, преамбула, вложенность ===")
    big_md = "## Большой\n" + "\n".join(f"строка {i}" for i in range(1, 11))
    big = ix._outline_chunks("big.md", big_md.splitlines(), "markdown",
                             4, 24000, 2)
    check(len(big) >= 3, "крупный лист режется окнами", str(len(big)))
    check(all(c.importance == 0.85 for c in big),
          "окна наследуют важность раздела 0.85")
    cover = [ln for c in big for ln in range(c.start_line, c.end_line + 1)]
    check(sorted(cover) == list(range(1, 12)),
          "окна покрывают лист без пропусков")
    pre = "Авторы: x\n# Заголовок\n## A\nстрока1\nстрока2\nстрока3\n"
    pch = ix._outline_chunks("pre.md", pre.splitlines(), "markdown",
                             3, 24000, 2)
    pc = [ln for c in pch for ln in range(c.start_line, c.end_line + 1)]
    check(sorted(pc) == list(range(1, 7)), "преамбула не потеряна", str(pc))
    check(pch[0].start_line == 1, "первый пассаж начинается со строки 1")
    nohead = "\n".join(f"строка {i}" for i in range(1, 20)) + "\n"
    nh = ix._outline_chunks("plain.md", nohead.splitlines(), "markdown",
                            5, 24000, 2)
    check(len(nh) >= 3 and all(c.importance == 0.5 for c in nh),
          "файл без заголовков — окна с важностью 0.5", str(len(nh)))
    ncover = [ln for c in nh for ln in range(c.start_line, c.end_line + 1)]
    check(sorted(ncover) == list(range(1, 20)),
          "файл без заголовков покрыт без пропусков")

    print()
    print("=== 4. JSON: члены верхнего уровня, массив, отказ ===")
    doc = {
        "alpha": [1, 2, 3],
        "beta": {"x": "}," , "y": [4, 5]},
        "gamma": 7,
    }
    # Фикстура размера > max_lines (3) делает разрез по членам.
    text = json.dumps(doc, ensure_ascii=False, indent=2)
    jlines = text.splitlines()
    jch = ix._outline_chunks("big.json", jlines, "json", 3, 24000, 2)
    check(jch is not None and len(jch) >= 3,
          "json > лимита — пассажи по членам", str(len(jch) if jch else None))
    jlabels = {c.label for c in jch or []}
    check({"alpha", "beta", "gamma"} <= jlabels,
          "label — имена ключей верхнего уровня", str(sorted(jlabels)))
    check(all(c.importance == 0.9 for c in jch or []),
          "важность членов JSON = 0.9")
    jcov = [ln for c in jch for ln in range(c.start_line, c.end_line + 1)]
    check(not [ln for ln in jcov if ln < 1 or ln > len(jlines)],
          "адреса JSON в границах файла")
    arow = [c for c in jch if c.label == "alpha"][0]
    check(arow.text == "\n".join(jlines[arow.start_line - 1:arow.end_line]),
          "текст члена alpha = его строки файла")
    beta_text = chr(10).join(c.text for c in jch if c.label == "beta")
    check('"x": "},' in beta_text and '"y": [' in beta_text and "4," in beta_text,
          "скобки/запятые внутри строк и вложенность не сбили границы",
          beta_text[:120])
    arr = "[\n  1,\n  {\"k\": 2},\n  3,\n  4\n]\n"
    ach = ix._outline_chunks("a.json", arr.splitlines(), "json", 2, 24000, 1)
    check(ach is not None and any("[0]" in c.label for c in ach),
          "массив верхнего уровня — пассажи [i]",
          str([c.label for c in ach or []]))
    bad = '{\n  "a": [1, 2,]\n}\n'
    check(ix._outline_chunks("bad.json", bad.splitlines(), "json", 2,
                             24000, 1) is None,
          "невалидный JSON → None (окна как раньше)")
    jsonl = "\n".join(json.dumps({"i": i}) for i in range(10)) + "\n"
    check(ix._outline_chunks("data.jsonl", jsonl.splitlines(), "json", 3,
                             24000, 2) is None,
          "JSONL → None (окна как раньше)")
    check(ix._outline_chunks("x.py", ["print(1)"], "python", 3,
                             24000, 2) is None,
          "кодовый язык → None (окна как раньше)")

    print()
    print("=== 5. Сквозной: ensure пишет importance в chunk_map ===")
    proj = TMP / "outline_proj"
    proj.mkdir(parents=True, exist_ok=True)
    (proj / ".gitignore").write_text(".work/\n", encoding="utf-8")
    for name in ("alpha", "beta", "gamma"):
        (proj / f"{name}.py").write_text(
            f"def {name}_fn(x):\n    return x\n", encoding="utf-8")
    md_lines = []
    for sec in ("First", "Second", "Third"):
        md_lines.append(f"## {sec}")
        md_lines.extend(f"line {sec} {i}" for i in range(1, 45))
        md_lines.append("")
    (proj / "README.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    conf = {"one": list(range(1, 41)), "two": list(range(41, 81)),
            "three": list(range(81, 121))}
    (proj / "conf.json").write_text(
        json.dumps(conf, indent=2) + "\n", encoding="utf-8")

    out = ensure_mod.ensure(proj, create=True, index=True)
    check(out.status in ("created", "reindexed"),
          "временный проект проиндексирован", f"{out.status}: {out.reason}")
    cfg = load_config(out.config) if out.config else None
    conn = sqlite3.connect(f"file:{cfg.lexvec_db}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rev = out.rev_id
    md_rows = conn.execute(
        "SELECT chunk_id, start_line, end_line, importance, tokens FROM chunk_map"
        " WHERE rev_id = ? AND path = 'README.md' ORDER BY start_line",
        (rev,)).fetchall()
    check(len(md_rows) >= 3, "README.md — 3 раздела-пассажа", str(len(md_rows)))
    check(all(r["importance"] is not None for r in md_rows),
          "у пассажей md есть важность",
          str([r["importance"] for r in md_rows]))
    check(all(r["importance"] == 0.85 for r in md_rows),
          "раздел H2 → важность 0.85",
          str([r["importance"] for r in md_rows]))
    check(md_rows[0]["start_line"] == 1 and md_rows[0]["end_line"] < 120,
          "адрес первого пассажа — раздел, а не окно 120 строк",
          f"{md_rows[0]['start_line']}..{md_rows[0]['end_line']}")
    js_rows = conn.execute(
        "SELECT chunk_id, start_line, end_line, importance FROM chunk_map"
        " WHERE rev_id = ? AND path = 'conf.json' ORDER BY start_line",
        (rev,)).fetchall()
    check(len(js_rows) == 3, "conf.json — 3 члена-пассажа", str(len(js_rows)))
    check(all(r["importance"] == 0.9 for r in js_rows),
          "члены JSON → важность 0.9",
          str([r["importance"] for r in js_rows]))
    code_rows = conn.execute(
        "SELECT COUNT(*) AS n, SUM(importance IS NULL) AS nulls FROM chunk_map"
        " WHERE rev_id = ? AND path = 'alpha.py'", (rev,)).fetchone()
    check(code_rows["n"] > 0 and code_rows["nulls"] == code_rows["n"],
          "у чанков кода importance NULL («не пассаж»)",
          f"{dict(code_rows)}")
    # Текст пассажа из chunk_text = строки файла в его диапазоне.
    md_text = (proj / "README.md").read_text(encoding="utf-8").splitlines()
    first_id = md_rows[0]["chunk_id"]
    got = conn.execute(
        "SELECT text FROM chunk_text WHERE rev_id = ? AND chunk_id = ?",
        (rev, first_id)).fetchone()
    want = "\n".join(md_text[md_rows[0]["start_line"] - 1:
                             md_rows[0]["end_line"]])
    check(got is not None and got["text"] == want,
          "текст пассажа в chunk_text = строки файла диапазона")
    conn.close()

    print()
    print("=== 6. Миграция старой базы: колонка importance ===")
    old_db = TMP / "old_lex.sqlite"
    c = sqlite3.connect(str(old_db))
    c.execute("CREATE TABLE chunk_map (rev_id TEXT, chunk_id TEXT, source_kind TEXT,"
              " path TEXT, node_id TEXT, start_line INTEGER, end_line INTEGER,"
              " lang TEXT, tokens INTEGER, doc_role TEXT)")
    c.commit()
    c.close()
    lv = LexVecStore.__new__(LexVecStore)
    lv.conn = sqlite3.connect(str(old_db))
    lv.conn.row_factory = sqlite3.Row
    lv._migrate_doc_role()
    cols = {r["name"] for r in lv.conn.execute("PRAGMA table_info(chunk_map)")}
    check("importance" in cols, "миграция добавила importance",
          str(sorted(cols)))
    lv._migrate_doc_role()
    cols2 = {r["name"] for r in lv.conn.execute("PRAGMA table_info(chunk_map)")}
    check(cols2 == cols, "повторная миграция безопасна (идемпотентна)")
    lv.conn.close()
finally:
    saved = {k: os.environ.get(k) for k in
             ("RAGRAF_CATALOG_DIR", "RAGRAF_CONFIG_DIR")}
    for k in saved:
        os.environ.pop(k, None)
    shutil.rmtree(TMP, ignore_errors=True)
    for k, v in saved.items():
        if v is not None:
            os.environ[k] = v

print()
print(f"итог: пройдено {PASS}, провалено {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
