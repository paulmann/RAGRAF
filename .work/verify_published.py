# -*- coding: utf-8 -*-
"""Проверка живьём: что лежит в GitHub у Enterprise и Community после отправки."""
import base64
import json
import subprocess


def api(path: str) -> dict:
    out = subprocess.run(["gh", "api", path], capture_output=True, text=True, encoding="utf-8")
    if out.returncode != 0:
        return {"error": (out.stderr or "").strip()[:120]}
    return json.loads(out.stdout)


for repo in ("paulmann/ragraf-enterprise", "paulmann/RAGRAF"):
    info = api(f"repos/{repo}/contents/src/ragraf/__init__.py")
    version = ""
    if "content" in info:
        body = base64.b64decode(info["content"]).decode("utf-8")
        for line in body.splitlines():
            if line.startswith("__version__"):
                version = line.strip()
    commit = api(f"repos/{repo}/commits/main")
    sums = api(f"repos/{repo}/contents/checksums.sha256")
    print(f"{repo}:")
    print("   версия:", version or info.get("error", "?"))
    print("   HEAD:", commit.get("sha", "?")[:7], "|",
          (commit.get("commit", {}).get("message", "") or "").splitlines()[0][:60])
    print("   checksums.sha256:", sums.get("size"), "байт")
