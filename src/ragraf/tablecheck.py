"""Сверка разобранной таблицы с картинкой её региона (table-region-check).

Зачем
    Парсер таблиц ошибается тихо: сдвинутая колонка, слитая ячейка или
    пропущенное число выглядят как обычные данные. Здесь второй взгляд на
    разобранное: регион таблицы обводится на отрендеренной странице
    (`docvisual.render`, кроп именно региона, а не всей страницы), и отчёт
    называет расхождение. Данные НЕ переписываются: только отчёт.

Два глаза
    1. Структурные проверки (`structural_checks`) — детерминированно, без
       модели: рваные строки (длина не как у шапки — частый симптом сдвига или
       слитой ячейки), пустые строки/ячейки шапки, число числовых ячеек.
    2. Модель с изображением — если провайдер её принимает. В `LLMClient`
       RAGRAF изображения не передаются (`llm.py` не содержит image/vision),
       поэтому по умолчанию честная граница `vision_unavailable`, а промпт
       (`build_vision_prompt`) и разбор ответа (`parse_vision_answer`) готовы
       для внешнего вызова: модель судит ОДНУ таблицу и возвращает JSON.

Границы
    Модуль не создаёт операцию и не вызывает сеть сам; это стенд/заготовка
    для будущего подключения vision-провайдера. Кроп без зависимостей
    (PyMuPDF/Pillow/openpyxl) даёт `crop.status = error` с причиной, но
    структурная часть отчёта остаётся.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

#: Виды расхождений, которые модель обязана назвать закрытым словарём.
DISCREPANCY_KINDS = ("number", "shift", "merged_cell", "missing", "extra", "other")

TABLE_CHECK_SYSTEM_PROMPT = (
    "Ты сверяешь разобранную таблицу с изображением её региона. На изображении — "
    "одна таблица (кроп региона, не вся страница). Сравни числа, порядок колонок, "
    "слитые и пустые ячейки. Ничего не исправляй и не придумывай: верни ТОЛЬКО "
    "JSON-объект вида {\"matches\": true|false, \"discrepancies\": [{\"kind\": "
    "\"number|shift|merged_cell|missing|extra|other\", \"cell\": \"A1\", \"detail\": "
    "\"...\"}], \"summary\": \"...\"}."
)


class TableCheckError(ValueError):
    """Отказ разбора ответа модели с машинным кодом причины."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def normalise_rows(rows: Any) -> list[list[str]]:
    """Строки таблицы в `list[list[str]]`: None → пустая строка, всё — текст."""
    out: list[list[str]] = []
    for row in rows or []:
        cells = list(row) if isinstance(row, (list, tuple)) else [row]
        out.append(["" if value is None else str(value) for value in cells])
    return out


def structural_checks(rows: Any) -> dict[str, Any]:
    """Детерминированные проверки разобранной таблицы (без модели).

    Флаги — не приговор, а расхождения формы, которые видно без картинки:
    `ragged_row` (длина строки не совпала с шириной таблицы — симптом сдвига
    или слитой ячейки), `empty_row`, `empty_header`. Ширина таблицы — максимум
    длин непустых строк; шапка — первая непустая строка.
    """
    table = normalise_rows(rows)
    nonempty = [i for i, row in enumerate(table) if any(cell.strip() for cell in row)]
    width = max((len(table[i]) for i in nonempty), default=0)
    flags: list[dict[str, Any]] = []
    header_index = nonempty[0] if nonempty else -1
    for i, row in enumerate(table):
        if i not in nonempty:
            flags.append({"kind": "empty_row", "row": i + 1,
                          "detail": "пустая строка в разобранной таблице"})
            continue
        if len(row) != width:
            flags.append({
                "kind": "ragged_row", "row": i + 1,
                "cells": len(row), "expected": width,
                "detail": (f"строка {i + 1}: ячеек {len(row)}, а ширина таблицы "
                           f"{width} — возможен сдвиг колонки или слитая ячейка"),
            })
        if i == header_index:
            for j, cell in enumerate(row):
                if not cell.strip():
                    flags.append({"kind": "empty_header", "row": i + 1,
                                  "col": j + 1,
                                  "detail": f"пустая ячейка шапки в колонке {j + 1}"})
    numeric = sum(1 for row in table for cell in row if _is_number(cell))
    return {
        "rows": len(table),
        "cols": width,
        "nonempty_rows": len(nonempty),
        "numeric_cells": numeric,
        "flags": flags,
        "problem_count": len(flags),
    }


def _is_number(cell: str) -> bool:
    text = str(cell or "").strip().replace("\u00a0", "").replace(" ", "")
    if not text:
        return False
    text = text.replace(",", ".")
    try:
        float(text)
    except ValueError:
        return False
    return True


def build_vision_prompt(rows: Any) -> dict[str, str]:
    """Промпт для модели с изображением: регион + разобранные строки → JSON."""
    table = normalise_rows(rows)
    parsed = json.dumps(table, ensure_ascii=False)
    return {
        "system": TABLE_CHECK_SYSTEM_PROMPT,
        "user": ("Разобранная парсером таблица (JSON-массив строк):\n" + parsed +
                 "\nСравни с изображением региона и верни только JSON-отчёт."),
    }


def parse_vision_answer(answer: Any) -> dict[str, Any]:
    """Разобрать ответ модели; чужой текст — `TableCheckError(vision_unparsed)`."""
    data = answer
    if isinstance(data, str):
        text = data.strip()
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise TableCheckError("vision_unparsed",
                                  "в ответе модели нет JSON-объекта")
        try:
            data = json.loads(text[start:end + 1])
        except ValueError as exc:
            raise TableCheckError("vision_unparsed",
                                  f"ответ модели не JSON: {exc}") from None
    if not isinstance(data, dict):
        raise TableCheckError("vision_unparsed", "ответ модели — не объект")
    raw_items = data.get("discrepancies")
    if raw_items is None:
        raw_items = []
    if not isinstance(raw_items, list):
        raise TableCheckError("vision_unparsed",
                              "discrepancies должен быть списком")
    items: list[dict[str, Any]] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        kind = str(raw.get("kind") or "other").strip().lower()
        if kind not in DISCREPANCY_KINDS:
            kind = "other"
        items.append({"kind": kind, "cell": str(raw.get("cell") or ""),
                      "detail": str(raw.get("detail") or "")})
    return {"matches": bool(data.get("matches", not items)),
            "discrepancies": items,
            "summary": str(data.get("summary") or ""),
            "parsed": True}


def check_table(rel: str, abs_path: Any, locator: str, rows: Any, *,
                render: Callable[..., dict[str, Any]] | None = None,
                vision: Callable[[dict[str, str], Any], Any] | None = None,
                dpi: int = 120) -> dict[str, Any]:
    """Собрать отчёт: кроп региона, структурные проверки, ответ модели (если есть).

    `render` и `vision` — точки подстановки для проверки/внешнего провайдера;
    по умолчанию `render` — `docvisual.render`, `vision` — None (честная
    граница `vision_unavailable`). Исключения кропа и модели не роняют отчёт:
    причина остаётся в `crop`/`vision`.
    """
    table = normalise_rows(rows)
    structural = structural_checks(table)
    image = None
    crop: dict[str, Any]
    try:
        if render is None:
            from . import docvisual

            render = docvisual.render
        rendered = render(rel, Path(abs_path), locator, dpi=dpi)
        image = rendered.get("image")
        size = list(image.size) if image is not None and hasattr(image, "size") else []
        crop = {"status": "ok", "kind": str(rendered.get("kind") or ""),
                "renderer": str(rendered.get("renderer") or ""),
                "unit": str(rendered.get("unit") or ""),
                "bbox_px": rendered.get("bbox_px"),
                "image_size": size}
    except Exception as exc:  # noqa: BLE001 — отчёт важнее исключения кропа
        code = getattr(exc, "code", type(exc).__name__)
        crop = {"status": "error", "code": str(code),
                "reason": str(getattr(exc, "message", None) or exc)[:300]}

    vision_block: dict[str, Any]
    discrepancies: list[dict[str, Any]] = list(structural["flags"])
    if vision is None:
        vision_block = {
            "used": False, "status": "vision_unavailable",
            "reason": ("модель с изображением не подключена: LLMClient RAGRAF "
                       "принимает только текст (llm.py), внешний vision-провайдер "
                       "не вызывался"),
        }
    elif crop.get("status") != "ok":
        vision_block = {"used": False, "status": "skipped_no_crop",
                        "reason": "кроп региона не получен — модели нечего показать"}
    else:
        try:
            prompt = build_vision_prompt(table)
            answer = vision(prompt, image)
            parsed = parse_vision_answer(answer)
            vision_block = {"used": True, "status": "ok", **parsed}
            for item in parsed["discrepancies"]:
                discrepancies.append(dict(item, source="vision"))
        except TableCheckError as exc:
            vision_block = {"used": True, "status": "error", "code": exc.code,
                            "reason": exc.message}
        except Exception as exc:  # noqa: BLE001
            vision_block = {"used": True, "status": "error",
                            "code": type(exc).__name__, "reason": str(exc)[:300]}

    if discrepancies:
        verdict = "discrepancy"
    elif vision_block.get("used") and vision_block.get("status") == "ok":
        verdict = "match"
    else:
        verdict = "structural_only"
    return {
        "rel": str(rel),
        "locator": str(locator),
        "source": "tablecheck",
        "rewrites_data": False,
        "crop": crop,
        "parsed": {"rows": len(table), "cols": structural["cols"]},
        "structural": structural,
        "discrepancies": discrepancies,
        "vision": vision_block,
        "verdict": verdict,
    }
