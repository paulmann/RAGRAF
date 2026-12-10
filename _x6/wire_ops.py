"""Две операции пина в фасаде, CLI, MCP и объявление возможности.

Ставятся рядом с `op_preflight`, потому что это тот же слой: состояние продукта
о самом себе, а не чтение кода или документов.
"""

import pathlib

root = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x6")

# --- 1. Фасад ---------------------------------------------------------------
p = root / "src" / "ragraf" / "facade.py"
text = p.read_text(encoding="utf-8")
anchor = "    def op_db_cross(self) -> dict:"
methods = '''    def op_contract_pin_status(self, limit: int = 50) -> dict:
        """52. Пиннинг подписи операций: что подтверждено, что разошлось.

        Зачем. Поверхность продукта описывается данными (`surface`), но никто не
        следил, что клиент вызывает то описание, на которое рассчитывал: правка
        умолчания параметра или исчезнувший ключ ответа выглядели как «индекс
        врёт», а не как «изменился контракт». Здесь видно расхождение и его
        возраст.

        Ничего не меняет: подтверждение — отдельная операция и отдельное решение
        человека. Автоподтверждения нет: самоподпись скрывала бы ровно то, ради
        чего пин нужен.
        """
        env = self.make_env("contract_pin_status", provenance="journal")
        pin_mod, refusal = self._feature_module(
            "contract_pin_status", "pin", "contract-pin")
        if refusal is not None:
            return refusal
        try:
            pin_mod.ensure_schema(self.control.conn)
            data = pin_mod.status(self.control.conn, self.cfg.root,
                                  limit=int(limit or 50))
        except Exception as exc:  # noqa: BLE001 — причина названа
            env.found = False
            env.error = f"PinRefusal: {type(exc).__name__}: {exc}"
            env.extra["next_action"] = util.next_action(
                "contract_pin_status", self._config_hint(), kind="no_data",
                detail="пин не прочитан")
            return env.to_dict()
        env.result = data
        totals = data.get("totals") or {}
        env.extra["pinned"] = int(totals.get("pinned") or 0)
        env.extra["mismatches"] = int(totals.get("mismatches") or 0)
        env.extra["unpinned"] = int(totals.get("unpinned") or 0)
        env.extra["breaks"] = int(totals.get("breaks") or 0)
        env.found = bool(totals.get("pinned"))
        for item in data.get("limits") or []:
            env.limits.append(str(item))
        if not env.found:
            env.limits.append(
                "ни один пин не поставлен: подтверждать нечего — "
                "`contract_pin_approve` ставит пин на текущее описание")
        return env.to_dict()

    def op_contract_pin_approve(self, op: str = "", everything: bool = False,
                                by: str = "", note: str = "") -> dict:
        """53. Подтвердить текущее описание операции (или всех) человеком.

        Автор обязателен: пин без автора неотличим от самоподписи, а весь смысл
        пина — в том, что кто-то сказал «это описание я принимаю».
        """
        env = self.make_env("contract_pin_approve", provenance="journal")
        pin_mod, refusal = self._feature_module(
            "contract_pin_approve", "pin", "contract-pin")
        if refusal is not None:
            return refusal
        try:
            data = pin_mod.approve(self.control.conn, self.cfg.root, op=str(op or ""),
                                   everything=bool(everything), by=str(by or ""),
                                   note=str(note or ""))
        except pin_mod.PinRefusal as exc:
            env.found = False
            env.error = f"PinRefusal: {exc}"
            env.extra["next_action"] = util.next_action(
                "contract_pin_approve", self._config_hint(), kind="bad_input",
                detail=str(exc))
            env.extra["suggest"] = ["contract_pin_status"]
            return env.to_dict()
        except Exception as exc:  # noqa: BLE001 — причина названа
            env.found = False
            env.error = f"PinRefusal: {type(exc).__name__}: {exc}"
            return env.to_dict()
        env.result = data
        env.extra["approved"] = int(data.get("total") or 0)
        return env.to_dict()

'''
assert text.count(anchor) == 1
text = text.replace(anchor, methods + anchor, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("facade: две операции пина")

# --- 2. Базовая линия -------------------------------------------------------
p = root / "src" / "ragraf" / "edition_baseline.json"
text = p.read_text(encoding="utf-8")
anchor = '''    {
      "name": "sso",
'''
block = '''    {
      "name": "contract-pin",
      "title": "пиннинг подписи операций: хеш описания (параметры с умолчаниями и ключи ответа) подтверждается человеком, расхождение и поломка клиента видны в журнале",
      "edition": "enterprise",
      "status": "shipped",
      "operations": [
        "contract_pin_status",
        "contract_pin_approve"
      ]
    },
    {
      "name": "sso",
'''
assert text.count(anchor) == 1
text = text.replace(anchor, block, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("baseline: возможность contract-pin")

# --- 3. CLI -----------------------------------------------------------------
p = root / "src" / "ragraf" / "cli.py"
text = p.read_text(encoding="utf-8")
old = '''    # Подготовка корпуса к индексации (X5): осмотр ДО создания индекса.
    "preflight",
'''
new = '''    # Подготовка корпуса к индексации (X5): осмотр ДО создания индекса.
    "preflight",
    # Пиннинг подписи операций (X6): состояние пинов и подтверждение человеком.
    "contract_pin_status", "contract_pin_approve",
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

old = '''    if op == "preflight":
'''
dispatch = '''    if op == "contract_pin_status":
        return fc.op_contract_pin_status(limit=int(getattr(args, "limit", 0) or 50))
    if op == "contract_pin_approve":
        return fc.op_contract_pin_approve(
            op=str(getattr(args, "op_name", "") or ""),
            everything=bool(getattr(args, "all_ops", False)),
            by=str(getattr(args, "approved_by", "") or ""),
            note=str(getattr(args, "note", "") or ""),
        )
    if op == "preflight":
'''
assert text.count(old) == 1
text = text.replace(old, dispatch, 1)

old = '''    pq.add_argument("--root", default="",
                    help="preflight: каталог для осмотра (по умолчанию корень корпуса)")
'''
flags = '''    pq.add_argument("--op-name", dest="op_name", default="",
                    help="contract_pin_approve: какую операцию подтвердить")
    pq.add_argument("--all-ops", dest="all_ops", action="store_true",
                    help="contract_pin_approve: подтвердить описание всех операций")
    pq.add_argument("--approved-by", dest="approved_by", default="",
                    help="contract_pin_approve: кто подтверждает (обязательно)")
    pq.add_argument("--note", default="",
                    help="contract_pin_approve: пометка к пину")
    pq.add_argument("--root", default="",
                    help="preflight: каталог для осмотра (по умолчанию корень корпуса)")
'''
assert text.count(old) == 1
text = text.replace(old, flags, 1)

old = '''    if op not in OPS:
        print(f"неизвестная операция: {op}. Доступно: {', '.join(OPS)}", file=sys.stderr)
        return EXIT_USAGE
'''
new = '''    if op not in OPS:
        print(f"неизвестная операция: {op}. Доступно: {', '.join(OPS)}", file=sys.stderr)
        _note_pin_break(cfg, op)
        return EXIT_USAGE
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

anchor = '''def cmd_query(args: argparse.Namespace, cfg: ProjectConfig) -> int:'''
helper = '''def _note_pin_break(cfg: ProjectConfig, name: str) -> None:
    """Отметить вызов имени, которого нет в описании, — но только после расхождения.

    Зачем не всегда: до расхождения неизвестное имя — обычная ошибка вызова, и
    шуметь о ней в журнале контракта нечего (пин ещё ничего не обещал). Запись
    связывается с последним событием расхождения, чтобы причина читалась вместе
    со следствием. Сбой записи не влияет на код возврата: журнал вспомогателен.
    """
    conn = None
    try:
        from . import pin as pin_mod
        from . import store as store_mod

        conn = store_mod.connect(cfg.control_db)
        pin_mod.note_break(conn, name, reason="unknown_name",
                           detail="имени нет в описании операций")
    except Exception:  # noqa: BLE001 — журнал не имеет права ломать вызов
        return
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001 — закрытие уже закрытого
                pass


'''
assert text.count(anchor) == 1
text = text.replace(anchor, helper + anchor, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("cli: операции и заметка pin_break")
