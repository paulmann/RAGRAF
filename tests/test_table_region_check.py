"""table-region-check: структурные проверки, кроп региона и честная vision-граница.

Запуск: python tests/test_table_region_check.py

Что проверяется:
  1. `structural_checks` — чистая таблица без флагов; рваная строка, пустая
     шапка и пустая строка дают флаги с номерами; числа считаются.
  2. `build_vision_prompt` несёт разобранные строки и требует JSON;
     `parse_vision_answer` разбирает чистый JSON, JSON в тексте и кодовом
     блоке, нормализует чужой `kind` в `other`, чужой ответ — `vision_unparsed`.
  3. `check_table`: без vision — `vision_unavailable` и `structural_only` (или
     `discrepancy` при структурном флаге); с моделью — расхождение модели
     попадает в `discrepancies`, вердикт `discrepancy`; чистая модель —
     `match`; ошибка кропа не роняет структурную часть; данные не меняются.
  4. Живой кроп XLSX через `docvisual.render` (если openpyxl/Pillow есть):
     `crop.status == ok`, регион обрезан, а не вся страница.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import tablecheck  # noqa: E402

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


class FakeImage:
    size = (320, 180)


def fake_render_ok(rel, abs_path, locator, dpi=120):
    return {"kind": "xlsx_sheet", "renderer": "pillow-grid", "unit": "cell",
            "bbox_px": [0, 0, 320, 180], "image": FakeImage()}


def main() -> int:
    print("\n=== 1. Структурные проверки ===")
    clean = [["ID", "Name", "Amount"], ["1", "Alpha", "100.5"], ["2", "Beta", "200"]]
    st = tablecheck.structural_checks(clean)
    check(st["rows"] == 3 and st["cols"] == 3, "чистая таблица: 3×3", str(st))
    check(st["flags"] == [] and st["problem_count"] == 0, "чистая таблица без флагов")
    check(st["numeric_cells"] >= 3, "числовые ячейки считаются", str(st["numeric_cells"]))
    ragged = [list(r) for r in clean]
    ragged[1] = ["1", "Alpha"]          # нет Amount
    st2 = tablecheck.structural_checks(ragged)
    kinds = [f["kind"] for f in st2["flags"]]
    check("ragged_row" in kinds, "рваная строка даёт ragged_row", str(st2["flags"]))
    rr = next(f for f in st2["flags"] if f["kind"] == "ragged_row")
    check(rr["row"] == 2 and rr["cells"] == 2 and rr["expected"] == 3,
          "ragged_row называет строку, число ячеек и ширину", str(rr))
    empty_head = [["", "Name", "Amount"], ["1", "A", "2"]]
    check(any(f["kind"] == "empty_header" for f in
              tablecheck.structural_checks(empty_head)["flags"]),
          "пустая ячейка шапки — empty_header")
    empty_row = [list(r) for r in clean] + [["", "", ""]]
    check(any(f["kind"] == "empty_row" for f in
              tablecheck.structural_checks(empty_row)["flags"]),
          "пустая строка — empty_row")
    check(tablecheck.normalise_rows([[None, 1], "x"]) == [["", "1"], ["x"]],
          "normalise_rows: None → пустая строка, число → текст")

    print("\n=== 2. Промпт и разбор ответа модели ===")
    prompt = tablecheck.build_vision_prompt(clean)
    check("ID" in prompt["user"] and "JSON" in prompt["system"],
          "промпт несёт строки таблицы и требование JSON")
    ok = tablecheck.parse_vision_answer(
        'Вот отчёт: {"matches": false, "discrepancies": '
        '[{"kind": "shift", "cell": "B2", "detail": "колонки сдвинуты"}], '
        '"summary": "сдвиг"}')
    check(ok["matches"] is False and ok["discrepancies"][0]["kind"] == "shift",
          "JSON в тексте разобран", str(ok))
    fenced = tablecheck.parse_vision_answer(
        '```json\n{"matches": true, "discrepancies": []}\n```')
    check(fenced["matches"] is True and fenced["discrepancies"] == [],
          "JSON в кодовом блоке разобран")
    odd = tablecheck.parse_vision_answer(
        '{"discrepancies": [{"kind": "выдумка", "cell": "A1"}]}')
    check(odd["discrepancies"][0]["kind"] == "other",
          "чужой kind нормализован в other", str(odd))
    try:
        tablecheck.parse_vision_answer("не JSON вовсе")
        check(False, "чужой ответ — vision_unparsed")
    except tablecheck.TableCheckError as exc:
        check(exc.code == "vision_unparsed", "чужой ответ — vision_unparsed", exc.code)

    print("\n=== 3. check_table: vision, кроп и отсутствие перезаписи ===")
    rows_before = [list(r) for r in ragged]
    rep = tablecheck.check_table("demo.xlsx", "demo.xlsx", "demo.xlsx:sheet=Data!A1:C3", ragged,
                                 render=fake_render_ok)
    check(rep["vision"]["status"] == "vision_unavailable",
          "без vision — честная граница vision_unavailable", str(rep["vision"]))
    check(rep["verdict"] == "discrepancy", "ragged_row даёт verdict discrepancy",
          rep["verdict"])
    check(rep["crop"]["status"] == "ok" and rep["crop"]["image_size"] == [320, 180],
          "кроп региона описан", str(rep["crop"]))
    check(ragged == rows_before, "данные не переписаны (вход не изменён)")
    rep_clean = tablecheck.check_table("demo.xlsx", "demo.xlsx", "demo.xlsx:sheet=Data!A1:C3", clean,
                                       render=fake_render_ok)
    check(rep_clean["verdict"] == "structural_only",
          "чистая таблица без vision — structural_only", rep_clean["verdict"])

    def vision_shift(prompt, image):
        return ('{"matches": false, "discrepancies": [{"kind": "number", '
                '"cell": "C2", "detail": "100.5 vs 100"}], "summary": "число"}')

    rep_v = tablecheck.check_table("demo.xlsx", "demo.xlsx", "demo.xlsx:sheet=Data!A1:C3", clean,
                                   render=fake_render_ok, vision=vision_shift)
    check(rep_v["vision"]["used"] is True and rep_v["vision"]["status"] == "ok",
          "модель вызвана, ответ разобран", str(rep_v["vision"]))
    check(rep_v["verdict"] == "discrepancy"
          and any(d.get("source") == "vision" for d in rep_v["discrepancies"]),
          "расхождение модели попало в discrepancies", str(rep_v["discrepancies"]))

    def vision_clean(prompt, image):
        return '{"matches": true, "discrepancies": [], "summary": "ok"}'

    rep_m = tablecheck.check_table("demo.xlsx", "demo.xlsx", "demo.xlsx:sheet=Data!A1:C3", clean,
                                   render=fake_render_ok, vision=vision_clean)
    check(rep_m["verdict"] == "match", "чистая модель — match", rep_m["verdict"])

    def render_fail(rel, abs_path, locator, dpi=120):
        raise tablecheck.TableCheckError("not_found", "файла нет")

    rep_f = tablecheck.check_table("demo.xlsx", "demo.xlsx", "demo.xlsx:sheet=Data!A1:C3", clean,
                                   render=render_fail, vision=vision_clean)
    check(rep_f["crop"]["status"] == "error" and rep_f["crop"]["code"] == "not_found",
          "ошибка кропа названа кодом", str(rep_f["crop"]))
    check(rep_f["vision"]["status"] == "skipped_no_crop",
          "без кропа модель не вызывается")
    check(rep_f["structural"]["flags"] == [], "структурная часть осталась", str(rep_f))

    print("\n=== 4. Живой кроп XLSX через docvisual ===")
    try:
        import openpyxl
        from ragraf import docvisual

        work = pathlib.Path(tempfile.mkdtemp(prefix="ragraf_tablecheck_test_"))
        path = work / "demo.xlsx"
        book = openpyxl.Workbook()
        sh = book.active
        sh.title = "Data"
        sh.append(["ID", "Name", "Amount"])
        sh.append([1, "Alpha", 100.5])
        sh.append([2, "Beta", 200])
        book.save(path)
        book.close()
        real = tablecheck.check_table("demo.xlsx", path, "demo.xlsx:sheet=Data!A1:C3", clean)
        check(real["crop"]["status"] == "ok",
              "docvisual отрисовал регион XLSX", str(real["crop"]))
        check(real["crop"]["kind"] and real["crop"]["image_size"][0] > 0,
              "у кропа есть вид и размер", str(real["crop"]))
        check(real["vision"]["status"] == "vision_unavailable",
              "без vision-провайдера — граница названа")
        check(real["structural"]["rows"] == 3, "структурная часть считает строки")
    except Exception as exc:  # noqa: BLE001
        check(False, "живой кроп XLSX", f"{type(exc).__name__}: {exc}")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
