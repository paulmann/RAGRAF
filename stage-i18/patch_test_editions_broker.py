# -*- coding: utf-8 -*-
"""test_editions: брокер тоже обязан отказывать в сборке без своего модуля.

Задание этапа И18 требует «проверить, что в сборке Community операции отказывают
с названной причиной». Проверка уже есть для sso/siem/attest/offline/quality —
брокер добавлен в тот же список, потому что он такая же закрытая часть поставки.
"""
from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(r"C:\AutoClaw\RAGRAF") / "tests" / "test_editions.py"

OLD = '''    removed = {"sso.py": "sso_login", "siem.py": "siem_test",
               "attest.py": "attest_bundle", "license_offline.py": "license_offline",
               "quality_loop.py": "quality_suite"}
'''
NEW = '''    removed = {"sso.py": "sso_login", "siem.py": "siem_test",
               "attest.py": "attest_bundle", "license_offline.py": "license_offline",
               "quality_loop.py": "quality_suite", "broker.py": "broker_issue"}
'''


def main() -> int:
    text = TARGET.read_text(encoding="utf-8", newline="")
    if '"broker.py": "broker_issue"' in text:
        print("правка уже есть")
        return 0
    if text.count(OLD) != 1:
        print(f"ОШИБКА: фрагмент встречается {text.count(OLD)} раз")
        return 2
    TARGET.write_text(text.replace(OLD, NEW, 1), encoding="utf-8", newline="")
    print("правка: broker.py в списке отсутствующих модулей")
    return 0


if __name__ == "__main__":
    sys.exit(main())
