# -*- coding: utf-8 -*-
"""X21: отчёт выпуска в поставке — сборщик, ворота, манифесты, отчёт выпуска."""
import pathlib
import sys

NL = chr(10)


def patch(path: str, pairs: list[tuple[str, str]]) -> None:
    file = pathlib.Path(path)
    text = file.read_text(encoding="utf-8")
    for old, new in pairs:
        if text.count(old) != 1:
            raise SystemExit(f"{path}: якорь не найден один раз: {old.splitlines()[0][:70]}")
        text = text.replace(old, new)
    file.write_text(text, encoding="utf-8", newline=NL)
    print("обновлён", path)


# ---------------------------------------------------------------- сборщик ----
patch("tools/release/build_release.py", [
    ("""import relcommon as rel  # noqa: E402 - путь к модулю добавлен выше""",
     """import relcommon as rel  # noqa: E402 - путь к модулю добавлен выше
import release_report as report_mod  # noqa: E402 - отчёт выпуска (X21)"""),
    ('''PINS_ARTIFACT = "ops_pins.json"''',
     '''PINS_ARTIFACT = "ops_pins.json"

#: Артефакт сборщика: отчёт выпуска для человека (этап X21). Собирается ИЗ ТОГО
#: ЖЕ `ops_pins.json`, что лежит рядом, поэтому не может ему противоречить.
REPORT_ARTIFACT = report_mod.REPORT_ARTIFACT'''),
    ('''    parser.add_argument(
        "--force",''',
     '''    parser.add_argument(
        "--previous",
        default=None,
        help="манифест описаний прошлого выпуска: включает в отчёт раздел «что изменилось»",
    )
    parser.add_argument(
        "--force",'''),
    ('''def write_checksums(tree: Path, targets: list[str]) -> Path:''',
     '''def write_report(tree: Path, source: Path, previous: Path | None = None) -> Path:
    """Положить отчёт выпуска в поставку.

    Без `--previous` отчёт просто не содержит раздела «что изменилось»: пустой
    раздел читался бы как «ничего не изменилось», а это утверждение, которого
    никто не проверял.
    """
    return report_mod.write(tree, previous=previous, source=source)


def write_checksums(tree: Path, targets: list[str]) -> Path:'''),
    ('''        checksums = write_checksums(out, sorted(plan.files))''',
     '''        # Отчёт кладётся после описаний и до сумм: он читает `ops_pins.json`,
        # а суммы обязаны покрывать ОБА артефакта — иначе файл в поставке никем
        # не проверяется и его подмена останется незамеченной.
        report_path = None
        try:
            report_path = write_report(out, source,
                                       Path(args.previous).resolve() if args.previous else None)
            report_payload = report_mod.parse(report_path.read_text(encoding="utf-8"))
        except Exception as error:  # noqa: BLE001 — причина называется в отказе
            print(f"FAIL: отчёт выпуска не собран: {type(error).__name__}: {error}")
            return 1
        checksums = write_checksums(out, sorted(set(plan.files) | {PINS_ARTIFACT,
                                                                   REPORT_ARTIFACT}))'''),
    ('''    if pins is not None:
        print(f"описания операций:   {pins.name} ({pins_payload.get('ops_total')} операций, "
              f"пин: {pins_payload.get('pin_state')})")''',
     '''    if pins is not None:
        print(f"описания операций:   {pins.name} ({pins_payload.get('ops_total')} операций, "
              f"пин: {pins_payload.get('pin_state')})")
    if report_path is not None:
        print(f"отчёт выпуска:       {report_path.name} "
              f"(версия {report_payload.get('version') or '—'}, "
              f"вердикт: {report_payload.get('verdict') or '—'})")'''),
])

# ----------------------------------------------------------------- ворота ----
patch("tools/release/gate_release.py", [
    ("""import build_release as builder  # noqa: E402 - тот же каталог и тот же поиск журнала""",
     """import build_release as builder  # noqa: E402 - тот же каталог и тот же поиск журнала
import release_report as report_mod  # noqa: E402 - отчёт выпуска (X21)"""),
    ('''def check_pins_artifact(tree: Path) -> tuple[int, str]:''',
     '''def check_report_artifact(tree: Path, manifest=None,
                          previous: Path | None = None) -> tuple[int, str]:
    """Отчёт выпуска обязан лежать в поставке и совпадать с набором.

    Проверяется не «файл есть», а «файл говорит то же, что набор»: отчёт с
    чужим вердиктом опаснее отсутствующего — он утверждает, что выпуск проверен.
    Сравниваются байты с рендером по тому же `ops_pins.json`, поэтому подмена
    версии, вердикта или ручная правка ловятся одинаково.
    """
    path = tree / report_mod.REPORT_ARTIFACT
    if manifest is not None and report_mod.declared(manifest) and not path.is_file():
        return 1, (f"отчёт объявлен артефактом, но в сборке нет {path.name}: "
                   f"поставка без отчёта не выпускается")
    if not path.is_file():
        # Не объявлен — не требуем: манифест вправе не возить отчёт (обратная
        # совместимость со сборками до X21).
        return 0, f"отчёта в сборке нет ({path.name} не объявлен артефактом)"
    try:
        actual = path.read_bytes()
    except OSError as error:
        return 1, f"{path.name} не читается: {error}"
    try:
        expected = report_mod.render(tree, previous=previous).encode("utf-8")
    except Exception as error:  # noqa: BLE001 — причина называется в отказе
        return 1, f"отчёт не собирается по набору: {type(error).__name__}: {error}"
    if actual != expected:
        claims = report_mod.parse(actual.decode("utf-8", "replace"))
        truth = report_mod.parse(expected.decode("utf-8"))
        return 1, (f"{path.name} расходится с набором: заявлено "
                   f"«{claims.get('version') or '—'} / {claims.get('verdict') or '—'}», "
                   f"по набору «{truth.get('version') or '—'} / {truth.get('verdict') or '—'}»")
    if manifest is not None and not report_mod.declared(manifest):
        return 1, (f"{path.name} лежит в сборке, но не объявлен артефактом манифеста: "
                   f"проверка полноты сочтёт его мусором")
    claims = report_mod.parse(expected.decode("utf-8"))
    return 0, (f"{path.name}: версия {claims.get('version') or '—'}, "
               f"вердикт «{claims.get('verdict') or '—'}» — совпадает с набором")


def check_pins_artifact(tree: Path) -> tuple[int, str]:'''),
    ('''    artifact_code, artifact_message = check_pins_artifact(tree)''',
     '''    report_code, report_message = check_report_artifact(
        tree, manifest, Path(args.previous).resolve() if args.previous else None)
    print(("OK: " if report_code == 0 else "FAIL: ") + report_message)
    if report_code != 0:
        state["blocks"].append("отчёт выпуска расходится с набором")
        state["actions"].append("пересобрать RELEASE-REPORT.md")
        return finish(1)
    artifact_code, artifact_message = check_pins_artifact(tree)'''),
    ('''    build_args = ["--out", str(tree), "--source", str(source)]
    if manifest is not None:
        build_args += ["--manifest", str(manifest)]''',
     '''    build_args = ["--out", str(tree), "--source", str(source)]
    if manifest is not None:
        build_args += ["--manifest", str(manifest)]
    if args.previous:
        # Прошлый выпуск передаётся сборщику: без него отчёт не знает, что
        # изменилось, и раздел «изменения» исчез бы из поставки молча.
        build_args += ["--previous", str(Path(args.previous).resolve())]'''),
])

# --------------------------------------------------------------- манифесты ---
for name in ("tools/release/manifest.toml", "tools/release/manifest-enterprise.toml"):
    file = pathlib.Path(name)
    text = file.read_text(encoding="utf-8")
    old = 'artifacts = ["checksums.sha256", "ops_pins.json"]'
    if text.count(old) == 1:
        new = ('artifacts = ["checksums.sha256", "ops_pins.json", "RELEASE-REPORT.md"]')
        file.write_text(text.replace(old, new), encoding="utf-8", newline=NL)
        print("манифест обновлён", name)
    else:
        print("манифест без изменений (якорь не найден)", name)
