"""W2: служебные каталоги замера не попадают в корпус.

ЗАМЕР 30.11.2026 (корпус CONBAT): 211 путей из 889 (23,7 %) были копиями —
`_ab/**` 211, `probe-all` 76, `pack-all` 85. Каждая запись в `_ab` двигала
сумму корпуса, и сторож пересобирал индекс НА ЗАМЕРЕ: 1 472 → 1 499 файлов,
rev-0003 → rev-0012.

Свойства, которые здесь держатся:
  * `_ab` и `_ab-<метка>` — в базовом списке исключений;
  * `init` сам пишет в конфиг `_work`, `BASE`, `.work` с причиной;
  * соседние имена (`_abc`, `work`) НЕ исключаются: шаблон не должен ловить
    рабочий каталог по похожему имени;
  * `ensure` называет долю путей с повторяющимся именем файла.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

_STATE = Path(tempfile.mkdtemp(prefix="ragraf-w2-state-"))
os.environ["RAGRAF_CATALOG_DIR"] = str(_STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(_STATE / "config")
(_STATE / "config").mkdir(parents=True, exist_ok=True)

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests" / "fixtures"))

from probe_corpus import counter, finish, make_project  # noqa: E402

CODE = "def f_{tag}():\n    return {n}\n"


def main() -> int:
    state, check = counter()
    tmp = Path(tempfile.mkdtemp(prefix="ragraf_w2_"))
    try:
        print("=== 1. Базовый список исключений ===")
        from ragraf import config as config_mod
        from ragraf import util

        patterns = config_mod.DEFAULT_EXCLUDES
        check("**/_ab/**" in patterns, "шаблон **/_ab/** в базовом списке")
        check("**/_ab-*/**" in patterns, "шаблон **/_ab-*/** в базовом списке")
        for probe, expected in (("_ab", True), ("_ab-run-1", True),
                                ("Source/_ab-pack-2", True),
                                ("_abc", False), ("work", False), ("src", False)):
            matched = util.matches_any(probe + "/x.py", ["**/_ab/**", "**/_ab-*/**"])
            check(bool(matched) is expected, f"каталог {probe!r}: исключён={expected}",
                  str(matched))

        print("\n=== 2. init пишет служебные каталоги в конфиг с причиной ===")
        files = {
            "src/a.py": CODE.format(tag="a", n=1),
            "src/b.py": CODE.format(tag="b", n=2),
            "src/c.py": CODE.format(tag="c", n=3),
            "_ab/run/report.py": CODE.format(tag="r", n=9),
            "_work/exp/probe.py": CODE.format(tag="p", n=9),
            "BASE/before.py": CODE.format(tag="q", n=9),
            ".work/scratch.py": CODE.format(tag="s", n=9),
            "work/real.py": CODE.format(tag="w", n=9),
        }
        root = make_project(tmp, files)
        from ragraf import init_corpus

        config_path, _scan = init_corpus.create_config(root, project="w2probe")
        text = Path(config_path).read_text(encoding="utf-8")
        for token in ("**/_ab/**", "**/_work/**", "**/BASE/**", "**/.work/**"):
            check(token in text, f"конфиг называет {token}",
                  "шаблона нет в конфиге")
        check("служебные каталоги замера" in text,
              "рядом со шаблонами стоит причина")

        print("\n=== 3. Скан корпуса: служебное отсечено, рабочее осталось ===")
        cfg = config_mod.load(config_path)
        from ragraf import corpus as corpus_mod

        scanned = corpus_mod.scan(cfg, digest=False)
        paths = sorted(f.path for f in scanned.files)
        check(not any(p.startswith("_ab/") for p in paths), "путей _ab/** нет",
              str(paths))
        check(not any(p.startswith("_work/") for p in paths), "путей _work/** нет")
        check(not any(p.startswith("BASE/") for p in paths), "путей BASE/** нет")
        check(not any(p.startswith(".work/") for p in paths), "путей .work/** нет")
        check(any(p.startswith("src/") for p in paths), "рабочие файлы src/ в корпусе",
              str(paths))
        # `work` (без точки и без подчёркивания) — не служебное имя: шаблон
        # `**/.work/**` относится к скрытому каталогу, а не к любому `work`.
        check("work/real.py" in paths, "каталог work/ не исключён по похожему имени",
              str(paths))

        print("\n=== 4. Доля путей с повторяющимся именем названа ===")
        share = scanned.repeated_name_share()
        check(share.get("files") == len(paths), "доля считается по тому же набору",
              f"{share.get('files')} != {len(paths)}")
        check("share" in share and 0.0 <= share["share"] <= 1.0,
              "доля в диапазоне 0..1", str(share))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(_STATE, ignore_errors=True)
    return finish(state)


if __name__ == "__main__":
    raise SystemExit(main())
