import pathlib

p = pathlib.Path(r"C:\AutoClaw\RAGRAF.git\RAGRAF\_x4\src\ragraf\facade.py")
t = p.read_text(encoding="utf-8")
anchors = [
    "    def op_quality_prune(self, keep: int | None = None, dry_run: bool = True,",
]
method = '''    def op_quality_pair(self, from_run: int = 0, to_run: int = 0) -> dict:
        """50. Парный прогон: те же фиксированные кейсы, два прогона, вердикт по кейсам.

        Зачем отдельная операция, а не ветка `quality_diff`. `quality_diff`
        сравнивает ПОКАЗАТЕЛИ ИНДЕКСА и намеренно не выносит вердикт между
        ревизиями: правка кода законно меняет числа (см. docstring выше). Здесь
        вопрос другой и вердикт обязателен: «тот же набор вопросов отвечается
        хуже или лучше». Поэтому рядом живут два ответа, и различие названо в
        самом ответе полем `differs_from_quality_diff`, а не только в документах.

        Блокирующее правило: если хотя бы один ранее проходивший кейс упал, общий
        вердикт НЕ может быть «не хуже». Среднее скрыло бы ровно тот случай, ради
        которого парный прогон и делается.

        Ничего не пишется: прогоны уже записаны `quality_suite`, здесь только
        чтение журнала и сравнение блоков `cases`.
        """
        env = self.make_env("quality_pair", provenance="journal")
        quality_mod, refusal = self._feature_module(
            "quality_pair", "quality_loop", "quality-loop")
        if refusal is not None:
            return refusal
        try:
            data = quality_mod.pair_runs(
                quality_mod.Sources.from_facade(self),
                from_run=int(from_run or 0),
                to_run=int(to_run or 0),
            )
        except quality_mod.QualityRefusal as exc:
            data = {"ok": False, "reason": str(exc)}
        except Exception as exc:  # noqa: BLE001 — причина названа
            data = {"ok": False,
                    "reason": f"сравнение не выполнено: {type(exc).__name__}: {exc}"}
        env.result = data
        env.found = bool(data.get("ok"))
        if not env.found:
            env.error = f"QualityPairRefusal: {data.get('reason') or 'сравнение не выполнено'}"
            env.extra["suggest"] = ["quality_suite", "quality_diff"]
        else:
            env.extra["verdict"] = data.get("verdict")
            env.extra["pair_basis"] = data.get("pair_basis")
            env.extra["regressions"] = list(data.get("regressions") or [])
            env.extra["same_state"] = bool(data.get("same_state"))
        self._record_external(
            "quality_pair",
            {**data, "reason": data.get("reason") or "сравнение выполнено"},
        )
        return env.to_dict()

'''
assert t.count(anchors[0]) == 1, t.count(anchors[0])
t = t.replace(anchors[0], method + anchors[0], 1)
p.write_text(t, encoding="utf-8", newline="\n")
print("facade: op_quality_pair добавлена")
