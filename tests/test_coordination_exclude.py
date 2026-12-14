"""Тест C0: .blocked не двигает corpus_hash и не попадает в индекс.

Запуск самостоятельный: `python tests/test_coordination_exclude.py`.
Свойства проверяются вызовом, а не сборщиком pytest: наборы в этом проекте —
скрипты с одним вердиктом (tests/README).
"""

import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import config  # noqa: E402
from ragraf import util  # noqa: E402

WANT = "**/.blocked/**"


def check_matches(path: str, expected: str | None) -> int:
    got = util.matches_any(path, config.DEFAULT_EXCLUDES)
    if got != expected:
        print(f"  [FAIL] matches_any({path!r}): ожидалось {expected!r}, получено {got!r}")
        return 1
    print(f"  [OK ] matches_any({path!r}) = {got!r}")
    return 0


def check_prune(path: str, expected: str | None) -> int:
    got = util.prune_dir(path, config.DEFAULT_EXCLUDES)
    if got != expected:
        print(f"  [FAIL] prune_dir({path!r}): ожидалось {expected!r}, получено {got!r}")
        return 1
    print(f"  [OK ] prune_dir({path!r}) = {got!r}")
    return 0


def main() -> int:
    print("=" * 78)
    print(".blocked в исключениях по умолчанию")
    print("=" * 78)
    failed = 0
    # Заявки внутри каталога — файлы: сопоставление шаблоном.
    failed += check_matches(".blocked/claims/x.md", WANT)
    failed += check_matches("src/.blocked/claims/x.md", WANT)
    # Сам каталог — обрезка дерева.
    failed += check_prune(".blocked", WANT)
    failed += check_prune("src/.blocked", WANT)
    # Похожее имя не исключается: иначе выпадет рабочий код.
    failed += check_matches(".blockedx/claims/x.md", None)
    total = 5
    print("=" * 78)
    print(f"ИТОГ: проверок {total}: пройдено {total - failed}, провалено {failed}")
    print("=" * 78)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
