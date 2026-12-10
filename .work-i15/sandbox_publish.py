"""Репетиция после исправлений: байты, родитель коммита, приманки.

Образец пишется БАЙТАМИ (LF), а не `write_text`: на Windows `write_text` с
переводом строк по умолчанию сам создаёт CRLF, и песочница проверяла бы порчу,
которую внесла сама. Один файл-приманка намеренно пишется с CRLF — он проверяет,
что публикация с `core.autocrlf=false` сохраняет байты как есть.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

SANDBOX = Path(tempfile.mkdtemp(prefix="ragraf-publish-sandbox-"))
ORIGIN = SANDBOX / "origin.git"
SEED = SANDBOX / "seed"
NEIGHBOUR = SANDBOX / "ВАЖНО-НЕ-ТРОГАТЬ"
BUILD = Path(tempfile.gettempdir()) / "i15-community-sample"


def run(args, cwd=None, check=True):
    proc = subprocess.run(args, cwd=None if cwd is None else str(cwd),
                          capture_output=True, text=True, encoding="utf-8")
    if check and proc.returncode != 0:
        raise RuntimeError(f"{' '.join(args)} → {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
    return proc


def digest(root: Path) -> dict[str, str]:
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in root.rglob("*") if path.is_file() and ".git" not in path.parts}


def main() -> int:
    if BUILD.exists():
        import shutil
        shutil.rmtree(BUILD)
    (BUILD / "src/ragraf").mkdir(parents=True)
    (BUILD / "README.md").write_bytes("# RAGRAF\n\nсборка-образец\n".encode("utf-8"))
    (BUILD / "src/ragraf/core.py").write_bytes(b"x = 1\n")
    (BUILD / "checksums.sha256").write_bytes(b"abc  README.md\n")
    # Приманка «байты не трогать»: файл с CRLF обязан остаться с CRLF.
    (BUILD / "docs/LF-PROBE.md").parent.mkdir(parents=True)
    (BUILD / "docs/LF-PROBE.md").write_bytes(b"line one\r\nline two\r\n")

    SEED.mkdir(parents=True)
    (SEED / "README.md").write_bytes(b"# staryj README\n")
    (SEED / "KEEP-ME-NOT.md").write_bytes(b"staroe soderzhimoe\n")
    (SEED / "docs/decoy").mkdir(parents=True)
    (SEED / "docs/decoy/old.md").write_bytes(b"primanka\n")
    (SEED / ".env.example").write_bytes(b"KEY=\n")
    NEIGHBOUR.mkdir(parents=True)
    (NEIGHBOUR / "важное.txt").write_bytes("сосед, трогать нельзя\n".encode("utf-8"))
    neighbour_hash = digest(NEIGHBOUR)

    run(["git", "init", "--bare", "-b", "main", str(ORIGIN)])
    run(["git", "init", "-b", "main"], SEED)
    run(["git", "add", "-A"], SEED)
    run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "seed"], SEED)
    run(["git", "remote", "add", "origin", str(ORIGIN)], SEED)
    run(["git", "push", "origin", "main"], SEED)
    seed_head = run(["git", "rev-parse", "HEAD"], SEED).stdout.strip()

    result = run([sys.executable, str(Path(__file__).with_name("publish.py")),
                  "--tree", str(BUILD), "--repo", str(ORIGIN), "--branch", "main",
                  "--message", "release: песочница"], check=False)
    print(result.stdout.strip())
    if result.returncode != 0:
        print("РЕПЕТИЦИЯ ПРОВАЛЕНА:", result.stderr.strip()[:500])
        return 1

    check = SANDBOX / "check"
    run(["git", "clone", str(ORIGIN), str(check)])
    actual = digest(check)
    expected = digest(BUILD)

    report = [("байты ветки равны сборке", actual == expected,
               f"{len(actual)} файлов, различий "
               f"{sorted(n for n in set(actual) & set(expected) if actual[n] != expected[n])}")]
    report.append(("приманка KEEP-ME-NOT.md исчезла", "KEEP-ME-NOT.md" not in actual, "—"))
    report.append(("приманка docs/decoy исчезла", "docs/decoy/old.md" not in actual, "—"))
    report.append(("файл с CRLF сохранён побайтово",
                   actual.get("docs/LF-PROBE.md") == expected.get("docs/LF-PROBE.md"), "—"))
    report.append(("соседний каталог цел", digest(NEIGHBOUR) == neighbour_hash,
                   f"{len(neighbour_hash)} файл"))
    signature = run(["git", "log", "-1", "--format=%an <%ae>"], check).stdout.strip()
    report.append(("подпись владельца", "Mikhail Deynekin" in signature, signature))
    parent = run(["git", "log", "-1", "--format=%P"], check).stdout.strip()
    report.append(("прежняя голова стала родителем (отправка быстрая)",
                   parent == seed_head, f"{parent[:12]} против {seed_head[:12]}"))

    for label, ok, detail in report:
        print(f"  [{'OK ' if ok else 'FAIL'}] {label} — {detail}")
    failed = [label for label, ok, _ in report if not ok]
    print(f"\nрепетиция: проверок {len(report)}, провалов {len(failed)}")
    if failed:
        print("ПРОВАЛЫ:", failed)
        return 1
    print(f"песочница: {SANDBOX}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
