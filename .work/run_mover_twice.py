# -*- coding: utf-8 -*-
"""Прогнать чекер и перенос адресов дважды (после переноса номера строк документа
сдвигаются, и список провалов надо пересчитать)."""
import json
import pathlib
import subprocess
import sys

for attempt in (1, 2):
    result = subprocess.run([sys.executable, "tools/check_line_refs.py", "--json"],
                            capture_output=True, text=True, encoding="utf-8")
    out = pathlib.Path(f".work/after_x10_{attempt}.json")
    out.write_text(result.stdout, encoding="utf-8")
    data = json.loads(result.stdout)
    print(f"проход {attempt}: провалов {data['failed']}, пар {data['pairs_failed']}")
    pathlib.Path(".work/after_x10.json").write_text(result.stdout, encoding="utf-8")
    subprocess.run([sys.executable, ".work/move_refs_x10.py"], check=False)
