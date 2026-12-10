"""Правка revisions.py и indexer.py для этапа 9.

Правка идёт по ГРАНИЦАМ БЛОКА (от `def` до следующего разделителя), а не по
длинному тексту: тело `_purge_rev_data` — 52 строки с комментариями, и сверять
его посимвольно значит ловить расхождение в пробелах вместо проверки смысла.
"""

from __future__ import annotations

import pathlib
import sys

REVISIONS = pathlib.Path(r"C:\AutoClaw\RAGRAF\src\ragraf\revisions.py")
INDEXER = pathlib.Path(r"C:\AutoClaw\RAGRAF\src\ragraf\indexer.py")

PURGE_START = "    def _purge_rev_data(self, rev_id: str) -> None:"
PURGE_END_MARKER = "    # ---------------- события ----------------"

PURGE_NEW = '''    def _purge_rev_data(self, rev_id: str) -> None:
        """Удаление данных ревизии из графа, лексики и каталога CPG.

        Список таблиц ВЫЧИСЛЯЕТСЯ по схеме (`storage.tables_with_rev`), а не
        пишется здесь руками. Рукописный список не пополнялся, и документный
        слой (`document_chunk`, `document_node`, `document`) прожил вне политики:
        замер 30.10.2026 — 7 729 196 строк от 265 ревизий, которых в истории уже
        нет, 8,12 ГБ при 61 МБ свободных страниц. Ротация «работала» и не
        освобождала ничего: удалять было нечего из её списка.

        Артефакты CPG удаляются вместе с ревизией: файл `.cpg.bin`, распакованный
        каталог Joern и выгрузка `neo4jcsv`. Замер там же: 17,8 ГБ в `.ragraf/cpg`
        от 473 ревизий, данных которых в хранилищах нет; артефакт восстанавливается
        переиндексацией, поэтому хранить его для ротированной ревизии нечего.
        """
        from . import storage as storage_mod

        if self.cfg.graph_db.exists():
            conn = store.connect(self.cfg.graph_db)
            try:
                for table in storage_mod.tables_with_rev(conn):
                    conn.execute(f"DELETE FROM {table} WHERE rev_id = ?", (rev_id,))
                conn.execute("DELETE FROM rev WHERE rev_id = ?", (rev_id,))
                conn.commit()
            finally:
                conn.close()
        if self.cfg.lexvec_db.exists():
            conn = store.connect(self.cfg.lexvec_db)
            try:
                # В vec0 нет колонки rev_id: идентификаторы собираем из vec_meta.
                try:
                    ids = [
                        str(r["chunk_id"])
                        for r in conn.execute(
                            "SELECT chunk_id FROM vec_meta WHERE rev_id = ?", (rev_id,)
                        ).fetchall()
                    ]
                except sqlite3.Error:
                    ids = []
                for table in storage_mod.tables_with_rev(conn):
                    conn.execute(f"DELETE FROM {table} WHERE rev_id = ?", (rev_id,))
                if store.table_exists(conn, "vec_chunk") and ids:
                    for start in range(0, len(ids), 400):
                        part = ids[start : start + 400]
                        marks = ",".join("?" for _ in part)
                        try:
                            conn.execute(
                                f"DELETE FROM vec_chunk WHERE chunk_id IN ({marks})", tuple(part)
                            )
                        except sqlite3.Error:
                            break
                conn.commit()
            finally:
                conn.close()
        # Артефакты CPG ревизии: три пути, без обхода всего каталога.
        storage_mod.remove_artifacts(self.cfg, [rev_id])

'''

ROTATE_ANCHOR = '''        rotated = self.control.rotate(cfg.index.retain_revs)
        if rotated:
            self.report.notes.append(
                f"ротация: данные ревизий {', '.join(rotated)} удалены из хранилищ "
                f"(история сохранена)"
            )
'''

ROTATE_NEW = '''        rotated = self.control.rotate(cfg.index.retain_revs)
        if rotated:
            self.report.notes.append(
                f"ротация: данные ревизий {', '.join(rotated)} удалены из хранилищ "
                f"(история сохранена)"
            )
        # Политика хранения (этап 9): артефакты CPG и временные файлы убираются
        # здесь же. Они растут при каждой ПОЛНОЙ переиндексации, а команду
        # `compact` никто не запускает по расписанию — без этого шага политика
        # остаётся объявлением (замер 30.10.2026: 17,8 ГБ в `.ragraf/cpg`).
        # VACUUM тут не выполняется: он блокирует файл на десятки секунд.
        try:
            from . import storage as storage_mod

            compacted = storage_mod.auto_compact(cfg)
            if not compacted.get("skipped"):
                cpg_mb = round(int((compacted.get("cpg_removed") or {}).get("bytes", 0)) / 1_048_576, 1)
                temp_files = int((compacted.get("temp_removed") or {}).get("files", 0))
                if cpg_mb or temp_files:
                    self.report.notes.append(
                        f"хранение: убрано артефактов CPG {cpg_mb} МБ, "
                        f"временных файлов {temp_files} (VACUUM — отдельной командой)"
                    )
        except Exception as error:  # noqa: BLE001 — уборка не имеет права ронять индексацию
            self.report.notes.append(
                f"хранение: автоочистка не выполнена ({type(error).__name__}: {error})"
            )
'''


def patch_revisions() -> int:
    text = REVISIONS.read_text(encoding="utf-8")
    start = text.find(PURGE_START)
    end = text.find(PURGE_END_MARKER)
    if start < 0 or end < 0 or end <= start:
        print(f"СТОП: revisions.py: границы блока не найдены (start={start}, end={end})")
        return 1
    if "storage_mod.tables_with_rev" in text[start:end]:
        print("revisions.py: уже применено")
        return 0
    text = text[:start] + PURGE_NEW + text[end:]
    REVISIONS.write_text(text, encoding="utf-8", newline="\n")
    print(f"revisions.py обновлён ({len(text)} байт)")
    return 0


def patch_indexer() -> int:
    text = INDEXER.read_text(encoding="utf-8")
    count = text.count(ROTATE_ANCHOR)
    if count != 1:
        print(f"СТОП: indexer.py: вхождений {count}, ожидалось 1")
        return 1
    text = text.replace(ROTATE_ANCHOR, ROTATE_NEW, 1)
    INDEXER.write_text(text, encoding="utf-8", newline="\n")
    print(f"indexer.py обновлён ({len(text)} байт)")
    return 0


if __name__ == "__main__":
    code = patch_revisions()
    if code == 0:
        code = patch_indexer()
    sys.exit(code)
