import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF\tests\test_quality_loop.py")
t = p.read_text(encoding="utf-8")
old = '''        # `measures` — блок одного расчёта показателей (ПРОМТ-И10). Он входит в
        # отпечаток: два РАЗНЫХ измерения не должны давать один digest.
        # В наборе ключей теперь и `journal` (ПРОМТ-И11): состояние журнала
        # прогонов видно в измерении, но в отпечаток не входит.
        check(set(stored) <= {"ok", "reason", "rev", "capability", "checks", "totals",
                             "findings", "corpus", "limits", "digest", "measures",
                             "journal"},'''
new = '''        # `measures` — блок одного расчёта показателей (ПРОМТ-И10). Он входит в
        # отпечаток: два РАЗНЫХ измерения не должны давать один digest.
        # В наборе ключей теперь и `journal` (ПРОМТ-И11): состояние журнала
        # прогонов видно в измерении, но в отпечаток не входит.
        # X4: `cases` — проверка фиксированных кейсов; в отпечаток НЕ входит (C7),
        # поэтому прогон с файлом кейсов и без него даёт один digest индекса.
        check(set(stored) <= {"ok", "reason", "rev", "capability", "checks", "totals",
                             "findings", "corpus", "limits", "digest", "measures",
                             "journal", "cases"},'''
assert t.count(old) == 1, t.count(old)
p.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")
print("test_quality_loop: ключ cases объявлен")
