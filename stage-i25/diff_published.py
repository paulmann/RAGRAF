# -*- coding: utf-8 -*-
"""Что в сборке отличается от публичного main (до публикации этапа И25).

Смысл замера: публикация отправляет ВСЮ сборку, поэтому чужие правки, сделанные
в живом дереве другим процессом, ушли бы вместе с этапом. Их надо назвать до
коммита, а не обнаружить после.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path


def files_of(root: Path) -> dict[str, str]:
    out = {}
    for path in root.rglob("*"):
        if path.is_file() and ".git" not in path.relative_to(root).parts:
            out[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def main() -> int:
    build = Path(sys.argv[1])
    pub = Path(sys.argv[2])
    b = files_of(build)
    p = files_of(pub)
    added = sorted(set(b) - set(p))
    removed = sorted(set(p) - set(b))
    changed = sorted(k for k in set(b) & set(p) if b[k] != p[k])
    print(f"сборка {len(b)} файлов, публичный main {len(p)} файлов")
    print(f"появляется {len(added)}, исчезает {len(removed)}, изменено {len(changed)}")
    for name in added:
        print(f"  + {name}")
    for name in removed:
        print(f"  - {name}")
    for name in changed:
        print(f"  ~ {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
