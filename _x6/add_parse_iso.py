"""Возраст пина: разбор метки времени рядом с `now_iso`.

`util.now_iso` пишет ISO-8563 с часовым поясом; обратного разбора в `util` не
было, а возраст пина — часть ответа («оба хеша и возраст»), поэтому разбор
кладётся рядом с записью, а не в `pin.py`: две реализации одного формата
разошлись бы.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\src\ragraf\util.py")
text = p.read_text(encoding="utf-8")
anchor = '''def batched(items: Iterable[Any], size: int) -> Iterator[list[Any]]:'''
addition = '''def parse_iso(stamp: str):
    """Разобрать метку, записанную `now_iso`. None — если формат чужой.

    Возврат — `datetime` с часовым поясом. «Не разобралось» и «ноль» различимы:
    вызывающий обязан назвать причину, а не показывать возраст 0 секунд.
    """
    from datetime import datetime

    text = str(stamp or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


'''
assert text.count(anchor) == 1
p.write_text(text.replace(anchor, addition + anchor, 1), encoding="utf-8", newline="\n")
print("util: parse_iso")
