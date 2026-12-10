# -*- coding: utf-8 -*-
"""Качественный цикл: образцы чисел README приведены к английскому основному документу.

Измеренный дефект этапа И23: после перевода `README.md` на английский три
проверки контура качества продолжали искать русские обороты и объявили провал —
«README называет размеры собственного индекса», «…текущий размер реестра…»,
«полигон… помечен снимком». Сами числа были верны; расходился ЯЗЫК образца.
Ровно поэтому Числа и слова проверяются одним образцом в двух местах — чекером и
контуром качества: правку надо вносить в оба, иначе одна из проверок молчит.

Правки — три образца, каждый с проверкой «найдено ровно одно место».
"""
from __future__ import annotations

import sys
from pathlib import Path

SNAPSHOT_OLD = '''    snapshot = re.search(r"индекс RAGRAF — ([\\d ]+?)\\s*файл\\w*,\\s*([\\d ]+?)\\s*уз(?:ел|л)\\w*"
                         r"\\s+и\\s+([\\d ]+?)\\s*р[её]б\\w*", readme_text)'''

SNAPSHOT_NEW = '''    snapshot = re.search(r"the RAGRAF index itself — ([\\d ]+?)\\s*files,\\s*([\\d ]+?)\\s*nodes"
                         r"\\s+and\\s+([\\d ]+?)\\s*edges", readme_text)'''

LIVE_OLD = '''    live = re.search(r"по реестру на (\\d{2})\\.(\\d{2})\\.(\\d{4})[^\\d]{0,80}?(\\d+)\\s+корпус\\w*,"
                     r"\\s*(\\d+)\\s+проиндексирован", polygon_text)
    snapshot_mark = re.search(r"снимок на (\\d{2}\\.\\d{2}\\.\\d{4})", polygon_text)'''

LIVE_NEW = '''    live = re.search(r"by the registry on (\\d{2})\\.(\\d{2})\\.(\\d{4})[^\\d]{0,80}?(\\d+)\\s+corpora,"
                     r"\\s*(\\d+)\\s+indexed", polygon_text)
    snapshot_mark = re.search(r"snapshot of (\\d{2}\\.\\d{2}\\.\\d{4})", polygon_text)'''

MARK_OLD = '''        check("не текущее состояние" in tail,
              "снимок полигона оговорён как не текущее состояние")'''

MARK_NEW = '''        check("not the current state" in tail,
              "снимок полигона оговорён как не текущее состояние")'''


def main() -> int:
    if len(sys.argv) != 2:
        print("ОТКАЗ: нужен один аргумент — путь к tests/test_quality_loop.py")
        return 2
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    for old, new, what in (
        (SNAPSHOT_OLD, SNAPSHOT_NEW, "образец размеров индекса"),
        (LIVE_OLD, LIVE_NEW, "образцы реестра и снимка"),
        (MARK_OLD, MARK_NEW, "оговорка о снимке"),
    ):
        count = text.count(old)
        if count != 1:
            print(f"ОТКАЗ: {what} — место найдено {count} раз")
            return 2
        text = text.replace(old, new, 1)
        print(f"правка: {what}")
    path.write_bytes(text.encode("utf-8"))
    print(f"записано: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
