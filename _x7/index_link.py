"""Ссылка на сводный документ этапов в оглавлении документации."""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\docs\index.md")
text = p.read_text(encoding="utf-8")
anchor = ("| Как узнать, что контракт операций изменился | "
          "[Пиннинг подписи](03_implementation/CONTRACT-PIN.md) |\n")
row = ("| Что поставлено этапами X1–X6 и чем проверено | "
       "[Сводка этапов](03_implementation/STAGES-X1-X6.md) |\n")
if "STAGES-X1-X6.md" in text:
    print("ссылка уже есть")
else:
    assert text.count(anchor) == 1
    p.write_text(text.replace(anchor, anchor + row, 1), encoding="utf-8", newline="\n")
    print("docs/index.md: ссылка добавлена")
