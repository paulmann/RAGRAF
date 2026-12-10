"""Проверки 6 и 8 набора: индекс нужен фасаду, значит его надо построить.

Фасад отказывается открываться без файлов индекса (`IndexNotBuilt`). Поэтому
набор строит индекс песочного корпуса, затем переводит ревизию в состояние, при
котором действующей нет: именно так возникает отказ «индекса нет» уже ПОСЛЕ
сборки — и его текст обязан нести одну команду.

Заодно проверяется текст самого исключения: он тоже собран помощником.
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_preflight.py")
text = p.read_text(encoding="utf-8")

old = '''    print()
    print("=" * 78)
    print("6. ОТКАЗ: ПРИЧИНА, ОДНА КОМАНДА, ВОЗМОЖНОСТЬ")
    print("=" * 78)
    config_path = sandbox / "corpus.yaml"
    init_corpus.create_config(project, project="corpus", config_path=config_path)
    facade = Facade(load_config(config_path), telemetry=False, watch=False)
    try:
        refusal = facade.op_search("контроллер")
    finally:
        facade.close()
'''
new = '''    print()
    print("=" * 78)
    print("6. ОТКАЗ: ПРИЧИНА, ОДНА КОМАНДА, ВОЗМОЖНОСТЬ")
    print("=" * 78)
    config_path = sandbox / "corpus.yaml"
    init_corpus.create_config(project, project="corpus", config_path=config_path)
    cfg = load_config(config_path)

    # Сначала — отказ ДО сборки: фасад не открывается, и текст исключения обязан
    # нести команду, а не только перечень отсутствующих файлов.
    from ragraf.facade import IndexNotBuilt  # noqa: PLC0415 — нужен только здесь
    try:
        Facade(cfg, telemetry=False, watch=False)
        early = ""
    except IndexNotBuilt as exc:
        early = str(exc)
    check("python tools/ragraf.py" in early and "index" in early,
          "исключение при сборке фасада называет команду", early[:120])

    # Теперь индекс есть, но действующей ревизии нет — так отказ возникает уже
    # после сборки, и его форма обязана быть той же.
    from ragraf.indexer import Indexer  # noqa: PLC0415 — только для фикстуры
    indexer = Indexer(cfg)
    try:
        report = indexer.run(with_vectors=False)
    finally:
        indexer.close()
    check(report.ok, "индекс песочного корпуса построен", str(report.notes[-2:]))
    import sqlite3  # noqa: PLC0415 — правка состояния фикстуры
    conn = sqlite3.connect(str(cfg.graph_db))
    try:
        conn.execute("UPDATE rev SET state = 'aborted'")
        conn.commit()
    finally:
        conn.close()
    facade = Facade(load_config(config_path), telemetry=False, watch=False)
    try:
        refusal = facade.op_search("контроллер")
    finally:
        facade.close()
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

# Восстановить ревизию перед проверкой 8: иначе фасад снова не откроется.
old8 = '''    before_live = snapshot(project)
    facade = Facade(load_config(config_path), telemetry=False, watch=False)
'''
new8 = '''    conn = sqlite3.connect(str(cfg.graph_db))
    try:
        conn.execute("UPDATE rev SET state = 'ready'")
        conn.commit()
    finally:
        conn.close()
    before_live = snapshot(project)
    facade = Facade(load_config(config_path), telemetry=False, watch=False)
'''
assert text.count(old8) == 1
text = text.replace(old8, new8, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("test_preflight: проверки 6 и 8 через настоящий индекс")
