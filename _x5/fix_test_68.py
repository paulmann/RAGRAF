"""Проверки 6 и 8: действующая ревизия и снимок без служебных файлов индекса.

Измерено первым прогоном:

  * `current_rev()` читает `rev.json` раньше базы, поэтому перевода состояния в
    базе мало — отказ не наступал (операция просто отвечала пустым результатом);
  * открытие фасада создаёт внутри `.ragraf` служебные файлы (журнал соединений,
    `-wal`), и полный снимок каталога от этого меняется — хотя `preflight` к ним
    не прикасается. Поэтому на фасадной проверке сравнивается всё, КРОМЕ
    `.ragraf`, а на чистом `scan()` — весь каталог целиком.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_preflight.py")
text = p.read_text(encoding="utf-8")

old = '''def snapshot(root: pathlib.Path) -> list[str]:
    """Полный снимок каталога: и файлы, и каталоги — с относительными путями."""
    out: list[str] = []
    for path in sorted(root.rglob("*")):
        out.append(util.to_posix(path.relative_to(root)) + ("/" if path.is_dir() else ""))
    return out
'''
new = '''def snapshot(root: pathlib.Path, *, skip: tuple[str, ...] = ()) -> list[str]:
    """Снимок каталога: файлы и каталоги с относительными путями.

    `skip` нужен фасадной проверке: открытие фасада само создаёт внутри
    `.ragraf` служебные файлы (журнал, `-wal`), и без исключения сравнение
    обвиняло бы `preflight` в чужой записи.
    """
    out: list[str] = []
    for path in sorted(root.rglob("*")):
        relative = util.to_posix(path.relative_to(root))
        if any(relative == item.rstrip("/") or relative.startswith(item)
               for item in skip):
            continue
        out.append(relative + ("/" if path.is_dir() else ""))
    return out
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

old = '''    import sqlite3  # noqa: PLC0415 — правка состояния фикстуры
    conn = sqlite3.connect(str(cfg.graph_db))
    try:
        conn.execute("UPDATE rev SET state = 'aborted'")
        conn.commit()
    finally:
        conn.close()
    facade = Facade(load_config(config_path), telemetry=False, watch=False)
'''
new = '''    import sqlite3  # noqa: PLC0415 — правка состояния фикстуры
    conn = sqlite3.connect(str(cfg.graph_db))
    try:
        conn.execute("UPDATE rev SET state = 'aborted'")
        conn.commit()
    finally:
        conn.close()
    # `rev.json` читается раньше базы (см. ControlStore.current_rev), поэтому
    # одного состояния в базе мало: паспорт ревизии тоже убирается.
    rev_file = pathlib.Path(cfg.rev_file)
    rev_backup = rev_file.with_suffix(".json.x5-backup")
    if rev_file.exists():
        rev_file.replace(rev_backup)
    facade = Facade(load_config(config_path), telemetry=False, watch=False)
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

old = '''    conn = sqlite3.connect(str(cfg.graph_db))
    try:
        conn.execute("UPDATE rev SET state = 'ready'")
        conn.commit()
    finally:
        conn.close()
    before_live = snapshot(project)
'''
new = '''    conn = sqlite3.connect(str(cfg.graph_db))
    try:
        conn.execute("UPDATE rev SET state = 'ready'")
        conn.commit()
    finally:
        conn.close()
    if rev_backup.exists():
        rev_backup.replace(rev_file)
    before_live = snapshot(project, skip=(".ragraf/",))
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

old = '''    after_live = snapshot(project)
'''
new = '''    after_live = snapshot(project, skip=(".ragraf/",))
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("test_preflight: ревизия и снимок исправлены")
