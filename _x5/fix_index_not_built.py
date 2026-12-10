"""Отказ при сборке фасада — тоже с одной командой (X5).

Исключение `IndexNotBuilt` поднимается ДО открытия хранилищ, и раньше оно
называло только отсутствующие файлы: человек видел, чего нет, но не видел, что
сделать. Теперь текст собирается тем же помощником, что и остальные отказы.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x5\src\ragraf\facade.py")
text = p.read_text(encoding="utf-8")
old = '''        if _absent:
            raise IndexNotBuilt("индекс не создан: нет файла " + ", ".join(_absent))
'''
new = '''        if _absent:
            # Одна команда в самом исключении: перехвативший его агент не должен
            # угадывать путь к конфигу — он уже известен здесь.
            _advice = util.next_action(
                "index", util.to_posix(getattr(cfg, "config_path", "")),
                kind="no_index", detail="нет файла " + ", ".join(_absent))
            raise IndexNotBuilt("индекс не создан: " + str(_advice["action"]))
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("facade: IndexNotBuilt с командой")
