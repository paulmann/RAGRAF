"""Операция `preflight`: фасад, CLI, MCP, объявление возможности, инвентарь.

Порядок правок выбран так, чтобы после каждого шага сборка оставалась целой:
сначала код операции, затем объявление в базовой линии (иначе гейт изданий не
знает, кому операция принадлежит), затем каналы (CLI, MCP), затем инвентарь
поставки — без него `check_pro_delivery` отвечает «возможность не названа».
"""

import pathlib

root = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x5")

# --- 1. Фасад ---------------------------------------------------------------
p = root / "src" / "ragraf" / "facade.py"
text = p.read_text(encoding="utf-8")
anchor = "    def op_db_cross(self) -> dict:"
method = '''    def op_preflight(self, root: str = "", sample: int = 50) -> dict:
        """51. Цена и границы ДО индексации: что будет стоить и что не покроется.

        Зачем до, а не после. Время индексации узнавали по факту, а слепые зоны
        (динамические вызовы вроде `$obj->$method()` и `getattr`) — по кривым
        ответам уже после сборки. Здесь ответ даётся до того, как что-либо
        создано, и операция НИЧЕГО не создаёт: ни `.ragraf`, ни каталога, ни
        файла. Это проверяется свойством набора, а не обещанием в тексте.

        `root` по умолчанию — корень корпуса фасада; исключения берутся из его
        конфига. При осмотре ДРУГОГО каталога правила исключения не применяются
        (у чужого каталога свой конфиг или его нет), и это названо в ответе.

        Итог всегда содержит `timing.available`: «время не оценено» и «время
        ноль» — разные состояния, и смешивать их значило бы обещать мгновенную
        сборку там, где парсер недоступен.
        """
        env = self.make_env("preflight", provenance="live")
        preflight_mod, refusal = self._feature_module(
            "preflight", "preflight", "preflight")
        if refusal is not None:
            return refusal
        target = str(root or self.cfg.root)
        same_corpus = util.to_posix(Path(target).resolve()) == util.to_posix(
            Path(self.cfg.root).resolve())
        skip = tuple(self.cfg.exclude or ()) if same_corpus else ()
        try:
            data = preflight_mod.scan(target, sample=int(sample or 50),
                                      skip_globs=skip)
        except Exception as exc:  # noqa: BLE001 — причина названа, а не спрятана
            data = {"exists": False, "root": util.to_posix(target),
                    "reason": f"осмотр не выполнен: {type(exc).__name__}: {exc}"}
        env.result = data
        env.found = bool(data.get("exists"))
        if not same_corpus:
            env.limits.append(
                "осмотрен каталог вне корпуса фасада: правила исключения его "
                "конфига не применялись")
        if not env.found:
            advice = util.next_action("preflight", self._config_hint(),
                                      kind="bad_input",
                                      detail=str(data.get("reason") or "каталог не найден"))
            env.error = f"PreflightRefusal: {advice['problem']}"
            env.extra["next_action"] = advice
            env.extra["suggest"] = ["index_status", "edition"]
            return env.to_dict()
        files = data.get("files") or {}
        timing = data.get("timing") or {}
        dynamic = data.get("dynamic") or {}
        env.extra["files"] = int(files.get("total") or 0)
        env.extra["code_files"] = int(files.get("code_files") or 0)
        env.extra["generated_share_promille"] = int(
            (data.get("generated") or {}).get("share_promille") or 0)
        env.extra["estimated_total_ms"] = timing.get("estimated_total_ms")
        env.extra["timing_available"] = bool(timing.get("available"))
        env.extra["dynamic_spots"] = int(dynamic.get("count") or 0)
        for item in data.get("limits") or []:
            env.limits.append(str(item))
        if not timing.get("available"):
            env.limits.append("время разбора не оценено: " + str(timing.get("reason") or ""))
        return env.to_dict()

'''
assert text.count(anchor) == 1
text = text.replace(anchor, method + anchor, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("facade: op_preflight")

# --- 2. Базовая линия: возможность preflight (pro) --------------------------
p = root / "src" / "ragraf" / "edition_baseline.json"
text = p.read_text(encoding="utf-8")
anchor = '''    {
      "name": "sso",
'''
block = '''    {
      "name": "preflight",
      "title": "цена и границы до старта: распределение файлов, доля сгенерированного кода, миграции, ожидаемое время разбора с погрешностью, слепые зоны динамики с адресами, готовность векторов и Joern",
      "edition": "pro",
      "status": "shipped",
      "operations": [
        "preflight"
      ]
    },
    {
      "name": "sso",
'''
assert text.count(anchor) == 1
text = text.replace(anchor, block, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("edition_baseline: возможность preflight")

# --- 3. CLI -----------------------------------------------------------------
p = root / "src" / "ragraf" / "cli.py"
text = p.read_text(encoding="utf-8")
old = '''    "quality_suite", "quality_diff", "quality_prune",
'''
new = '''    "quality_suite", "quality_diff", "quality_prune",
    # Подготовка корпуса к индексации (X5): осмотр ДО создания индекса.
    "preflight",
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

anchor = '''    if op == "quality_suite":
'''
dispatch = '''    if op == "preflight":
        # Ничего не создаёт: осмотр каталога до индексации (X5).
        return fc.op_preflight(root=str(getattr(args, "root", "") or ""),
                               sample=int(getattr(args, "sample", 0) or 50))
    if op == "quality_suite":
'''
assert text.count(anchor) == 1
text = text.replace(anchor, dispatch, 1)

anchor = '''    pq.add_argument("--label", default="", help="quality_suite: пометка прогона")
'''
flags = '''    pq.add_argument("--root", default="",
                    help="preflight: каталог для осмотра (по умолчанию корень корпуса)")
    pq.add_argument("--sample", type=int, default=50,
                    help="preflight: сколько файлов разобрать для замера времени")
    pq.add_argument("--label", default="", help="quality_suite: пометка прогона")
'''
assert text.count(anchor) == 1
text = text.replace(anchor, flags, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("cli: preflight")

# --- 4. MCP -----------------------------------------------------------------
p = root / "src" / "ragraf" / "mcp_server.py"
text = p.read_text(encoding="utf-8")
anchor = '''    {
        "name": "ragraf_quality_suite",
'''
tool = '''    {
        "name": "ragraf_preflight",
        "description": (
            "ЦЕНА И ГРАНИЦЫ ДО СТАРТА: осмотр каталога ДО создания индекса и "
            "ничего не создаёт. Отвечает: распределение по расширениям и число "
            "файлов, доля сгенерированного кода, найденные миграции, ожидаемое "
            "время разбора (замер на выборке тем же парсером с названной "
            "погрешностью), слепые зоны динамики по языкам с адресами "
            "файл:строка (call_user_func, $obj->$method, getattr, eval, "
            "reflection), готовность векторов и Joern, эффект исключений. "
            "Возможность издания pro (preflight)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "string",
                         "description": "каталог для осмотра (по умолчанию корень корпуса)"},
                "sample": {"type": "integer", "default": 50,
                           "description": "сколько файлов разобрать для замера времени"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "ragraf_quality_suite",
'''
assert text.count(anchor) == 1
text = text.replace(anchor, tool, 1)

anchor = '''    "ragraf_quality_suite": {
'''
meta = '''    "ragraf_preflight": {
        "title": "Цена и границы до старта: время, слепые зоны, готовность",
        "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True,
    },
    "ragraf_quality_suite": {
'''
assert text.count(anchor) == 1
text = text.replace(anchor, meta, 1)

anchor = '''            "ragraf_quality_suite": lambda a: f().op_quality_suite(
'''
handler = '''            "ragraf_preflight": lambda a: f().op_preflight(
                root=str(a.get("root") or ""),
                sample=int(a.get("sample") or 50),
            ),
            "ragraf_quality_suite": lambda a: f().op_quality_suite(
'''
assert text.count(anchor) == 1
text = text.replace(anchor, handler, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("mcp_server: ragraf_preflight")

# --- 5. Инвентарь поставки --------------------------------------------------
p = root / "src" / "ragraf" / "edition_baseline.json"
data = p.read_text(encoding="utf-8")
if '"preflight"' in data:
    print("baseline: возможность на месте")

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\enterprise\inventory.toml")
text = p.read_text(encoding="utf-8")
if 'feature = "preflight"' not in text:
    anchor = '[[shipped]]\nfeature = "contract-drift"'
    block = '''[[shipped]]
feature = "preflight"
edition = "pro"
files = ["src/ragraf/preflight.py"]
tests = ["tests/test_preflight.py"]
why = """
Цена и границы ДО индексации: распределение по расширениям, доля
сгенерированного кода (по маркерам в начале файла), найденные миграции,
ожидаемое время разбора (замер на выборке тем же парсером, что у индексатора,
с погрешностью по расхождению половин выборки), слепые зоны динамики по языкам
с адресами файл:строка, готовность векторов и Joern, эффект исключений конфига.

Почему это платно, хотя осмотр каталога выглядит простым. Платная часть — не
подсчёт файлов, а ОТВЕТ НА ВОПРОС «что не покроется»: список мест, где вызов
собирается во время выполнения, и измеренная цена разбора. Именно эти два числа
превращают «давайте проиндексируем» в решение с границами; считать их заново в
каждом проекте — та же работа, что и написать слой.

Граница издания — отсутствие кода: в Community-сборке `src/ragraf/preflight.py`
нет, и операция отвечает отказом с названием возможности, а не пустым ответом.
Операция ничего не создаёт: ни `.ragraf`, ни каталога, ни файла — это проверяется
поведением (`tests/test_preflight.py`), а не обещанием.
"""

'''
    assert text.count(anchor) == 1
    text = text.replace(anchor, block + anchor, 1)
    p.write_text(text, encoding="utf-8", newline="\n")
    print("inventory: preflight (pro)")
else:
    print("inventory: запись уже есть")
