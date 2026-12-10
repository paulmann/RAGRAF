"""Правка facade.py для этапа 9: операция `compact` и объём cpg в `index_status`.

Обе правки — по границам блоков и по уникальному якорю возврата; каждая
проверяется на «ровно одно вхождение».
"""

from __future__ import annotations

import pathlib
import sys

PATH = pathlib.Path(r"C:\AutoClaw\RAGRAF\src\ragraf\facade.py")

STORAGE_ANCHOR = '''        return {
            "total_gb": total_gb,
            "budget_gb": budget_gb,
            "over_budget": total_gb > budget_gb,
            "stores": sizes,
            "revisions_in_history": len(history),
            "revisions_with_data": len([r for r in history]),
            "document_rows": document_rows,
            "orphan_revisions": len(orphans),
            "orphan_document_rows": sum(orphans.values()),
            "note": note,
        }
'''

STORAGE_NEW = '''        # --- объём, которого в ответе не было ---
        # Замер 30.10.2026: `.ragraf` занимал 26 829 МБ, из них `cpg/` 17 831 МБ —
        # вдвое больше обоих хранилищ индекса вместе. Ответ называл 8,6 ГБ, то есть
        # на вопрос «сколько занимает RAGRAF» отвечал меньше половины правды.
        # Поэтому рядом с размерами баз идут каталог `cpg` и временные каталоги,
        # а в `stores` добавлено третье хранилище — `control.sqlite` (история,
        # журналы, настройки доступа): оно не входит в `total_gb`, потому что
        # бюджет `storage_warn_gb` задан для индекса, и подмена смысла сделала бы
        # предупреждение ложным.
        control_entry: dict = {"path": "control.sqlite", "bytes": 0, "mb": 0.0}
        try:
            from pathlib import Path as _Path3

            control_path = _Path3(self.cfg.control_db)
            if control_path.is_file():
                control_entry["bytes"] = control_path.stat().st_size
                control_entry["mb"] = round(int(control_entry["bytes"]) / 1_048_576, 1)
        except Exception:  # noqa: BLE001 — размер не имеет права ломать ответ
            pass
        sizes["control"] = control_entry

        cpg: dict = {}
        tmp: dict = {}
        try:
            from pathlib import Path as _Path4

            from . import storage as storage_mod

            arts = storage_mod.cpg_artifacts(self.cfg)
            known = set(history)
            artifact_revs = set(arts["bins"]) | set(arts["workspaces"]) | set(arts["exports"])
            retained = sorted(artifact_revs & known)
            cpg = {
                "bytes": int(arts["total_bytes"]),
                "mb": round(int(arts["total_bytes"]) / 1_048_576, 1),
                "bins": len(arts["bins"]),
                "workspaces": len(arts["workspaces"]),
                "exports": len(arts["exports"]),
                "empty_workspaces": len(arts["empty_workspaces"]),
                "temp_mb": round(sum(int(v["bytes"]) for v in arts["temp"]) / 1_048_576, 1),
                "revisions_with_artifacts": len(artifact_revs),
                "retained_revisions": retained,
                "orphan_artifacts": len(artifact_revs - known),
            }
            tmp = {
                "cpg_tmp_mb": round(int(arts["tmp_bytes"]) / 1_048_576, 1),
                "cpg_tmp_files": int(arts["tmp_files"]),
                "ragraf_tmp_mb": round(
                    storage_mod.path_bytes(_Path4(self.cfg.ragraf_dir) / "tmp") / 1_048_576, 1),
                "limit_mb": int(self._settings_value("storage_tmp_max_mb", 512) or 512),
            }
        except Exception as error:  # noqa: BLE001 — объём не имеет права ломать статус
            cpg = {"error": f"{type(error).__name__}: {str(error)[:120]}"}

        ragraf_total_mb = round(
            (int(sizes["graph"]["bytes"]) + int(sizes["lexvec"]["bytes"])
             + int(control_entry["bytes"]) + int(cpg.get("bytes") or 0)
             + int(tmp.get("ragraf_tmp_mb") or 0) * 1_048_576) / 1_048_576, 1)
        if cpg.get("orphan_artifacts"):
            tail_note = (f"каталог cpg занимает {cpg['mb']} МБ, из них артефакты "
                         f"{cpg['orphan_artifacts']} ревизий вне истории — убирает "
                         f"`ragraf compact --apply`")
            note = f"{tail_note}; {note}" if note else tail_note
        elif cpg.get("mb"):
            cpg_note = f"каталог cpg занимает {cpg['mb']} МБ (в total_gb не входит)"
            note = f"{cpg_note}; {note}" if note else cpg_note
        return {
            "total_gb": total_gb,
            "budget_gb": budget_gb,
            "over_budget": total_gb > budget_gb,
            "stores": sizes,
            "revisions_in_history": len(history),
            "revisions_with_data": len([r for r in history]),
            "revisions_retained": self._revisions_retained(len(history)),
            "document_rows": document_rows,
            "orphan_revisions": len(orphans),
            "orphan_document_rows": sum(orphans.values()),
            "cpg": cpg,
            "tmp": tmp,
            "ragraf_total_mb": ragraf_total_mb,
            "note": note,
        }

    def _revisions_retained(self, in_stores: int) -> int:
        """Сколько ревизий политика обязуется хранить (для читателя чисел).

        Отдельный метод, потому что читателей настройки в фасаде уже три, и
        четвёртый способ прочитать тот же файл разошёлся бы с ними молча.
        """
        try:
            return min(int(self._settings_value("retain_revs", 3) or 3), int(in_stores))
        except Exception:  # noqa: BLE001
            return min(3, int(in_stores))
'''

COMPACT_ANCHOR = '''    # ---------------- доказательность графа (этап 8) ----------------
'''

COMPACT_NEW = '''    def op_compact(self, apply: bool = False, vacuum: bool | None = None,
                   retain: int | None = None) -> dict:
        """Политика хранения: сколько занимает `.ragraf` и что можно убрать.

        По умолчанию — только план: операция, меняющая диск, обязана сначала
        назвать числа, а решение остаётся за вызывающим. `apply=True` удаляет
        хвост ротации, артефакты CPG вне хранения и временные файлы, затем
        выполняет `VACUUM` там, где это оправдано.

        Замер, ради которого операция появилась (30.10.2026): `.ragraf` занимал
        26 829 МБ при 8 808 МБ данных индекса; в `cpg/` лежали артефакты 473
        ревизий, которых в хранилищах уже нет, а в лексике — 7 729 196 строк
        документного слоя от 265 ревизий вне истории. Чистка хвоста и `VACUUM`
        на копии вернули 7,1 ГБ при целой активной ревизии (945 / 5 740 / 77 240).

        Границы: история ревизий (`control.sqlite`) не меняется никогда; активная
        ревизия защищена проверкой; артефакты с неопознанными именами не
        удаляются; удаление, задевшее живую ревизию, откатывает ответ ошибкой
        `StoragePolicyError`, а не «дочищается».
        """
        from . import storage as storage_mod

        env = self.make_env("compact", provenance="config")
        try:
            if apply:
                data = storage_mod.apply(self.cfg, vacuum=vacuum, retain=retain)
            else:
                data = storage_mod.plan(self.cfg, retain=retain)
        except storage_mod.StoragePolicyError as error:
            env.found = False
            env.error = str(error)
            env.extra["suggest"] = ["index_status", "compact"]
            return env.to_dict()
        except Exception as error:  # noqa: BLE001 — причина отказа важнее типа
            env.found = False
            env.error = f"{type(error).__name__}: {error}"
            env.extra["suggest"] = ["index_status", "compact"]
            return env.to_dict()
        env.result = data
        env.found = True
        if apply:
            env.extra["next"] = ("очистка выполнена: числа до/после в result; "
                                 "история ревизий не изменилась")
        else:
            env.extra["next"] = ("план ничего не менял: выполнение — "
                                 "`ragraf compact --apply --yes` после бэкапа")
        return env.to_dict()

    # ---------------- доказательность графа (этап 8) ----------------
'''


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    if "def op_compact" in text:
        print("facade.py: уже применено")
        return 0
    for label, anchor, replacement in (
        ("_storage", STORAGE_ANCHOR, STORAGE_NEW),
        ("op_compact", COMPACT_ANCHOR, COMPACT_NEW),
    ):
        count = text.count(anchor)
        if count != 1:
            print(f"СТОП: {label}: вхождений {count}, ожидалось 1")
            return 1
        text = text.replace(anchor, replacement, 1)
    PATH.write_text(text, encoding="utf-8", newline="\n")
    print(f"facade.py обновлён ({len(text)} байт)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
