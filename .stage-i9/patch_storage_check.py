"""Расширить `check_storage_disclosure.py`: сверить объём cpg и третье хранилище.

Зачем. После этапа 9 ответ `index_status` называет ещё три вещи: хранилище
управления (`control.sqlite`), каталог `cpg` и временные каталоги. Проверка,
которая сверяет только граф и лексику, эти числа не сторожит — а именно они
и были невидимы до этапа 9 (17,8 ГБ в `cpg` при ответе «8,6 ГБ»).
"""

from __future__ import annotations

import pathlib
import sys

PATH = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\check_storage_disclosure.py")

DOC_OLD = '''  5. если хвост есть — в ответе есть `note` с числом (иначе читатель чисел его не увидит).
'''
DOC_NEW = '''  5. если хвост есть — в ответе есть `note` с числом (иначе читатель чисел его не увидит);
  6. `storage.stores.control.bytes` равен размеру `control.sqlite` — третье хранилище,
     добавленное этапом 9 (история ревизий, журналы, настройки доступа);
  7. `storage.cpg.bytes` равен фактическому объёму `.ragraf/cpg` — каталог, который
     до этапа 9 не назывался вовсе, хотя занимал вдвое больше обоих хранилищ;
  8. `storage.ragraf_total_mb` согласован с суммой трёх хранилищ, `cpg` и `tmp`.
'''

ADD_ANCHOR = '''    # 5. Примечание при хвосте.
'''

ADD_NEW = '''    # 6. Третье хранилище — управление (этап 9).
    control_entry = (storage.get("stores") or {}).get("control") or {}
    control_path = pathlib.Path(cfg.control_db)
    if control_path.is_file():
        if int(control_entry.get("bytes") or -1) != control_path.stat().st_size:
            problems.append(
                f"control: в ответе {control_entry.get('bytes')} байт, на диске "
                f"{control_path.stat().st_size}")
    else:
        problems.append("control: файла нет, а блок storage его описывает")

    # 7. Каталог cpg: объём против диска (независимый обход).
    cpg_entry = storage.get("cpg") or {}
    cpg_dir = pathlib.Path(cfg.ragraf_dir) / "cpg"
    actual_cpg = 0
    if cpg_dir.is_dir():
        stack = [cpg_dir]
        while stack:
            current = stack.pop()
            for item in current.iterdir():
                try:
                    if item.is_dir():
                        stack.append(item)
                    elif item.is_file():
                        actual_cpg += item.stat().st_size
                except OSError:
                    continue
    if int(cpg_entry.get("bytes") or -1) != actual_cpg:
        problems.append(f"cpg: в ответе {cpg_entry.get('bytes')} байт, на диске {actual_cpg}")

    # 8. Итог по хранилищам, cpg и tmp.
    total_answer_mb = float(storage.get("ragraf_total_mb") or 0.0)
    expected_mb = round(
        sum(int(((storage.get("stores") or {}).get(key) or {}).get("bytes") or 0)
            for key in ("graph", "lexvec", "control"))
        / 1_048_576
        + int(cpg_entry.get("bytes") or 0) / 1_048_576
        + int((storage.get("tmp") or {}).get("ragraf_tmp_mb") or 0), 1)
    if abs(total_answer_mb - expected_mb) > 0.3:
        problems.append(f"ragraf_total_mb {total_answer_mb} не совпадает с суммой {expected_mb}")

    # 5. Примечание при хвосте.
'''


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    if "actual_cpg" in text:
        print("check_storage_disclosure.py: уже расширен")
        return 0
    for label, old, new in (("docstring", DOC_OLD, DOC_NEW), ("checks", ADD_ANCHOR, ADD_NEW)):
        if text.count(old) != 1:
            print(f"СТОП: {label}: вхождений {text.count(old)}, ожидалось 1")
            return 1
        text = text.replace(old, new, 1)
    PATH.write_text(text, encoding="utf-8", newline="\n")
    print("check_storage_disclosure.py расширен: control, cpg, итог")
    return 0


if __name__ == "__main__":
    sys.exit(main())
