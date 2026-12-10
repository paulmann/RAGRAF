import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x4\src\ragraf\quality_loop.py")
t = p.read_text(encoding="utf-8")
addition = '''

# ---------------------------------------------------------------------------
# Парный прогон по кейсам (X4)
# ---------------------------------------------------------------------------


def pair_runs(sources: Sources, *, from_run: int = 0, to_run: int = 0) -> dict[str, Any]:
    """Сравнить два прогона ПО КЕЙСАМ. По умолчанию — два последних.

    Почему отдельная функция, а не ветка `diff`. `diff` отвечает на вопрос
    «изменились ли показатели индекса» и намеренно НЕ выносит вердикт между
    ревизиями. Здесь другой вопрос: «тот же набор фиксированных кейсов стал
    отвечаться хуже?» — и ответ не усредняется: один упавший ранее проходивший
    кейс блокирует вердикт «не хуже».

    Номера прогонов называются в ответе вместе с ревизиями и отпечатками: без
    этого «стало лучше» нельзя перепроверить.
    """
    conn = sources.control.conn
    ensure_table(conn)
    if from_run or to_run:
        if not (from_run and to_run):
            raise QualityRefusal("нужны оба номера прогона: и «от», и «до»")
        older, newer = _load(conn, from_run), _load(conn, to_run)
        if older["id"] > newer["id"]:
            older, newer = newer, older
    else:
        known = runs(conn, limit=2)
        if len(known) < 2:
            raise QualityRefusal(
                "прогонов меньше двух: сравнивать нечего — сначала quality_suite дважды")
        older = _load(conn, known[1]["id"])
        newer = _load(conn, known[0]["id"])
    from . import quality_cases as cases_mod

    result = cases_mod.pair(
        dict(older["suite"].get("cases") or {}),
        dict(newer["suite"].get("cases") or {}),
        from_run=older, to_run=newer)
    result["ok"] = True
    return result
'''
p.write_text(t.rstrip("\n") + "\n" + addition, encoding="utf-8", newline="\n")
print("ok")
