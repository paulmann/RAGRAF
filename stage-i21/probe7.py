# -*- coding: utf-8 -*-
"""Что лежит в опубликованном дереве: есть ли assets/ и как выглядит README.de.md."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

REPO = "paulmann/RAGRAF"


def get(url: str) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": "ragraf-check"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


for path in ["", "assets", "assets/social-preview.png", "README.de.md"]:
    code, body = get(f"https://api.github.com/repos/{REPO}/contents/{path}")
    print(f"contents/{path or '<root>'}: код {code}, байт {len(body)}")
    if code == 200 and path == "":
        names = [item["name"] for item in json.loads(body)]
        print("   корень публикации:", ", ".join(sorted(names)))
    if code == 200 and path == "assets":
        names = [item["name"] for item in json.loads(body)]
        print("   assets/:", ", ".join(sorted(names)))

code, body = get(f"https://raw.githubusercontent.com/{REPO}/main/README.de.md")
print(f"raw README.de.md: код {code}")
if code == 200:
    lines = body.decode("utf-8").splitlines()
    for index, line in enumerate(lines[:14], 1):
        if "social-preview" in line or "assets/" in line:
            print(f"   строка {index}: {line[:120]}")
