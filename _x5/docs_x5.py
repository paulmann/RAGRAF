"""Документы X5: строка возможности, уровни, ссылка, changelog, числа.

Каждая правка — по образцу с проверкой «ровно один раз»: перечни возможностей и
числа живут в нескольких документах, и замена «по первому совпадению» уже портила
их (грабли X1).
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")

# --- 1. EDITIONS-PRO: строка возможности preflight --------------------------
p = ROOT / "docs" / "03_implementation" / "EDITIONS-PRO.md"
text = p.read_text(encoding="utf-8")
anchor = "| `shared-index` | pro | `shipped` |"
row = ("| `preflight` | pro | `shipped` | `src/ragraf/preflight.py`: цена и границы "
       "ДО индексации — осмотр каталога, который НИЧЕГО не создаёт (проверяется "
       "снимком каталога до и после): распределение по расширениям и число файлов, "
       "доля сгенерированного кода по маркерам в начале файла, найденные миграции, "
       "ожидаемое время разбора (замер на выборке тем же парсером, что у "
       "индексатора, погрешность — расхождение половин выборки), слепые зоны "
       "динамики по языкам (`call_user_func`, `$obj->$method`, `$this->{$name}()`, "
       "`getattr`, `eval`, `import_module`, `new Function`, reflection) с адресом "
       "`файл:строка`, готовность векторов и Joern, эффект исключений конфига; "
       "операция `preflight`, инструмент `ragraf_preflight`; проверка "
       "`tests/test_preflight.py` (34 свойства); подробности — "
       "[Подготовка корпуса](PREFLIGHT.md) | — |\n")
if "| `preflight` |" not in text:
    assert text.count(anchor) == 1, text.count(anchor)
    text = text.replace(anchor, row + anchor, 1)
    print("EDITIONS-PRO: строка preflight")
else:
    print("EDITIONS-PRO: строка уже есть")

# Итоговые перечни: состав и числа берутся из данных, поэтому здесь только состав.
old = ("Community + `quality-loop` + `shared-index` + `secret-broker` + "
       "`exclude-management` + `doc-ocr` + `doc-graph` + `provenance` + пять enterprise).")
new = ("Community + `quality-loop` + `shared-index` + `secret-broker` + "
       "`exclude-management` + `doc-ocr` + `doc-graph` + `provenance` + `preflight` + "
       "пять enterprise).")
if text.count(old) == 1:
    text = text.replace(old, new, 1)
    print("EDITIONS-PRO: состав enterprise-строки")
old = ("`secret-broker` + `exclude-management` + `doc-ocr` + `doc-graph` + "
       "`provenance`), в `missing` — пять enterprise.")
new = ("`secret-broker` + `exclude-management` + `doc-ocr` + `doc-graph` + "
       "`provenance` + `preflight`), в `missing` — пять enterprise.")
if text.count(old) == 1:
    text = text.replace(old, new, 1)
    print("EDITIONS-PRO: состав Pro-строки")
p.write_text(text, encoding="utf-8", newline="\n")

# --- 2. PRO-TIER ------------------------------------------------------------
p = ROOT / "enterprise" / "PRO-TIER.md"
text = p.read_text(encoding="utf-8")
anchor = "| `shared-index` | pro |"
row = ("| `preflight` | pro | `preflight` | `src/ragraf/preflight.py` | "
       "`tests/test_preflight.py` (34 свойства) |\n")
if "| `preflight` |" not in text:
    assert text.count(anchor) == 1, text.count(anchor)
    text = text.replace(anchor, row + anchor, 1)
    print("PRO-TIER: строка preflight")
p.write_text(text, encoding="utf-8", newline="\n")

# --- 3. EULA: уровень Pro называет возможность ------------------------------
for rel in ("community/EULA.md", "plugin/EULA.md"):
    p = ROOT / rel
    if not p.exists():
        continue
    text = p.read_text(encoding="utf-8")
    old = "`provenance` (провенанс документа и вывода:"
    new = ("`preflight` (цена и границы до старта: время разбора с погрешностью, "
           "слепые зоны динамики с адресами, готовность векторов и Joern; операция "
           "`preflight`), `provenance` (провенанс документа и вывода:")
    if text.count(old) == 1 and "`preflight`" not in text:
        text = text.replace(old, new, 1)
        p.write_text(text, encoding="utf-8", newline="\n")
        print(f"{rel}: preflight назван")
    else:
        print(f"{rel}: пропущено ({text.count(old)} совпадений)")

# --- 4. docs/index.md -------------------------------------------------------
p = ROOT / "docs" / "index.md"
text = p.read_text(encoding="utf-8")
anchor = ("| Чем измеряется поведение, а не индекс | "
          "[Кейсы поведения](03_implementation/QUALITY-CASES.md) |\n")
if anchor in text and "PREFLIGHT.md" not in text:
    text = text.replace(anchor, anchor +
                        "| Чего будет стоить индекс и что не покроется | "
                        "[Подготовка корпуса](03_implementation/PREFLIGHT.md) |\n", 1)
    p.write_text(text, encoding="utf-8", newline="\n")
    print("docs/index.md: ссылка")
else:
    print("docs/index.md: пропущено")

# --- 5. CHANGELOG -----------------------------------------------------------
p = ROOT / "community" / "CHANGELOG.md"
text = p.read_text(encoding="utf-8")
if "preflight" not in text:
    anchor = "## [Unreleased]\n\n"
    block = (
        "## [Unreleased]\n\n"
        "### Added — цена и границы до старта (этап X5, 2026-11-09)\n"
        "- **Возможность `preflight`** (pro) и операция `preflight`: осмотр\n"
        "  каталога ДО индексации, который ничего не создаёт (проверяется снимком\n"
        "  каталога до и после). Ответ: распределение по расширениям и число\n"
        "  файлов, доля сгенерированного кода, найденные миграции, ожидаемое время\n"
        "  разбора (замер на выборке тем же парсером с погрешностью по расхождению\n"
        "  половин), слепые зоны динамики по языкам с адресами `файл:строка`,\n"
        "  готовность векторов и Joern, эффект исключений.\n"
        "- **Единый текст отказа.** Один помощник `util.next_action(operation,\n"
        "  arg)` даёт четыре обязательные части: что не так, почему, ОДНА команда,\n"
        "  возможно ли это вообще. Подключён в отказах «индекса нет», «возможность\n"
        "  не в сборке», «издание закрыто», «лицензия недействительна», «режим ниже\n"
        "  full» и в исключении `IndexNotBuilt`. Виды отказа — закрытый список;\n"
        "  отказ не превращается в трассировку при неполном совете.\n"
        "- Инструмент MCP `ragraf_preflight`; проверки — `tests/test_preflight.py`\n"
        "  (34 свойства); документ — `docs/03_implementation/PREFLIGHT.md`.\n\n")
    assert text.count(anchor) == 1
    p.write_text(text.replace(anchor, block, 1), encoding="utf-8", newline="\n")
    print("CHANGELOG: запись X5")
else:
    print("CHANGELOG: уже есть")
