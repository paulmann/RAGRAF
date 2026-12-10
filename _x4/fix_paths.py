import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x4\src\ragraf\quality_cases.py")
t = p.read_text(encoding="utf-8")

# 1. Пути в ответе — ОТНОСИТЕЛЬНО корпуса: абсолютный путь разработчика не должен
#    попадать в измерение (тест «машино-локального пути в измерении нет»).
old_cases = '''    target = Path(path) if path else Path(root) / CASES_NAME
    out: dict[str, Any] = {"ok": True, "path": str(target), "cases": [],
                           "declared": 0, "reason": "", "lines": {}}'''
new_cases = '''    target = Path(path) if path else Path(root) / CASES_NAME
    display = _display_path(target, root)
    out: dict[str, Any] = {"ok": True, "path": display, "cases": [],
                           "declared": 0, "reason": "", "lines": {}}'''
assert t.count(old_cases) == 1
t = t.replace(old_cases, new_cases, 1)

old_addr = '''        case["line"] = int(lines.get(case["id"]) or 1)
        case["address"] = f"{Path(out['path']).as_posix()}:{case['line']}"'''
new_addr = '''        case["line"] = int(lines.get(case["id"]) or 1)
        case["address"] = f"{display}:{case['line']}"'''
assert t.count(old_addr) == 1
t = t.replace(old_addr, new_addr, 1)

old_bench = '''    target = Path(path) if path else Path(root) / BENCH_NAME
    out: dict[str, Any] = {"ok": True, "path": str(target), "cases": [],
                           "declared": 0, "reason": "", "not_machine_checkable": 0}'''
new_bench = '''    target = Path(path) if path else Path(root) / BENCH_NAME
    display = _display_path(target, root)
    out: dict[str, Any] = {"ok": True, "path": display, "cases": [],
                           "declared": 0, "reason": "", "not_machine_checkable": 0}'''
assert t.count(old_bench) == 1
t = t.replace(old_bench, new_bench, 1)

old_bench_addr = '''            "address": f"{target.as_posix()}",'''
new_bench_addr = '''            "address": display,'''
assert t.count(old_bench_addr) == 1
t = t.replace(old_bench_addr, new_bench_addr, 1)

# 2. Помощник, который и делает путь относительным.
anchor = '''def _as_list(value: Any, where: str) -> list[str]:'''
helper = '''def _display_path(target: Path, root: str | Path) -> str:
    """Путь для ответа: относительно корпуса, а не машины разработчика.

    Абсолютный путь в измерении — это утечка раскладки диска в журнал и в
    сравнение прогонов: два прогона на одной и той же копии корпуса в разных
    каталогах дали бы разные ответы на один вопрос.
    """
    try:
        return Path(target).resolve().relative_to(Path(root).resolve()).as_posix()
    except (ValueError, OSError):
        return Path(target).as_posix().replace(str(Path(root).as_posix()) + "/", "", 1)


'''
assert t.count(anchor) == 1
t = t.replace(anchor, helper + anchor, 1)
p.write_text(t, encoding="utf-8", newline="\n")
print("quality_cases: пути относительные")
