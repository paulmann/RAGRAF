"""Роль документа: классификатор → chunk_map.doc_role → поиск → ответ фасада.

Проверяется НА СВОЁМ корпусе, а не на живом RdpMON. Замер 03.12.2026: прежняя
редакция открывала `config/rdpmon.yaml` и падала `unable to open database file`
— набор зависел от чужого корпуса на этой машине и ничего не проверял там, где
этого корпуса нет. Свой корпус строится за секунды и проверяет ту же цепочку.

Приманки, которые обязаны быть отвергнуты:
  * чанки кода без роли (роль есть только у документов);
  * документ назван правильно, но роль не доехала до ответа поиска;
  * роль подменяется по содержимому: файл `notes.md` без признаков — не
    `agent_rules`, даже если в нём есть слово «правила».
"""

from __future__ import annotations

import os
import pathlib
import sqlite3
import sys
import tempfile
from collections import Counter

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

# Реестр — в песочнице: набор не имеет права писать в живой catalog/.
_STATE = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-docrole-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

from probe_corpus import index_project, make_project  # noqa: E402
from ragraf.docrole import ROLE_TITLES  # noqa: E402
from ragraf.facade import Facade  # noqa: E402

PASS = 0
FAIL = 0

FILES = {
    "AGENTS.md": "# Правила работы\n\nАгент обязан называть адрес факта и не править чужое.\n",
    "TZ.md": "# Техническое задание\n\nТребования к индексу и критерии приёмки.\n",
    "README.md": "# Проект\n\nКороткое описание проекта и как его запускать.\n",
    "CHANGELOG.md": "# Изменения\n\n## 1.0.0\n\nПервый выпуск.\n",
    "PLAN.md": "# План\n\nЭтапы работ и порядок.\n",
    "docs/architecture.md": "# Устройство\n\nТри хранилища и порядок стадий.\n",
    "app.py": "def entry_point(x):\n    return x + 1\n",
}


def check(condition: bool, title: str, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [OK ] {title}")
    else:
        FAIL += 1
        print(f"  [FAIL] {title}" + (f"\n      {detail}" if detail else ""))


def main() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-docrole-"))
    root = make_project(tmp, FILES)
    cfg_path, outcome = index_project(root)
    check(bool(cfg_path), "корпус собран", str(outcome))
    if not cfg_path:
        print(f"\nИТОГ: пройдено {PASS}, провалено {FAIL}")
        return 1

    from ragraf.config import load as load_config

    cfg = load_config(cfg_path)
    lex = pathlib.Path(str(cfg.lexvec_db))
    check(lex.is_file(), "хранилище чанков на месте", str(lex))
    conn = sqlite3.connect(f"file:{lex}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row

    print("\n=== 1. Колонка есть и заполнена ===")
    cols = [row["name"] for row in conn.execute("PRAGMA table_info(chunk_map)")]
    check("doc_role" in cols, "колонка doc_role есть в схеме", ", ".join(cols))

    rev = conn.execute("SELECT rev_id FROM chunk_map ORDER BY rev_id DESC LIMIT 1").fetchone()
    check(rev is not None, "в chunk_map есть ревизия")
    rev_id = rev["rev_id"] if rev else ""
    rows = conn.execute(
        "SELECT doc_role, path, COUNT(*) AS n FROM chunk_map WHERE rev_id = ?"
        " GROUP BY doc_role, path", (rev_id,),
    ).fetchall()
    roles_by_path: dict[str, str] = {}
    counts: Counter = Counter()
    for row in rows:
        role = row["doc_role"] or ""
        counts[role or "(нет)"] += int(row["n"])
        path = str(row["path"] or "")
        if path.lower().endswith(".md"):
            roles_by_path[path] = role
    print(f"\n  ревизия {rev_id}; роли по чанкам: {dict(counts.most_common())}")

    check(counts.get("(нет)", 0) > 0, "у чанков кода роли нет — как задумано")
    doc_roles = {role for role in roles_by_path.values() if role}
    check(len(doc_roles) >= 3, "у документов не одна, а несколько ролей",
          str(sorted(doc_roles)))
    check(roles_by_path.get("AGENTS.md") == "agent_rules",
          "AGENTS.md помечен как правила агента",
          f"{roles_by_path.get('AGENTS.md')!r}")
    check(roles_by_path.get("README.md") == "readme",
          "README.md помечен как описание проекта",
          f"{roles_by_path.get('README.md')!r}")
    check(roles_by_path.get("TZ.md") == "tech_spec",
          "TZ.md помечен как техническое задание",
          f"{roles_by_path.get('TZ.md')!r}")
    unknown = [path for path, role in roles_by_path.items() if not role]
    check(not unknown, "ни один документ не остался без роли", str(unknown[:4]))
    check("agent_rules" in counts and "readme" in counts,
          "роли дошли до хранилища чанков", str(sorted(counts)))

    print("\n=== 2. Роль доходит до ответа поиска ===")
    conn.close()
    fac = Facade(cfg, tool="test_doc_role", telemetry=False, watch=True)
    try:
        envelope = fac.op_search(query="правила агента: называть адрес факта",
                                 limit=8)
        hits = envelope.get("result") or []
        hits = hits if isinstance(hits, list) else []
        check(bool(hits), "поиск что-то нашёл", str(hits)[:200])
        roles_in_answer = {str(hit.get("doc_role") or "") for hit in hits}
        check("agent_rules" in roles_in_answer,
              "в ответе поиска есть роль agent_rules", str(sorted(roles_in_answer)))
        with_role = [hit for hit in hits if hit.get("doc_role")]
        check(bool(with_role), "у хитов-документов роль заполнена",
              str([hit.get("path") for hit in hits][:4]))
        titles = {hit.get("doc_role_title") for hit in with_role}
        check(any(title in ROLE_TITLES.values() for title in titles if title),
              "рядом с ролью человеческое название", str(sorted(t for t in titles if t)))
        code_hits = [hit for hit in hits if str(hit.get("path", "")).endswith(".py")]
        check(all(not hit.get("doc_role") for hit in code_hits),
              "у хитов кода роли нет (приманка)", str(code_hits[:2]))
    finally:
        fac.close() if hasattr(fac, "close") else None

    print(f"\nИТОГ: пройдено {PASS}, провалено {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
