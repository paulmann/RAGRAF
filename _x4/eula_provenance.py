"""EULA: возможность `provenance` (X1) названа в уровне Pro.

Найдено проверкой доктрины `SingleDeliveryCopy`: возможность написана, в базовой
линии объявлена, а в соглашении не названа — то есть предмет лицензии Pro описан
неполно. X4 эту строку не создавал, а обнаружил; чинится здесь, потому что
документ поставки обязан описывать то, что поставляется.
"""

import pathlib

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")
old = ("| Pro | уровень Community плюс `quality-loop` (контур качества: "
       "`quality_suite`, `quality_diff`, `quality_prune`, `quality_pair` — парный "
       "прогон по фиксированным кейсам), `shared-index`")
new = ("| Pro | уровень Community плюс `quality-loop` (контур качества: "
       "`quality_suite`, `quality_diff`, `quality_prune`, `quality_pair` — парный "
       "прогон по фиксированным кейсам), `provenance` (провенанс документа и "
       "вывода: `doc_asof` — редакция, действовавшая на дату, `dependents` — что "
       "опиралось на факт), `shared-index`")

for rel in ("community/EULA.md", "plugin/EULA.md"):
    path = ROOT / rel
    if not path.exists():
        print(f"!! нет файла {rel}")
        continue
    body = path.read_text(encoding="utf-8")
    count = body.count(old)
    if count != 1:
        print(f"!! {rel}: образец {count} раз")
        continue
    path.write_text(body.replace(old, new, 1), encoding="utf-8", newline="\n")
    print(f"{rel}: provenance назван в уровне Pro")
