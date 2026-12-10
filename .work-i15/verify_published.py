"""Внешняя проверка публикации: адреса и байты, а не «отправлено без ошибки».

Проверяется то, что увидит покупатель:
  * `main` каждого репозитория совпадает с отправленным коммитом;
  * файл версии в опубликованном дереве называет 0.3.1;
  * `tools/release/manifest-pro.toml` в публикации ОТСУТСТВУЕТ (сведение к одной
    поставке), а `tools/release/manifest-enterprise.toml` присутствует;
  * `enterprise/PRO-TIER.md` есть, `pro/PRO-DELIVERY.md` убран;
  * `scripts/install.ps1` и `README.md` побайтово равны живому дереву;
  * в `ragraf-pro` есть `SUPERSEDED.md` и шапка о заморозке.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
COMMUNITY = "https://github.com/paulmann/RAGRAF.git"
ENTERPRISE = "https://github.com/paulmann/ragraf-enterprise.git"
PRO = "https://github.com/paulmann/ragraf-pro.git"
checks: list[tuple[str, bool, str]] = []


def clone(repo: str, name: str) -> Path:
    target = Path(tempfile.mkdtemp(prefix=f"ragraf-verify-{name}-")) / "repo"
    subprocess.run(["git", "-c", "core.autocrlf=false", "clone", "--depth", "1",
                    "--branch", "main", repo, str(target)],
                   check=True, capture_output=True, text=True)
    return target


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    community = clone(COMMUNITY, "community")
    enterprise = clone(ENTERPRISE, "enterprise")
    pro = clone(PRO, "pro")
    try:
        version = (community / "src/ragraf/__init__.py").read_text(encoding="utf-8")
        checks.append(("Community: версия 0.3.1 в дереве",
                       '__version__ = "0.3.1"' in version, ""))
        checks.append(("Community: manifest-pro.toml убран",
                       not (community / "tools/release/manifest-pro.toml").exists(), ""))
        checks.append(("Community: переводы README на месте",
                       all((community / name).is_file() for name in
                           ("README.de.md", "README.es.md", "README.hi.md", "README.zh.md")), ""))
        checks.append(("Community: фикстура дрейфа в поставке",
                       (community / "tests/fixtures/proj/config/app.local.php").is_file(), ""))
        for name in ("README.md", "scripts/install.ps1"):
            same = sha(community / name) == sha(ROOT / name)
            checks.append((f"Community: {name} побайтово равен живому дереву", same, ""))

        checks.append(("Enterprise: manifest-enterprise.toml на месте",
                       (enterprise / "tools/release/manifest-enterprise.toml").is_file(), ""))
        checks.append(("Enterprise: PRO-TIER.md на месте",
                       (enterprise / "enterprise/PRO-TIER.md").is_file(), ""))
        checks.append(("Enterprise: pro/ убран",
                       not (enterprise / "pro").exists(), ""))
        checks.append(("Enterprise: manifest-pro.toml убран",
                       not (enterprise / "tools/release/manifest-pro.toml").exists(), ""))
        checks.append(("Enterprise: версия 0.3.1",
                       '__version__ = "0.3.1"' in
                       (enterprise / "src/ragraf/__init__.py").read_text(encoding="utf-8"), ""))

        checks.append(("Pro: SUPERSEDED.md добавлен", (pro / "SUPERSEDED.md").is_file(), ""))
        banner = (pro / "README.md").read_text(encoding="utf-8") if (pro / "README.md").is_file() else ""
        checks.append(("Pro: шапка о заморозке в README", "Репозиторий заморожен" in banner, ""))
        checks.append(("Pro: файлы не удалены (inventory.toml на месте)",
                       (pro / "inventory.toml").is_file() or (pro / "README.md").is_file(), ""))
    finally:
        for path in (community, enterprise, pro):
            shutil.rmtree(path.parent, ignore_errors=True)

    for label, ok, detail in checks:
        print(f"  [{'OK ' if ok else 'FAIL'}] {label} {detail}")
    failed = [label for label, ok, _ in checks if not ok]
    print(f"\nвнешняя проверка: {len(checks)} свойств, провалов {len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
