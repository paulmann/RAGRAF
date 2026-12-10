"""Единый текст отказа в фасаде: один помощник вместо трёх формулировок.

Правятся три места (`_no_index`, `_feature_refusal`, `_edition_refusal`) и один
отказ по режиму (`slice`). Формат остаётся обратно совместимым: `suggest`
сохраняется, а рядом появляется раздел `next_action` с четырьмя обязательными
полями (что не так, почему, одна команда, возможно ли вообще).
"""

import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x5\src\ragraf\facade.py")
text = p.read_text(encoding="utf-8")

# --- 1. _no_index -----------------------------------------------------------
old = '''    def _no_index(self, env: Envelope) -> dict:
        env.found = False
        env.error = "индекс не создан: выполните ragraf index --project <config>"
        return env.to_dict()
'''
new = '''    def _config_hint(self) -> str:
        """Подсказка пути к конфигу для текста отказа: он есть у фасада всегда.

        Нужна, чтобы совет в отказе был ГОТОВОЙ командой, а не «сделайте что-то
        подходящее»: агент не обязан угадывать путь к конфигу корпуса.
        """
        path = getattr(self.cfg, "config_path", None)
        return util.to_posix(path) if path else ""

    def _no_index(self, env: Envelope) -> dict:
        """Отказ «индекса нет» — с одной командой и признаком возможности.

        Формулировка одна на весь продукт (`util.next_action`): прежде текст был
        зашит здесь, и другой отказ того же вида говорил иначе.
        """
        env.found = False
        advice = util.next_action(env.op, self._config_hint(), kind="no_index")
        env.error = f"индекс не создан: {advice['action']}"
        env.extra["next_action"] = advice
        return env.to_dict()
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

# --- 2. _feature_refusal -----------------------------------------------------
old = '''        env.extra["refused"] = {
            "reason": reason,
            "operation": operation,
            "feature": feature,
            "module": f"{module}.py",
            "error": type(error).__name__,
            "edition": self.edition_state().effective,
            "suggest": "какие возможности есть в сборке: python tools/ragraf.py edition",
        }
'''
new = '''        env.extra["refused"] = {
            "reason": reason,
            "operation": operation,
            "feature": feature,
            "module": f"{module}.py",
            "error": type(error).__name__,
            "edition": self.edition_state().effective,
            "suggest": "какие возможности есть в сборке: python tools/ragraf.py edition",
            "next_action": util.next_action(operation, self._config_hint(),
                                            kind="feature", detail=f"модуля «{module}.py» нет"),
        }
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

# --- 3. _edition_refusal -----------------------------------------------------
old = '''        env.extra["refused"] = {
            "reason": reason,
            "operation": op,
            "feature": decision.get("feature"),
            "requires_edition": decision.get("requires_edition"),
            "edition": self.edition_state().effective,
            "suggest": "какое издание действует: python tools/ragraf.py edition",
        }
'''
new = '''        env.extra["refused"] = {
            "reason": reason,
            "operation": op,
            "feature": decision.get("feature"),
            "requires_edition": decision.get("requires_edition"),
            "edition": self.edition_state().effective,
            "suggest": "какое издание действует: python tools/ragraf.py edition",
            # Вид отказа различает «издание не то» и «лицензия недействительна»:
            # советы у них разные, и сводить их к одному значит давать неверный.
            "next_action": util.next_action(
                op, self._config_hint(),
                kind="license" if str(decision.get("license") or "") else "edition",
                detail=reason),
        }
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

# --- 4. Отказ по режиму (slice) ---------------------------------------------
old = '''            env.extra["capability_reason"] = (
                "Joern не использован при индексации"
                if not self.capability_joern_used()
                else f"экспорт графа свойств кода не удался (режим {cap})"
            )
'''
new = '''            env.extra["capability_reason"] = (
                "Joern не использован при индексации"
                if not self.capability_joern_used()
                else f"экспорт графа свойств кода не удался (режим {cap})"
            )
            env.extra["next_action"] = util.next_action(
                "slice", self._config_hint(), kind="degraded",
                detail=f"режим {cap}")
'''
assert text.count(old) == 1
text = text.replace(old, new, 1)

p.write_text(text, encoding="utf-8", newline="\n")
print("facade: отказы сведены к util.next_action")
