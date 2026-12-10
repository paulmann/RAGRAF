"""Патч src/ragraf/provenance.py: каскад устаревания по рёбрам факт → факт.

Правило: каждая замена обязана встретиться РОВНО один раз, иначе скрипт падает,
не записав файл. Иначе «починил» превращается в «переписал не то место».
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
TARGET = ROOT / "src" / "ragraf" / "provenance.py"

text = TARGET.read_bytes().decode("utf-8")


def replace_once(old: str, new: str, label: str) -> None:
    global text
    count = text.count(old)
    if count != 1:
        print(f"[FAIL] {label}: вхождений {count}, нужно 1")
        sys.exit(1)
    text = text.replace(old, new)
    print(f"[ok ] {label}")


# --- 1. Таблица пометок ----------------------------------------------------
replace_once(
    'CREATE INDEX IF NOT EXISTS idx_derivation_input ON derivation_edge(rev_id, input_fact_id);\n"""',
    'CREATE INDEX IF NOT EXISTS idx_derivation_input ON derivation_edge(rev_id, input_fact_id);\n'
    "\n"
    "-- Пометки устаревания по рёбрам факт -> факт. Отдельная таблица, а не\n"
    "-- колонка в `stale_edge` журнала управления: факты считаются по `rev_id`\n"
    "-- в документном хранилище, рёбра кода — по `index_rev` в другом файле.\n"
    "-- Одна таблица на два хранилища склеила бы разные часы.\n"
    "CREATE TABLE IF NOT EXISTS fact_stale (\n"
    "  rev_id        TEXT NOT NULL,\n"
    "  fact_id       TEXT NOT NULL,\n"
    "  cause_fact_id TEXT NOT NULL,\n"
    "  input_fact_id TEXT NOT NULL,\n"
    "  distance      INTEGER NOT NULL,\n"
    "  provenance    TEXT NOT NULL,\n"
    "  reason        TEXT NOT NULL,\n"
    "  marked_at     TEXT NOT NULL,\n"
    "  acked_at      TEXT,\n"
    "  PRIMARY KEY (rev_id, fact_id, cause_fact_id)\n"
    ");\n"
    'CREATE INDEX IF NOT EXISTS idx_fact_stale_rev ON fact_stale(rev_id, fact_id);\n"""',
    "DDL fact_stale",
)

# --- 2. Хвост: _walk, dependents через _walk, каскад ----------------------
MARK = "def dependents(conn: sqlite3.Connection, rev_id: str, ref: str, *,\n"
position = text.find(MARK)
if position < 0:
    print("[FAIL] не найден dependents")
    sys.exit(1)

TAIL = '''def _walk(conn: sqlite3.Connection, rev_id: str, seed_ids: set[str],
          depth: int) -> tuple[list[dict[str, Any]], set[str], int, dict[str, str]]:
    """Обход рёбер деривации в ширину до `depth`.

    Возвращает (строки, за_пределом, отвергнуто, откуда_пришли). Общий обход для
    `dependents` и `cascade`: два обхода одного графа расходятся на первой правке
    — один считает `outside_cap`, другой молча обрезает, и «ничего не зависит»
    становится неотличимо от «не смотрели».

    `outside_cap` называется отдельно, потому что «обрезано» и «не зависит» —
    разные ответы. Строка без адреса не выдаётся: её нельзя открыть.
    """
    seen: set[str] = set(seed_ids)
    frontier = sorted(seed_ids)
    out: list[dict[str, Any]] = []
    outside: set[str] = set()
    rejected = 0
    where_from: dict[str, str] = {}
    for step in range(1, depth + 1):
        nxt: list[str] = []
        for current in frontier:
            rows = conn.execute(
                "SELECT derived_fact_id FROM derivation_edge WHERE rev_id = ?"
                " AND input_fact_id = ? ORDER BY derived_fact_id",
                (rev_id, current),
            ).fetchall()
            for row in rows:
                dep = str(row[0])
                if dep in seen:
                    continue
                seen.add(dep)
                nxt.append(dep)
                where_from.setdefault(dep, current)
        if not nxt:
            break
        found = facts_by_ids(conn, rev_id, nxt)
        for dep in nxt:
            item = found.get(dep)
            if item is None:
                rejected += 1
                continue
            locator = str(item.get("locator") or "")
            path = str(item.get("path") or "")
            if not locator or not path:
                # Утверждение без адреса не выдаётся: его нельзя проверить.
                rejected += 1
                continue
            out.append({
                "fact_id": dep, "kind": item.get("kind"),
                "provenance": item.get("provenance"), "path": path,
                "locator": locator, "distance": step,
                "superseded": bool(item.get("superseded")),
                "superseded_by": item.get("superseded_by") or "",
            })
        # Следующий шаг — по всем найденным: и вывод, и утверждение человека могут
        # иметь своих зависимых. Разница только в `action`, а не в видимости.
        frontier = sorted(nxt)
        if step == depth:
            for dep in nxt:
                deeper = conn.execute(
                    "SELECT 1 FROM derivation_edge WHERE rev_id = ? AND input_fact_id = ?"
                    " LIMIT 1", (rev_id, dep)
                ).fetchone()
                if deeper:
                    outside.add(dep)
    return out, outside, rejected, where_from


def dependents(conn: sqlite3.Connection, rev_id: str, ref: str, *,
               depth: int = 3, include_stated: bool = True) -> dict[str, Any]:
    """Что опиралось на факт: обход рёбер деривации в ширину до `depth`.

    За глубиной факты не теряются: они считаются в `outside_cap`, потому что
    «обрезано» и «не зависит» — разные ответы.
    """
    depth = max(1, min(int(depth or 3), 10))
    seeds, how = resolve_fact(conn, rev_id, ref)
    if not seeds:
        return {
            "query": {"fact": ref, "depth": depth, "include_stated": include_stated},
            "fact": None, "dependents": [], "direct": 0, "total": 0,
            "outside_cap": 0, "classified": {"derived": 0, "stated": 0},
            "skipped_stated": 0, "rejected_no_citation": 0, "resolved_by": "",
            "reason": (f"факт {ref!r} в ревизии не найден: ни по идентификатору, "
                       f"ни по адресу"),
        }
    seed_ids = {str(item["fact_id"]) for item in seeds}
    out, outside, rejected, _ = _walk(conn, rev_id, seed_ids, depth)
    for item in out:
        item["action"] = ("пересчитать" if item.get("provenance") == "derived"
                          else "решение человека")
    stated = [item for item in out if item.get("provenance") == "stated"]
    shown = out if include_stated else [item for item in out
                                        if item.get("provenance") != "stated"]
    shown.sort(key=lambda item: (int(item["distance"]), str(item["path"]),
                                 str(item["locator"])))
    return {
        "query": {"fact": ref, "depth": depth, "include_stated": include_stated},
        "fact": seeds[0], "dependents": shown,
        "direct": len([item for item in out if item["distance"] == 1]),
        "total": len(shown), "outside_cap": len(outside),
        "classified": {"derived": len(out) - len(stated), "stated": len(stated)},
        "skipped_stated": 0 if include_stated else len(stated),
        "rejected_no_citation": rejected, "resolved_by": how, "reason": "",
    }


# ---------------------------------------------------------------------------
# Каскад устаревания и отчёт «что пересчитать»
# ---------------------------------------------------------------------------

#: Причины пометки. Закрытый список: причина вне его читалась бы как «неизвестно,
#: что с этим делать».
STALE_REASONS: tuple[str, ...] = ("cascade", "input_changed", "manual")


def split_refs(raw: Any) -> list[str]:
    """Разобрать перечисление ссылок: запятая, точка с запятой, пробел."""
    if isinstance(raw, (list, tuple, set)):
        parts = [str(item) for item in raw]
    else:
        parts = re.split(r"[,;\\s]+", str(raw or ""))
    return [item.strip() for item in parts if item and item.strip()]


def plan_cascade(conn: sqlite3.Connection, rev_id: str, changed: Any, *,
                 depth: int = 3) -> dict[str, Any]:
    """Что пересчитать: обход от изменённых входов. Ничего не записывает.

    Отличие от `dependents` не в обходе, а в вопросе: там «что зависит от одного
    факта», здесь «что пересчитать, если изменился этот набор». Ссылка, которую
    разрешить не удалось, называется в `unresolved`, а не исчезает: молча
    проглоченная опечатка выглядит как «зависимостей нет».
    """
    depth = max(1, min(int(depth or 3), 10))
    items = split_refs(changed)
    seeds: list[dict[str, Any]] = []
    unresolved: list[str] = []
    for ref in items:
        found, how = resolve_fact(conn, rev_id, ref)
        if not found:
            unresolved.append(ref)
            continue
        for fact in found:
            seeds.append({
                "fact_id": str(fact["fact_id"]), "path": str(fact.get("path") or ""),
                "locator": str(fact.get("locator") or ""),
                "provenance": str(fact.get("provenance") or ""),
                "resolved_by": how, "ref": ref,
            })
    seed_ids = {str(item["fact_id"]) for item in seeds}
    rows, outside, rejected, where_from = _walk(conn, rev_id, seed_ids, depth)
    plan: list[dict[str, Any]] = []
    for item in rows:
        derived = item.get("provenance") == "derived"
        parent = str(where_from.get(str(item["fact_id"])) or "")
        # Корень — изменённый вход, а не ближайший сосед: именно он объясняет,
        # почему факт пересчитывается. Ближайший вход остаётся отдельным полем.
        root = parent
        guard = 0
        while root and root not in seed_ids and guard < 12:
            root = str(where_from.get(root) or "")
            guard += 1
        plan.append({
            "fact_id": str(item["fact_id"]), "kind": item.get("kind"),
            "provenance": item.get("provenance"), "path": item["path"],
            "locator": item["locator"], "distance": int(item["distance"]),
            "cause_fact_id": root if root in seed_ids else (parent or ""),
            "input_fact_id": parent,
            "action": "пересчитать" if derived else "решение человека",
        })
    plan.sort(key=lambda row: (int(row["distance"]), str(row["path"]),
                               str(row["locator"])))
    recompute = [row for row in plan if row["provenance"] == "derived"]
    return {
        "changed": items, "seeds": seeds, "unresolved": unresolved,
        "plan": plan,
        "counts": {
            "seeds": len(seeds), "to_recompute": len(recompute),
            "stated": len(plan) - len(recompute),
            "outside_cap": len(outside), "rejected_no_citation": rejected,
            "unresolved": len(unresolved),
        },
    }


def apply_marks(conn: sqlite3.Connection, rev_id: str, plan: list[dict[str, Any]],
                *, reason: str = "cascade") -> dict[str, int]:
    """Записать пометки. Помечаются только выводы: утверждение человека не
    пересчитывается автоматически — за него отвечает человек."""
    if reason not in STALE_REASONS:
        raise ValueError(f"причина {reason!r} вне списка: {', '.join(STALE_REASONS)}")
    ensure_schema(conn)
    now = _iso_now()
    before = conn.total_changes
    skipped_stated = 0
    for row in plan:
        if row.get("provenance") != "derived":
            skipped_stated += 1
            continue
        conn.execute(
            "INSERT OR IGNORE INTO fact_stale(rev_id, fact_id, cause_fact_id,"
            " input_fact_id, distance, provenance, reason, marked_at, acked_at)"
            " VALUES(?,?,?,?,?,?,?,?,NULL)",
            (rev_id, str(row["fact_id"]), str(row.get("cause_fact_id") or ""),
             str(row.get("input_fact_id") or ""), int(row.get("distance") or 0),
             str(row.get("provenance") or ""), reason, now),
        )
    conn.commit()
    inserted = conn.total_changes - before
    return {"marked": int(inserted),
            "repeated": len(plan) - int(inserted) - skipped_stated,
            "skipped_stated": skipped_stated}


def stale_marks(conn: sqlite3.Connection, rev_id: str, *,
                limit: int = 50) -> dict[str, Any]:
    """Поставленные пометки ревизии: «что пересчитать». Только неподтверждённые."""
    if not tables_present(conn):
        return {"rows": [], "total": 0, "acked": 0, "rejected_no_citation": 0,
                "reason": "слой провенанса не построен в этой ревизии"}
    try:
        rows = conn.execute(
            "SELECT fact_id, cause_fact_id, input_fact_id, distance, provenance,"
            " reason, marked_at FROM fact_stale WHERE rev_id = ? AND acked_at IS NULL"
            " ORDER BY distance, fact_id", (rev_id,)
        ).fetchall()
        acked = conn.execute(
            "SELECT COUNT(*) FROM fact_stale WHERE rev_id = ? AND acked_at IS NOT NULL",
            (rev_id,)).fetchone()[0]
    except sqlite3.Error:
        return {"rows": [], "total": 0, "acked": 0, "rejected_no_citation": 0,
                "reason": "таблицы пометок нет: слой проверит её при следующей сборке"}
    ids = [str(row[0]) for row in rows]
    found = facts_by_ids(conn, rev_id, ids)
    out: list[dict[str, Any]] = []
    rejected = 0
    for row in rows:
        fact = found.get(str(row[0])) or {}
        path = str(fact.get("path") or "")
        locator = str(fact.get("locator") or "")
        if not path or not locator:
            rejected += 1
            continue
        out.append({
            "fact_id": str(row[0]), "cause_fact_id": str(row[1] or ""),
            "input_fact_id": str(row[2] or ""), "distance": int(row[3] or 0),
            "provenance": str(row[4] or ""), "reason": str(row[5] or ""),
            "marked_at": str(row[6] or ""), "path": path, "locator": locator,
            "action": "пересчитать",
        })
    return {"rows": out[:max(1, int(limit or 50))], "total": len(out),
            "acked": int(acked), "rejected_no_citation": rejected, "reason": ""}


def clear_marks(conn: sqlite3.Connection, rev_id: str) -> dict[str, int]:
    """Закрыть пометки: пересчёт выполнен. Строки не удаляются — остаётся след."""
    try:
        cur = conn.execute(
            "UPDATE fact_stale SET acked_at = ? WHERE rev_id = ? AND acked_at IS NULL",
            (_iso_now(), rev_id))
        conn.commit()
    except sqlite3.Error:
        return {"cleared": 0}
    return {"cleared": int(cur.rowcount or 0)}


def cascade(conn: sqlite3.Connection, rev_id: str, changed: Any = "", *,
            depth: int = 3, apply: bool = False, clear: bool = False,
            reason: str = "cascade", limit: int = 50) -> dict[str, Any]:
    """Отчёт «что пересчитать» и постановка пометок.

    Три вида вызова и только один на вызов: `apply` пишет, `clear` закрывает,
    пустой `changed` без них читает уже поставленное. `apply` и `clear` вместе —
    отказ: «пометить и закрыть» звучит как одно действие, а делает разное.
    """
    if apply and clear:
        raise ValueError("одно действие на вызов: apply или clear")
    if reason not in STALE_REASONS:
        raise ValueError(f"причина {reason!r} вне списка: {', '.join(STALE_REASONS)}")
    depth = max(1, min(int(depth or 3), 10))
    ensure_schema(conn)
    if clear:
        cleared = clear_marks(conn, rev_id)["cleared"]
        return {"query": {"changed": [], "depth": depth, "apply": False,
                          "clear": True},
                "index_rev": rev_id, "cleared": cleared,
                "plan": [], "seeds": [], "unresolved": [],
                "counts": {"cleared": cleared}, "reason": ""}
    items = split_refs(changed)
    if not items:
        marks = stale_marks(conn, rev_id, limit=limit)
        return {"query": {"changed": [], "depth": depth, "apply": False,
                          "clear": False},
                "index_rev": rev_id, "plan": marks["rows"], "seeds": [],
                "unresolved": [], "counts": {"to_recompute": marks["total"],
                                             "acked": marks["acked"],
                                             "rejected_no_citation": marks[
                                                 "rejected_no_citation"]},
                "reason": marks["reason"]}
    planned = plan_cascade(conn, rev_id, items, depth=depth)
    counts = dict(planned["counts"])
    if apply:
        written = apply_marks(conn, rev_id, planned["plan"], reason=reason)
        counts.update(written)
    return {"query": {"changed": items, "depth": depth, "apply": bool(apply),
                      "clear": False},
            "index_rev": rev_id, "plan": planned["plan"], "seeds": planned["seeds"],
            "unresolved": planned["unresolved"], "counts": counts, "reason": ""}


def auto_cascade(conn: sqlite3.Connection, rev_id: str, *,
                 depth: int = 3) -> dict[str, Any]:
    """Пометки при индексации: что изменилось и что из-за этого пересчитать.

    Изменение входа доказывается `sha256` версии документа в предыдущей ревизии
    против текущей — это замер, а не догадка. Нет предыдущей ревизии в хранилище
    (её убрала ротация) — каскад не выдумывает изменение и говорит об этом.
    """
    ensure_schema(conn)
    empty = {"rev": rev_id, "previous": "", "changed_documents": 0,
             "added_documents": 0, "removed_documents": 0, "seeds": 0,
             "marked": 0, "repeated": 0, "outside_cap": 0, "reason": ""}
    try:
        row = conn.execute(
            "SELECT rev_id FROM document_version WHERE rev_id < ?"
            " ORDER BY rev_id DESC LIMIT 1", (rev_id,)).fetchone()
    except sqlite3.Error:
        return {**empty, "reason": "таблицы версий нет: изменение входов не доказать"}
    if row is None:
        return {**empty,
                "reason": ("предыдущей ревизии в хранилище нет: изменение входов "
                           "доказать нечем (первый прогон или ротация)")}
    previous = str(row[0])

    def versions(rev: str) -> dict[str, str]:
        try:
            return {str(item[0]): str(item[1] or "") for item in conn.execute(
                "SELECT path, sha256 FROM document_version WHERE rev_id = ?", (rev,))}
        except sqlite3.Error:
            return {}

    now_versions = versions(rev_id)
    before_versions = versions(previous)
    changed = sorted(path for path, digest in now_versions.items()
                     if path in before_versions and before_versions[path] != digest)
    added = sorted(path for path in now_versions if path not in before_versions)
    removed = sorted(path for path in before_versions if path not in now_versions)
    if not changed:
        return {**empty, "previous": previous,
                "added_documents": len(added), "removed_documents": len(removed),
                "reason": "изменённых документов нет: входы выводов те же"}
    try:
        seed_rows = conn.execute(
            "SELECT fact_id FROM fact_assertion WHERE rev_id = ? AND kind = 'chunk'"
            " AND path IN (" + ",".join("?" for _ in changed) + ")",
            (rev_id, *changed)).fetchall()
    except sqlite3.Error:
        return {**empty, "previous": previous,
                "changed_documents": len(changed),
                "reason": "фактов чанков нет: каскад начинать не с чего"}
    seeds = ",".join(str(item[0]) for item in seed_rows)
    if not seeds:
        return {**empty, "previous": previous,
                "changed_documents": len(changed),
                "added_documents": len(added), "removed_documents": len(removed),
                "reason": "у изменённых документов нет фактов чанков"}
    planned = plan_cascade(conn, rev_id, seeds, depth=depth)
    written = apply_marks(conn, rev_id, planned["plan"], reason="input_changed")
    return {"rev": rev_id, "previous": previous,
            "changed_documents": len(changed), "added_documents": len(added),
            "removed_documents": len(removed), "seeds": len(planned["seeds"]),
            "marked": written["marked"], "repeated": written["repeated"],
            "outside_cap": int(planned["counts"].get("outside_cap") or 0),
            "reason": ""}
'''

text = text[:position] + TAIL
TARGET.write_bytes(text.encode("utf-8"))
print(f"[ok ] хвост заменён: dependents + _walk + каскад; файл {len(text)} символов")
