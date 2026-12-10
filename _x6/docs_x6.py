"""Документы X6: строка возможности, уровень Enterprise, ссылка, changelog."""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. EDITIONS-PRO --------------------------------------------------------
p = ROOT / "docs" / "03_implementation" / "EDITIONS-PRO.md"
text = p.read_text(encoding="utf-8")
anchor = "| `sso` | enterprise | `shipped` |"
row = ("| `contract-pin` | enterprise | `shipped` | `src/ragraf/pin.py`: пиннинг "
       "подписи операций — канонический хеш описания (имя, параметры с умолчаниями, "
       "ключи ответа) из `surface`, подтверждение человеком (`contract_pin_approve`), "
       "наблюдение на каждом вызове (`observed_hash` в журнале, догоняющей "
       "миграцией) и события в `control.sqlite`: `pin_mismatch` (оба хеша и возраст "
       "пина) и `pin_break` (вызов имени, которого уже нет в описании, — только "
       "после расхождения, со ссылкой на него); состояние — `contract_pin_status`; "
       "инструменты `ragraf_contract_pin_status`, `ragraf_contract_pin_approve`; "
       "проверка `tests/test_contract_pin.py` (30 свойств); подробности — "
       "[Пиннинг подписи](CONTRACT-PIN.md) | — |\n")
if "| `contract-pin` |" not in text:
    assert text.count(anchor) == 1, text.count(anchor)
    text = text.replace(anchor, row + anchor, 1)
    print("EDITIONS-PRO: строка contract-pin")
p.write_text(text, encoding="utf-8", newline="\n")

# --- 2. PRO-TIER ------------------------------------------------------------
p = ROOT / "enterprise" / "PRO-TIER.md"
text = p.read_text(encoding="utf-8")
anchor = "| `sso` | enterprise |"
row = ("| `contract-pin` | enterprise | `contract_pin_status`, `contract_pin_approve` | "
       "`src/ragraf/pin.py` | `tests/test_contract_pin.py` (30 свойств) |\n")
if "| `contract-pin` |" not in text:
    assert text.count(anchor) == 1, text.count(anchor)
    text = text.replace(anchor, row + anchor, 1)
    print("PRO-TIER: строка contract-pin")
p.write_text(text, encoding="utf-8", newline="\n")

# --- 3. EULA: уровень Enterprise называет возможность -----------------------
for rel in ("community/EULA.md", "plugin/EULA.md"):
    path = ROOT / rel
    if not path.exists():
        continue
    body = path.read_text(encoding="utf-8")
    old = "`contract-drift` (`contract_drift`"
    new = ("`contract-pin` (`contract_pin_status`, `contract_pin_approve` — пиннинг "
           "подписи операций: хеш описания подтверждается человеком, расхождение и "
           "поломка клиента видны в журнале), `contract-drift` (`contract_drift`")
    if body.count(old) == 1 and "`contract-pin`" not in body:
        path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
        print(f"{rel}: contract-pin назван")
    else:
        print(f"{rel}: пропущено")

# --- 4. docs/index.md -------------------------------------------------------
p = ROOT / "docs" / "index.md"
text = p.read_text(encoding="utf-8")
anchor = ("| Чего будет стоить индекс и что не покроется | "
          "[Подготовка корпуса](03_implementation/PREFLIGHT.md) |\n")
if anchor in text and "CONTRACT-PIN.md" not in text:
    text = text.replace(anchor, anchor +
                        "| Как узнать, что контракт операций изменился | "
                        "[Пиннинг подписи](03_implementation/CONTRACT-PIN.md) |\n", 1)
    p.write_text(text, encoding="utf-8", newline="\n")
    print("docs/index.md: ссылка")
else:
    print("docs/index.md: пропущено")

# --- 5. CHANGELOG -----------------------------------------------------------
p = ROOT / "community" / "CHANGELOG.md"
text = p.read_text(encoding="utf-8")
if "contract_pin_status" not in text:
    anchor = "## [Unreleased]\n\n"
    block = (
        "## [Unreleased]\n\n"
        "### Added — пиннинг подписи операций (этап X6, 2026-11-09)\n"
        "- **Возможность `contract-pin`** (enterprise): канонический хеш описания\n"
        "  операции (имя, параметры с умолчаниями, ключи ответа) берётся из\n"
        "  `surface` — второго описания поверхности нет. Пин ставится человеком\n"
        "  (`contract_pin_approve`), автоматического подтверждения нет.\n"
        "- **Наблюдение на каждом вызове:** колонка `observed_hash` в журнале\n"
        "  вызовов (догоняющая миграция; у старых записей NULL — «не наблюдалось»).\n"
        "- **События в `control.sqlite`:** `pin_mismatch` (описание разошлось с\n"
        "  пином; оба хеша и возраст пина) и `pin_break` (вызов имени, которого уже\n"
        "  нет в описании, — только после расхождения и со ссылкой на него).\n"
        "- **Операции** `contract_pin_status` и `contract_pin_approve`, инструменты\n"
        "  `ragraf_contract_pin_status`, `ragraf_contract_pin_approve`; проверка\n"
        "  `tests/test_contract_pin.py` (30 свойств); документ —\n"
        "  `docs/03_implementation/CONTRACT-PIN.md`.\n\n")
    assert text.count(anchor) == 1
    p.write_text(text.replace(anchor, block, 1), encoding="utf-8", newline="\n")
    print("CHANGELOG: запись X6")
else:
    print("CHANGELOG: уже есть")
