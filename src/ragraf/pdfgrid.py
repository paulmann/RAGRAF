"""Сетка PDF: полосы и ячейки → цельные строки таблицы.

Идея `pdf-grid-table-rows` (Habr 1127324, arXiv:2605.00318, arXiv:2511.06582).
PDF отдаёт слова в порядке потока: номер пункта, название и цена одной строки
таблицы оказываются на разных концах страницы. Здесь строки восстанавливаются
по линиям сетки: горизонтальные отрезки дают полосы, вертикальные — ячейки;
ячейки одной полосы собираются в один текстовый блок. Шапка валюты/колонки
приписывается значению (`RUB: —`), надстрочные сноски и слова за краем
страницы отбрасываются, шапка переносится на следующую страницу.
"""
from __future__ import annotations

import re
from typing import Any

_CURRENCY_RE = re.compile(
    r"\b(RUB|USD|EUR|BYN|KZT|UAH|PLN|GBP|CNY|JPY|CHF)\b|([₽$€£¥])",
    re.IGNORECASE)
_SUPER_RE = re.compile(r"[¹²³⁴⁵⁶⁷⁸⁹⁰]+")
_WS_RE = re.compile(r"\s+")
_TOL = 2.0


def _coord(value: Any, index: int) -> float:
    try:
        return float(value[index])
    except (TypeError, IndexError, ValueError):
        return float(value)


def _segments(drawings: list[dict], rect: Any) -> tuple[list[tuple], list[tuple]]:
    """Горизонтальные и вертикальные отрезки внутри страницы."""
    hlines: list[tuple[float, float, float]] = []
    vlines: list[tuple[float, float, float]] = []
    left, top = float(rect.x0), float(rect.y0)
    right, bottom = float(rect.x1), float(rect.y1)

    def add_segment(x0: float, y0: float, x1: float, y1: float) -> None:
        if min(x0, x1) < left - _TOL or max(x0, x1) > right + _TOL:
            return
        if min(y0, y1) < top - _TOL or max(y0, y1) > bottom + _TOL:
            return
        if abs(y0 - y1) <= _TOL and abs(x1 - x0) >= 4.0:
            hlines.append(((y0 + y1) / 2.0, min(x0, x1), max(x0, x1)))
        elif abs(x0 - x1) <= _TOL and abs(y1 - y0) >= 4.0:
            vlines.append(((x0 + x1) / 2.0, min(y0, y1), max(y0, y1)))

    for drawing in drawings or []:
        items = drawing.get("items") if isinstance(drawing, dict) else None
        for item in items or []:
            if not isinstance(item, (tuple, list)) or len(item) < 2:
                continue
            kind = item[0]
            if kind == "l" and len(item) >= 3:
                p1, p2 = item[1], item[2]
                add_segment(_coord(p1, 0), _coord(p1, 1),
                            _coord(p2, 0), _coord(p2, 1))
            elif kind == "re" and len(item) >= 2:
                box = item[1]
                try:
                    x0, y0, x1, y1 = (float(box.x0), float(box.y0),
                                      float(box.x1), float(box.y1))
                except (AttributeError, TypeError, ValueError):
                    continue
                add_segment(x0, y0, x1, y0)
                add_segment(x0, y1, x1, y1)
                add_segment(x0, y0, x0, y1)
                add_segment(x1, y0, x1, y1)
    return hlines, vlines


def _cluster(values: list[float], tol: float = _TOL) -> list[float]:
    out: list[float] = []
    for value in sorted(values):
        if out and abs(value - out[-1]) <= tol:
            out[-1] = (out[-1] + value) / 2.0
        else:
            out.append(value)
    return out


def _spans(page: Any, rect: Any) -> list[dict]:
    """Текстовые span'ы без надстрочных сносок и слов за краем страницы."""
    raw: list[dict] = []
    data = page.get_text("dict") or {}
    for block in data.get("blocks") or []:
        if not isinstance(block, dict):
            continue
        for line in block.get("lines") or []:
            for span in line.get("spans") or []:
                if not isinstance(span, dict):
                    continue
                text = str(span.get("text") or "")
                if not text.strip():
                    continue
                bbox = span.get("bbox") or (0, 0, 0, 0)
                x0, y0, x1, y1 = (float(bbox[0]), float(bbox[1]),
                                  float(bbox[2]), float(bbox[3]))
                if (x0 < float(rect.x0) - _TOL or x1 > float(rect.x1) + _TOL
                        or y0 < float(rect.y0) - _TOL or y1 > float(rect.y1) + _TOL):
                    continue
                origin = span.get("origin") or (x0, y1)
                raw.append({"text": text, "size": float(span.get("size") or 0.0),
                            "bbox": (x0, y0, x1, y1),
                            "x": float(origin[0]), "y": float(origin[1])})
    # Надстрочная сноска: кегль заметно меньше соседних span'ов и поднята выше.
    # Сравнение по соседству (8 pt по вертикали), а не только по своей строке:
    # мелкая «2» может лежать на 3 pt выше и попасть в отдельную строку.
    kept: list[dict] = []
    for span in raw:
        near = [other for other in raw
                if abs(other["y"] - span["y"]) <= 8.0
                and abs(other["x"] - span["x"]) <= 150.0]
        max_size = max((other["size"] for other in near), default=0.0)
        baseline = max((other["y"] for other in near), default=span["y"])
        superscript = (max_size > 0 and span["size"] < max_size * 0.75
                       and span["y"] < baseline - 1.0)
        if superscript:
            continue
        span["text"] = _SUPER_RE.sub("", span["text"])
        if span["text"].strip():
            kept.append(span)
    return sorted(kept, key=lambda s: (s["y"], s["x"]))


def _table_regions(hlines: list[tuple], vlines: list[tuple],
                   rect: Any) -> list[dict]:
    """Найти прямоугольные сетки: полосы с не меньше чем двумя вертикалями."""
    ys = _cluster([line[0] for line in hlines])
    xs = _cluster([line[0] for line in vlines])
    if len(ys) < 2 or len(xs) < 2:
        return []
    valid_bands: list[tuple[float, float, list[float]]] = []
    for y0, y1 in zip(ys, ys[1:]):
        if y1 - y0 < 3.0:
            continue
        mid = (y0 + y1) / 2.0
        cols = sorted({round(v[0], 1) for v in vlines
                       if v[1] - _TOL <= mid <= v[2] + _TOL})
        cols = _cluster(cols)
        if len(cols) >= 2:
            valid_bands.append((y0, y1, cols))
    regions: list[dict] = []
    current: list[tuple[float, float, list[float]]] = []
    for band in valid_bands:
        if current and abs(band[0] - current[-1][1]) <= _TOL + 0.5:
            current.append(band)
        else:
            if current:
                regions.append(_region_from_bands(current))
            current = [band]
    if current:
        regions.append(_region_from_bands(current))
    return [region for region in regions if region["rows_bounds"]]


def _region_from_bands(bands: list[tuple[float, float, list[float]]]) -> dict:
    x_values = sorted({x for _, _, cols in bands for x in cols})
    x_values = _cluster(x_values)
    y_bounds = _cluster([bands[0][0], *[b[1] for b in bands]])
    return {"x": x_values, "y": y_bounds, "rows_bounds": bands,
            "bbox": (min(x_values), min(y_bounds), max(x_values), max(y_bounds))}


def _clean_cell(parts: list[str]) -> str:
    text = " ".join(parts).replace("\u00ad", "-")
    return _WS_RE.sub(" ", text).strip()


def _currency_tag(header: str) -> str:
    text = str(header or "")
    match = _CURRENCY_RE.search(text)
    if not match:
        return ""
    return (match.group(1) or match.group(2) or "").upper()


def _extract_table(region: dict, spans: list[dict]) -> dict:
    x_values, y_values = region["x"], region["y"]
    rows: list[list[str]] = []
    for y0, y1 in zip(y_values, y_values[1:]):
        if y1 - y0 < 2.0:
            continue
        cells: list[str] = []
        for x0, x1 in zip(x_values, x_values[1:]):
            inside = [s for s in spans
                      if x0 - 1.0 <= (s["bbox"][0] + s["bbox"][2]) / 2.0 <= x1 + 1.0
                      and y0 - 1.0 <= (s["bbox"][1] + s["bbox"][3]) / 2.0 <= y1 + 1.0]
            cells.append(_clean_cell([s["text"] for s in inside]))
        if any(cells):
            rows.append(cells)
    return {"bbox": region["bbox"], "rows": rows}


def _looks_like_data(row: list[str]) -> bool:
    return any(any(ch.isdigit() for ch in cell) or cell.strip() in ("—", "-", "–")
               for cell in row)


def render_tables(tables: list[dict], prior_header: list[str] | None = None
                  ) -> tuple[list[str], list[str] | None]:
    """Строки таблиц как отдельные блоки; вернуть строки и шапку для переноса."""
    out: list[str] = []
    header = prior_header
    for table in tables:
        rows = [list(row) for row in table.get("rows") or [] if any(row)]
        if not rows:
            continue
        if header and len(header) == len(rows[0]) and _looks_like_data(rows[0]):
            table_header = list(header)
            out.append(" | ".join(table_header))
        else:
            table_header = rows[0]
            header = table_header
            out.append(" | ".join(table_header))
            rows = rows[1:]
        for row in rows:
            rendered: list[str] = []
            for index, cell in enumerate(row):
                value = cell.strip()
                tag = _currency_tag(table_header[index]
                                    if index < len(table_header) else "")
                if tag and value:
                    value = f"{tag}: {value}"
                rendered.append(value)
            if any(rendered):
                out.append(" | ".join(rendered))
        table["rendered"] = out[-max(1, len(rows) + 1):]
    return out, header


def layout_page(page: Any, prior_header: list[str] | None = None) -> dict:
    """Текст страницы с сеточными таблицами; строки таблицы — отдельные блоки."""
    rect = page.rect
    drawings = page.get_drawings() or []
    hlines, vlines = _segments(drawings, rect)
    spans = _spans(page, rect)
    regions = _table_regions(hlines, vlines, rect)
    tables = [_extract_table(region, spans) for region in regions]
    tables = [t for t in tables if t.get("rows")]
    boxes = [t["bbox"] for t in tables]

    def in_table(span: dict) -> bool:
        cx = (span["bbox"][0] + span["bbox"][2]) / 2.0
        cy = (span["bbox"][1] + span["bbox"][3]) / 2.0
        return any(b[0] - 1 <= cx <= b[2] + 1 and b[1] - 1 <= cy <= b[3] + 1
                   for b in boxes)

    regular = [s for s in spans if not in_table(s)]
    lines: list[tuple[float, float, str]] = []
    for span in regular:
        if lines and abs(span["y"] - lines[-1][0]) <= max(2.5, span["size"] * 0.25):
            y, x, text = lines[-1]
            lines[-1] = (y, x, (text + " " + span["text"]).strip())
        else:
            lines.append((span["y"], span["x"], span["text"].strip()))
    entries: list[tuple[float, str]] = [(y, text) for y, _, text in lines]
    table_lines, header = render_tables(tables, prior_header)
    for table, block in zip(tables, _split_table_lines(tables, table_lines)):
        entries.append((float(table["bbox"][1]), "\n".join(block)))
    entries.sort(key=lambda item: item[0])
    text = "\n".join(part for _, part in entries if part.strip()).strip()
    return {"text": text, "tables": len(tables), "header": header,
            "table_blocks": table_lines}


def _split_table_lines(tables: list[dict], lines: list[str]) -> list[list[str]]:
    """Разложить общие строки таблиц по таблицам (для вставки по y)."""
    blocks: list[list[str]] = []
    cursor = 0
    for table in tables:
        rendered = table.get("rendered") or []
        take = len(rendered) or 1
        blocks.append(lines[cursor:cursor + take])
        cursor += take
    if cursor < len(lines) and blocks:
        blocks[-1].extend(lines[cursor:])
    return blocks


def render_page_from_fitz(page: Any, prior_header: list[str] | None = None) -> dict:
    return layout_page(page, prior_header=prior_header)
