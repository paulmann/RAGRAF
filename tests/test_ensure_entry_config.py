"""Битая запись реестра (config = каталог): ensure не падает ConfigError.

Замер 23.12.2026 (прогон B MD.Viewer.Windows, COMPARE.md D01): `ensure <каталог>`
дважды дал `ConfigError: … каталог, а не файл конфигурации` — `ensure` грузил
`load_config(entry.config)`, а в записи реестра лежал каталог (корень
проекта) вместо YAML. Карточка ensure-dir-config-error.

Проверяется:
  1. новый каталог: ensure создаёт конфиг и корпус, в реестре путь YAML;
  2. битая запись (config = каталог) при существующем YAML: ensure называет
     починку примечанием, возвращает актуальный статус, запись снова с YAML,
     ConfigError наружу не выходит;
  3. битая запись без подходящего YAML: status=error, причина называет
     «битая» и «каталог, а не файл конфигурации», исключения нет;
  4. корневая приманка: catalog.register с каталогом или пустой строкой не
     кладёт каталог в config;
  5. CLI: `ragraf.py -p <каталог> register` записывает в реестр YAML, не каталог.

Набор изолирован: временный реестр и конфигурации, живое состояние не трогается.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-entrycfg-"))
STATE = TMP / "state"
CFG_DIR = STATE / "config"
CFG_DIR.mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_CATALOG_DIR"] = str(STATE)
os.environ["RAGRAF_CONFIG_DIR"] = str(CFG_DIR)

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import ensure as ensure_mod  # noqa: E402
from ragraf.catalog import Catalog, Entry  # noqa: E402
from ragraf.config import load as load_config  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label}" + (f" — {detail}" if detail else ""))


def make_project(name: str, marker: str) -> pathlib.Path:
    root = TMP / name
    root.mkdir(parents=True, exist_ok=True)
    (root / ".gitignore").write_text(".work/\n", encoding="utf-8")
    for suffix in (marker, f"{marker}_two", f"{marker}_three"):
        (root / f"{suffix}.py").write_text(
            f"def {suffix}_probe(x):\n    return x + 1\n", encoding="utf-8")
    return root


try:
    print("=== 1. Новый каталог: корпус создан, в реестре YAML ===")
    proj = make_project("entry_proj_a", "alpha")
    out = ensure_mod.ensure(proj, create=True, index=True)
    check(out.status in ("created", "reindexed"),
          "новый каталог → created/reindexed", f"{out.status}: {out.reason}")
    check(bool(out.config) and pathlib.Path(out.config).is_file(),
          "config — файл YAML", out.config)
    cat = Catalog()
    category = cat.category_for_root(proj)
    check(bool(category), "корпус найден в реестре по корню", str(category))
    entry = cat.get(category) if category else None
    check(entry is not None and pathlib.Path(entry.config).is_file(),
          "в реестре после создание — файл YAML", str(entry.config if entry else ""))

    print()
    print("=== 2. Битая запись (config = каталог), YAML есть: починка ===")
    assert entry is not None
    good_yaml = str(out.config)
    entry.config = str(proj)  # каталог, а не YAML — как в прогоне B
    cat.put(entry)
    broken = Catalog().get(category)
    check(pathlib.Path(broken.config).is_dir(), "приманка: в реестре каталог",
          broken.config)
    again = ensure_mod.ensure(proj, create=False, index=True)
    check(again.status != "error", "битая запись не даёт error/ConfigError",
          f"{again.status}: {again.reason}")
    check(again.status == "actual", "после починки корпус актуален", again.status)
    check(any("запись реестра починена" in n for n in again.notes),
          "примечание называет починку", "; ".join(again.notes)[:200])
    check(pathlib.Path(again.config).is_file(),
          "outcome.config — файл YAML", again.config)
    fixed = Catalog().get(category)
    check(fixed is not None and pathlib.Path(fixed.config).is_file(),
          "в реестре после ensure снова YAML", str(fixed.config if fixed else ""))
    check(str(fixed.config) == good_yaml or
          pathlib.Path(fixed.config).resolve() == pathlib.Path(good_yaml).resolve(),
          "починенный путь совпадает с созданным YAML",
          f"{fixed.config} != {good_yaml}")

    print()
    print("=== 3. Битая запись без подходящего YAML: error с причиной ===")
    orphan = make_project("entry_proj_orphan", "omega")
    cat2 = Catalog()
    cat2.put(Entry.from_dict({
        "category": "entry_orphan", "root": str(orphan).replace("\\", "/"),
        "config": str(orphan).replace("\\", "/"),
    }))
    miss = ensure_mod.ensure(orphan, create=False, index=False)
    check(miss.status == "error", "нет YAML → status=error", miss.status)
    check("битая" in miss.reason, "причина говорит «битая»", miss.reason[:200])
    check("каталог, а не файл конфигурации" in miss.reason,
          "причина называет каталог", miss.reason[:200])
    check("register" in miss.reason, "причина подсказывает register",
          miss.reason[-120:])

    print()
    print("=== 4. Корневая приманка: catalog.register не пишет каталог ===")
    cfg = load_config(good_yaml)
    entry_dir = Catalog().register("entry_reg_dir", cfg, proj)
    check(entry_dir.config == "",
          "register(каталог) не кладёт каталог в config", entry_dir.config)
    entry_empty = Catalog().register("entry_reg_empty", cfg, "")
    check(entry_empty.config == "",
          "register(пусто) не кладёт cwd в config", entry_empty.config)
    entry_file = Catalog().register("entry_reg_file", cfg, good_yaml)
    check(pathlib.Path(entry_file.config).is_file(),
          "register(YAML) кладёт файл", entry_file.config)

    print()
    print("=== 5. CLI: register -p <каталог> пишет YAML ===")
    cli = REPO / "tools" / "ragraf.py"
    env = dict(os.environ)
    env["RAGRAF_CATALOG_DIR"] = str(STATE)
    env["RAGRAF_CONFIG_DIR"] = str(CFG_DIR)
    proc = subprocess.run(
        [sys.executable, str(cli), "-p", str(proj), "register",
         "--category", "entry_cli_dir"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=180, cwd=str(REPO), env=env)
    check(proc.returncode == 0, "CLI register завершился кодом 0",
          f"{proc.returncode}: {proc.stderr[-300:]}")
    cli_entry = Catalog().get("entry_cli_dir")
    check(cli_entry is not None and pathlib.Path(cli_entry.config).is_file(),
          "CLI register записал в реестр YAML, не каталог",
          str(cli_entry.config if cli_entry else "нет записи"))
    check(cli_entry is not None and
          pathlib.Path(cli_entry.config).resolve() == pathlib.Path(good_yaml).resolve(),
          "CLI register: путь = фактически загруженный YAML",
          str(cli_entry.config if cli_entry else ""))
finally:
    saved = {k: os.environ.get(k) for k in
             ("RAGRAF_CATALOG_DIR", "RAGRAF_CONFIG_DIR")}
    for k in saved:
        os.environ.pop(k, None)
    shutil.rmtree(TMP, ignore_errors=True)
    for k, v in saved.items():
        if v is not None:
            os.environ[k] = v

print()
print(f"итог: пройдено {PASS}, провалено {FAIL}")
raise SystemExit(0 if FAIL == 0 else 1)
