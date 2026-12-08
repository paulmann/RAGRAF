# -*- coding: utf-8 -*-
"""Модель навыка: манифест, лимиты, границы и детерминизм (этап «навыки поверх MCP»).

Зачем набор. Навык стал единицей обмена: он уезжает в `skills/list` с хэшами
каждого файла, в бандл и в чужой харнесс. Ошибка здесь не «неудобство» — она
отдаёт клиенту неполный манифест (и его согласие привязывается не к тому
набору), пропускает путь за пределы навыка или молча теряет файл. Всё это не
видно чтением кода, поэтому проверяется подсадками на песочнице.

Набор герметичен: временный каталог создаётся рядом с деревом (в `.ragraf/tmp`,
который самоисключён из корпуса), живые навыки не меняются.
"""

from __future__ import annotations

import hashlib
import os
import pathlib
import shutil
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import skillpack as sp  # noqa: E402

PASS = 0
FAIL = 0


def check(condition: bool, title: str, detail: str = "") -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [OK ] {title}")
    else:
        FAIL += 1
        print(f"  [FAIL] {title}" + (f"\n      {detail}" if detail else ""))


def sandbox() -> pathlib.Path:
    try:
        return pathlib.Path(tempfile.mkdtemp(prefix="ragraf-skillpack-"))
    except OSError:
        base = REPO / ".ragraf" / "tmp" / "tests"
        base.mkdir(parents=True, exist_ok=True)
        return pathlib.Path(tempfile.mkdtemp(prefix="ragraf-skillpack-", dir=base))


def make_skill(root: pathlib.Path, name: str, *, description: str | None = "test skill",
               frontmatter_name: str | None = None, body: str = "Do the thing.\n",
               extra: dict[str, str] | None = None) -> pathlib.Path:
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    lines = []
    if description is not None:
        lines.append(f"name: {frontmatter_name or name}")
        lines.append(f"description: {description}")
    head = "---\n" + "\n".join(lines) + "\n---\n" if lines else ""
    (folder / "SKILL.md").write_text(head + body, encoding="utf-8")
    for rel, text in (extra or {}).items():
        target = folder / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return folder


def main() -> int:
    root = sandbox()
    try:
        print("1. Frontmatter: разбор, отказы и причины")
        folder = make_skill(root, "alpha", description="Alpha skill",
                            extra={"reference/guide.md": "# Guide\n"})
        skill = sp.scan_skill(folder)
        check(skill.publishable, "годный навык публикуем", str(skill.warnings))
        check(skill.description == "Alpha skill", "описание взято из frontmatter",
              skill.description)
        check(skill.frontmatter.get("name") == "alpha", "frontmatter сохранён дословно")
        check([f.path for f in skill.files] == ["SKILL.md", "reference/guide.md"],
              "манифест: тело и справка, порядок по пути",
              str([f.path for f in skill.files]))

        bad = root / "nofront"
        bad.mkdir()
        (bad / "SKILL.md").write_text("# just markdown\n", encoding="utf-8")
        broken = sp.scan_skill(bad)
        check(not broken.publishable and broken.reason == "frontmatter_missing",
              "без frontmatter — не публикуем, причина названа", broken.reason)

        unterminated = root / "unterminated"
        unterminated.mkdir()
        (unterminated / "SKILL.md").write_text("---\nname: x\n", encoding="utf-8")
        broken = sp.scan_skill(unterminated)
        check(not broken.publishable and broken.reason == "frontmatter_unterminated",
              "незакрытый frontmatter — причина", broken.reason)

        invalid = root / "invalidyaml"
        invalid.mkdir()
        (invalid / "SKILL.md").write_text("---\nname: [a\n---\nbody\n", encoding="utf-8")
        broken = sp.scan_skill(invalid)
        check(not broken.publishable and broken.reason == "frontmatter_invalid",
              "неразбираемый YAML — причина", broken.reason)

        print("2. Имя навыка: правила Agent Skills и совпадение с каталогом")
        good = ["a", "ragraf-core", "skill-1", "a1"]
        bad_names = ["", "A", "a_b", "-a", "a-", "a--b", "a" * 65, "имя"]
        check(all(sp.name_problem(n) == "" for n in good),
              "годные имена принимаются", str([sp.name_problem(n) for n in good]))
        check(all(sp.name_problem(n) != "" for n in bad_names),
              "негодные имена отвергаются",
              str([(n, sp.name_problem(n)) for n in bad_names]))

        mismatch = make_skill(root, "beta", frontmatter_name="Beta Display")
        scan = sp.scan_skill(mismatch)
        check(not scan.publishable and scan.reason == "name_mismatch",
              "каталог и frontmatter расходятся — не публикуем", scan.reason)

        unnamed = make_skill(root, "nodesc", description=None)
        scan = sp.scan_skill(unnamed)
        check(not scan.publishable and scan.reason in ("no_description",
                                                       "frontmatter_missing"),
              "без описания — не публикуем", scan.reason)

        print("3. Служебные файлы и симлинки")
        service = make_skill(root, "gamma", extra={
            "VARIANTS.json": '{"variants": ["C:/work/project/secret-path"]}',
            "reference/repair.md.bak-20260101": "old",
            "reference/repair.md": "# repair\n",
        })
        scan = sp.scan_skill(service)
        paths = [f.path for f in scan.files]
        check("VARIANTS.json" not in paths, "учёт копий не уезжает наружу", str(paths))
        check("reference/repair.md.bak-20260101" not in paths,
              "резервная копия не уезжает", str(paths))
        codes = [w["code"] for w in scan.warnings]
        check(codes.count("excluded_by_rule") == 2,
              "исключение названо, а не применено молча", str(codes))

        link = root / "delta"
        (link).mkdir()
        (link / "SKILL.md").write_text(
            "---\nname: delta\ndescription: Delta\n---\nbody\n", encoding="utf-8")
        target = root / "outside.md"
        target.write_text("outside", encoding="utf-8")
        linked = False
        try:
            os.symlink(target, link / "leak.md")
            linked = True
        except (OSError, NotImplementedError):
            pass
        scan = sp.scan_skill(link)
        if linked:
            check(all(f.path != "leak.md" for f in scan.files),
                  "симлинк не попал в манифест", str([f.path for f in scan.files]))
            check(any(w["code"] == "symlink_skipped" for w in scan.warnings),
                  "пропуск симлинка назван", str(scan.warnings))
        else:
            check(True, "симлинки в этой среде не создаются — проверка пропущена")
            check(True, "пропуск симлинка — проверка пропущена")

        print("4. Лимиты: 512 файлов и 16 МиБ считаются по манифесту")
        many = make_skill(root, "many")
        for index in range(5):
            (many / f"f{index}.md").write_text("x", encoding="utf-8")
        old_files, old_bytes = sp.MAX_FILES, sp.MAX_BYTES
        try:
            sp.MAX_FILES = 3
            scan = sp.scan_skill(many)
            check(not scan.publishable and scan.reason == "limits_exceeded",
                  "превышение числа файлов — отказ", scan.reason)
            code = [w["code"] for w in scan.warnings]
            check("too_many_files" in code and "3" in str(scan.warnings),
                  "причина называет предел", str(scan.warnings))
            sp.MAX_FILES = old_files
            sp.MAX_BYTES = 10
            scan = sp.scan_skill(many)
            check(not scan.publishable and "too_large" in
                  [w["code"] for w in scan.warnings],
                  "превышение объёма — отказ", str(scan.warnings))
        finally:
            sp.MAX_FILES, sp.MAX_BYTES = old_files, old_bytes

        print("5. Манифест: хэши, размеры, полнота и детерминизм")
        first = sp.scan_skill(folder)
        second = sp.scan_skill(folder)
        check([f.to_dict() for f in first.files] ==
              [f.to_dict() for f in second.files],
              "два чтения одного каталога дают один манифест")
        body = (folder / "SKILL.md").read_bytes()
        check(first.digest_of("SKILL.md") == hashlib.sha256(body).hexdigest(),
              "хэш тела — sha256 сырых байт")
        entry = first.entry("corpus")
        check(entry["uri"] == "skill://corpus/alpha/SKILL.md",
              "URI навыка: namespace/имя/SKILL.md", entry["uri"])
        check(len(entry["resources"]) == len(first.files),
              "resources полон: все файлы, включая тело",
              f"{len(entry['resources'])} != {len(first.files)}")
        check(all(r["digest"].startswith("sha256:") and len(r["digest"]) == 71
                  for r in entry["resources"]),
              "у каждого файла digest вида sha256:{64 hex}")
        check(sum(r["size"] for r in entry["resources"]) == first.total_bytes,
              "сумма size равна объёму навыка")
        check(entry["resources"][0]["uri"] == entry["uri"],
              "первым идёт сам SKILL.md", entry["resources"][0]["uri"])
        check(entry["frontmatter"] == first.frontmatter,
              "frontmatter в записи дословный")

        print("6. Границы: чтение только перечисленного, выход запрещён")
        eight = ["../outside.md", "..\\outside.md", "/etc/passwd", "C:/Windows/win.ini",
                 "reference/../../SKILL.md", "reference/../../../outside.md",
                 "./../outside.md", "reference\\..\\..\\outside.md"]
        refused = 0
        for bad_path in eight:
            try:
                first.read(bad_path)
            except sp.SkillError as exc:
                if exc.code in ("path_jail", "file_not_listed", "empty_path"):
                    refused += 1
        check(refused == len(eight), "восемь форм обхода отклонены",
              f"отклонено {refused} из {len(eight)}")
        try:
            first.read("reference/guide.md")
            listed_ok = True
        except sp.SkillError:
            listed_ok = False
        check(listed_ok, "перечисленный файл читается")
        (folder / "hidden.txt").write_text("not in manifest yet", encoding="utf-8")
        try:
            first.read("hidden.txt")
            refused_unlisted = False
        except sp.SkillError as exc:
            refused_unlisted = exc.code == "file_not_listed"
        check(refused_unlisted, "файл вне манифеста не читается")

        print("7. Навигация по каталогу")
        scan = sp.scan_skill(make_skill(root, "nav", extra={
            "reference/a.md": "a", "reference/b.md": "b",
            "scripts/run.py": "print(1)\n"}))
        top = scan.children("")
        names = [c["name"] for c in top]
        check(names == ["SKILL.md", "reference", "scripts"],
              "дети корня: файл и два каталога", str(names))
        dirs = [c["name"] for c in top if c.get("dir")]
        check(dirs == ["reference", "scripts"], "подкаталоги помечены", str(dirs))
        refs = scan.children("reference")
        check([c["name"] for c in refs] == ["a.md", "b.md"],
              "дети подкаталога", str([c["name"] for c in refs]))
        try:
            scan.children("nothing")
            refused_missing = False
        except sp.SkillError as exc:
            refused_missing = exc.code == "not_a_directory"
        check(refused_missing, "несуществующий каталог — отказ")
        try:
            scan.children("scripts/run.py")
            refused_dir = False
        except sp.SkillError as exc:
            refused_dir = exc.code == "not_a_directory"
        check(refused_dir, "файл вместо каталога — отказ")

        print("8. Каталог навыков: отказы по каталогам без SKILL.md")
        (root / "plain").mkdir()
        skills, skipped = sp.scan_root(root)
        names = [s.name for s in skills]
        check("plain" not in names, "каталог без SKILL.md не навык", str(names))
        check(any(item["name"] == "plain" and item["code"] == "not_a_skill"
                  for item in skipped), "отказ назван в отчёте", str(skipped))

        print("9. Слаг для харнессов, где навык адресуется каталогом")
        check(sp.slug("Git Release") == "git-release", "пробелы и регистр")
        check(sp.slug("  --A__B--  ") == "a-b", "двойные дефисы схлопываются")
        check(sp.slug("") == "skill", "пустое имя получает запасное")

        print("10. Живое дерево проекта читается как навыки")
        live, live_skipped = sp.scan_root(REPO / "docs" / "skills")
        check(len(live) >= 2, "навыки корпуса найдены", str(len(live)))
        check(all(s.publishable for s in live),
              "навыки корпуса публикуемы",
              str([(s.name, s.reason) for s in live if not s.publishable]))
        core = next((s for s in live if s.name == "ragraf-core"), None)
        check(core is not None and len(core.files) >= 3,
              "у навыка ядра есть тело и справки",
              str([f.path for f in core.files] if core else "нет"))
        check(core is not None and
              all("VARIANTS" not in f.path for f in core.files),
              "VARIANTS.json с путями владельца не попал в манифест")

        print()
        print("=" * 78)
        print(f"ИТОГ: пройдено {PASS}, провалено {FAIL}")
        print("=" * 78)
        return 0 if FAIL == 0 else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
