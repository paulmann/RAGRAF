"""Включить `test_storage_policy.py` в группу `core` раннера проверок."""

from __future__ import annotations

import pathlib
import sys

PATH = pathlib.Path(r"C:\AutoClaw\RAGRAF\tools\check_all.py")

ANCHOR = '''    "test_state_isolation.py",
]
'''

NEW = '''    "test_state_isolation.py",
    # Этап 9: политика хранения. Набор герметичен (песочный корпус в %TEMP%,
    # векторы выключены, 27 с), поэтому идёт в ядро: удаление данных — это
    # то, что нельзя проверять «когда-нибудь потом».
    "test_storage_policy.py",
]
'''


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    if "test_storage_policy.py" in text:
        print("check_all.py: уже включено")
        return 0
    if text.count(ANCHOR) != 1:
        print(f"СТОП: якорь найден {text.count(ANCHOR)} раз, ожидался 1")
        return 1
    PATH.write_text(text.replace(ANCHOR, NEW, 1), encoding="utf-8", newline="\n")
    print("check_all.py: test_storage_policy.py добавлен в core")
    return 0


if __name__ == "__main__":
    sys.exit(main())
