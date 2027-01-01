"""Свойство блока 27: публикация без архива не трогает публикацию.

Измерено 24.11.2026 на выпуске 0.13.19: `--publish` без `--archive` сделал коммит `83b6e75`,
поставил и запушил тег `v0.13.19`, и только потом выяснилось, что выкладывать нечего —
выгрузка релиза молча пропускалась. Наружу ушёл тег без релиза.

Проверка идёт на песочнице: git-репозиторий «клон публикации» и каталог «сборки». Инструмент
обязан отказать ДО первого шага, который меняет состояние, назвать причину и вернуть код 2
(окружение), оставив голову и теги как были.
"""
from __future__ import annotations

import importlib.util
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

TOOL = pathlib.Path(__file__).resolve().parent.parent / "tools/release/publish_release.py"
passed = 0
failed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"  [OK ] {name}")
    else:
        failed += 1
        print(f"  [FAIL] {name}" + (f"\n      {detail}" if detail else ""))


def git(repo: pathlib.Path, *args: str) -> str:
    env = dict(os.environ)
    env["GIT_AUTHOR_NAME"] = env["GIT_COMMITTER_NAME"] = "Тест"
    env["GIT_AUTHOR_EMAIL"] = env["GIT_COMMITTER_EMAIL"] = "test@example.invalid"
    result = subprocess.run(["git", "-C", str(repo), *args],
                            capture_output=True, text=True, env=env, check=False)
    if result.returncode != 0:
        raise RuntimeError((result.stdout + result.stderr).strip()[:300])
    return result.stdout.strip()


def publish(tree: pathlib.Path, clone: pathlib.Path, *extra: str) -> tuple[int, str]:
    command = [sys.executable, str(TOOL), "--publish", "--tree", str(tree),
               "--clone", str(clone), "--version", "0.13.20", *extra]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    return result.returncode, (result.stdout + result.stderr).strip()


def main() -> int:
    sandbox = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-archive-guard-"))
    try:
        clone = sandbox / "clone"
        clone.mkdir()
        git(clone, "init", "-b", "main")
        (clone / "src.txt").write_text("публикация\n", encoding="utf-8")
        git(clone, "add", "-A")
        git(clone, "commit", "-m", "base")
        head_before = git(clone, "rev-parse", "HEAD")
        tags_before = git(clone, "tag", "--list")

        tree = sandbox / "tree"
        tree.mkdir()
        (tree / "src.txt").write_text("публикация\n", encoding="utf-8")
        (tree / "new.txt").write_text("новый файл\n", encoding="utf-8")

        code, output = publish(tree, clone)
        check("без --archive — отказ окружения (код 2)", code == 2, f"код {code}: {output[-200:]}")
        check("отказ называет причину", "без --archive" in output, output[-200:])
        check("голова клона не сдвинулась", git(clone, "rev-parse", "HEAD") == head_before)
        check("файл сборки в клон не скопирован", not (clone / "new.txt").exists())
        check("тегов не появилось", git(clone, "tag", "--list") == tags_before)

        # Архив задан, но его нет: тот же отказ до первого шага.
        code, output = publish(tree, clone, "--archive", str(sandbox / "нет-такого.zip"))
        check("несуществующий архив — отказ окружения", code == 2, f"код {code}: {output[-200:]}")
        check("причина названа: архива нет", "архива нет" in output, output[-200:])
        check("голова всё ещё та же", git(clone, "rev-parse", "HEAD") == head_before)

        # Заметок нет: отказ окружения ДО мутации (аудит 0.42.0, п. E).
        any_archive = sandbox / "dummy.zip"
        any_archive.write_bytes(b"PK\x05\x06" + b"\x00" * 18)
        code, output = publish(tree, clone, "--archive", str(any_archive))
        check("без заметок — отказ окружения (код 2)", code == 2,
              f"код {code}: {output[-200:]}")
        check("причина названа: без --notes-file",
              "без --notes-file" in output or "файла заметок нет" in output,
              output[-200:])
        check("голова клона не сдвинулась (заметки)", git(clone, "rev-parse", "HEAD") == head_before)
        check("файл сборки в клон не скопирован (заметки)", not (clone / "new.txt").exists())
        check("тегов не появилось (заметки)", git(clone, "tag", "--list") == tags_before)

        # Несуществующий файл заметок — тот же отказ до мутации.
        code, output = publish(tree, clone, "--archive", str(any_archive),
                               "--notes-file", str(sandbox / "нет-заметок.md"))
        check("несуществующий --notes-file — отказ окружения", code == 2,
              f"код {code}: {output[-200:]}")
        check("причина названа: файла заметок нет", "файла заметок нет" in output, output[-200:])
        check("голова всё ещё та же (нет заметок)", git(clone, "rev-parse", "HEAD") == head_before)

        # Заголовок релиза: явный --title, первая строка заметок, значение по умолчанию.
        spec = importlib.util.spec_from_file_location("publish_release_for_test", TOOL)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        notes = sandbox / "notes.md"
        notes.write_text("\n\nRAGRAF 0.42.0 — суть выпуска\n\nподробности\n", encoding="utf-8")
        check("заголовок из первой непустой строки заметок",
              module.release_title("0.42.0", notes) == "RAGRAF 0.42.0 — суть выпуска")
        check("явный --title перекрывает заметки",
              module.release_title("0.42.0", notes, "RAGRAF 0.42.0 — явный") == "RAGRAF 0.42.0 — явный")
        check("без заметок — заголовок по умолчанию",
              module.release_title("0.42.0", sandbox / "нет-файла.md") == "RAGRAF 0.42.0")

        # A6: rewrite_sources переписывает и суть коммита из головы клона.
        head_before_sources = git(clone, "rev-parse", "HEAD")
        (clone / "marker.txt").write_text("суть\n", encoding="utf-8")
        git(clone, "add", "-A")
        git(clone, "commit", "-m", "release: 0.42.0 — суть головы для таблицы")
        new_head = git(clone, "rev-parse", "HEAD")
        sources_root = sandbox / "sources-root"
        doc = sources_root / "docs/03_implementation/RELEASE-SOURCES.md"
        doc.parent.mkdir(parents=True)
        old_head = "3d27cd0" + "0" * 33
        doc.write_text(
            "# Источники\n\n**Публичный `main` на момент сверки:** `" + old_head + "`\n"
            "(2026-12-31, «release: 0.13.11 — чужая суть коммита»),\n"
            "репозиторий https://github.com/paulmann/RAGRAF\n\n"
            "| файл | источник |\n|---|---|\n| a | b |\n",
            encoding="utf-8", newline="\n")
        module.rewrite_sources(sources_root, new_head, "2027-01-01", clone=clone)
        text = doc.read_text(encoding="utf-8")
        check("шапка называет новую голову", new_head in text and old_head not in text)
        check("шапка называет новую дату", "2027-01-01" in text and "2026-12-31" not in text)
        check("шапка цитирует суть головы, а не чужую",
              "суть головы для таблицы" in text and "чужая суть коммита" not in text, text[:300])
        check("разметка таблицы после подстановки цела",
              "| файл | источник |\n|---|---|\n| a | b |" in text)
        check("голова сдвинулась только песочным коммитом",
              head_before_sources != new_head)
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)

    print(f"ИТОГ: пройдено {passed}, провалено {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
