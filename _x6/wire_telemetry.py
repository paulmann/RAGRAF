"""Телефония и фасад для X6: наблюдаемый хеш, две операции пина.

Порядок внутри файла выбран так, чтобы каждый шаг оставлял код собираемым:
колонка в журнале → её запись из `_record` → события → операции фасада.
"""

import pathlib

root = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x6")

# --- 1. Телеметрия: поле и колонка ------------------------------------------
p = root / "src" / "ragraf" / "telemetry.py"
text = p.read_text(encoding="utf-8")
old = '''    token_id: str = ""
    token_label: str = ""
'''
new = '''    token_id: str = ""
    token_label: str = ""
    # X6: хеш ОПИСАНИЯ операции, которым был сделан вызов. Пусто — не наблюдался
    # (операция без объявления, старая запись журнала): «не наблюдалось» и
    # «совпало» — разные состояния, и первое не должно выглядеть вторым.
    observed_hash: str = ""
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

# Колонка в INSERT и в миграции.
old = '''                       arg_hash, arg_digest, token_id, token_label,
                       stale, missed)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"""'''
new = '''                       arg_hash, arg_digest, token_id, token_label,
                       stale, missed, observed_hash)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"""'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

old = '''                1 if rec.stale else 0,
                1 if rec.missed else 0,
            ),'''
new = '''                1 if rec.stale else 0,
                1 if rec.missed else 0,
                rec.observed_hash or None,
            ),'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

# Догоняющая миграция: старые журналы не требуют удаления.
old = '''        for column in ("stale", "missed", "replaces_chars"):'''
new = '''        # X6: наблюдаемый хеш описания. Колонка добавляется к существующим
        # журналам; у старых записей NULL — «не наблюдалось», и это названо.
        try:
            self.control.conn.execute(
                "ALTER TABLE usage_call ADD COLUMN observed_hash TEXT")
        except Exception:
            pass   # колонка уже есть: это норма при повторном запуске
        for column in ("stale", "missed", "replaces_chars"):'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("telemetry: observed_hash")

# --- 2. Фасад: наблюдение в _record ----------------------------------------
p = root / "src" / "ragraf" / "facade.py"
text = p.read_text(encoding="utf-8")
old = '''            missed = bool(data) and not bool(data.get("found")) and not error
            self.telemetry.record(
                CallRecord('''
new = '''            missed = bool(data) and not bool(data.get("found")) and not error
            # X6: хеш описания операции, которым сделан вызов. Считается из
            # `surface` (кэш по времени правки facade.py), поэтому вызов не
            # платит разбором AST. Пустая строка — «объявление недоступно»,
            # и это отличается от «хеш совпал».
            observed = self._observed_hash(name)
            self.telemetry.record(
                CallRecord('''
assert text.count(old) == 1
text = text.replace(old, new, 1)

old = '''                    replaces_chars=saved_chars,
                )
            )
        except Exception:
            pass
'''
new = '''                    replaces_chars=saved_chars,
                    observed_hash=observed,
                )
            )
            if observed:
                from . import pin as pin_mod

                pin_mod.observe(self.control.conn, name[3:] if name.startswith("op_")
                                else name, observed, root=self.cfg.root)
        except Exception:
            pass

    def _observed_hash(self, name: str) -> str:
        """Хеш объявления операции. Пусто — объявление не прочиталось.

        Исключение здесь не поднимается: журнал вспомогателен, и его сбой не
        имеет права ломать ответ операции (то же правило, что у телеметрии).
        """
        try:
            from . import pin as pin_mod

            op = name[3:] if name.startswith("op_") else name
            return pin_mod.hash_of(self.cfg.root, op)
        except Exception:  # noqa: BLE001 — причина видна в поле «пусто»
            return ""
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)
p.write_text(text, encoding="utf-8", newline="\n")
print("facade: наблюдение хеша в _record")
