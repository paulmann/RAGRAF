"""Пин: `pin_break(bad_arguments)` в единой точке разбора аргументов."""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\AutoClaw\RAGRAF")


def patch(rel: str, pairs: list[tuple[str, str, str]]) -> None:
    target = ROOT / rel
    text = target.read_bytes().decode("utf-8")
    for old, new, label in pairs:
        count = text.count(old)
        if count != 1:
            print(f"[FAIL] {rel}: {label}: вхождений {count}, нужно 1")
            sys.exit(1)
        text = text.replace(old, new)
        print(f"[ok ] {rel}: {label}")
    target.write_bytes(text.encode("utf-8"))


patch("src/ragraf/cli.py", [
    (
        'def _note_pin_break(cfg: ProjectConfig, name: str) -> None:\n'
        '    """Отметить вызов имени, которого нет в описании, — но только после расхождения.\n'
        '\n'
        '    Зачем не всегда: до расхождения неизвестное имя — обычная ошибка вызова, и\n'
        '    шуметь о ней в журнале контракта нечего (пин ещё ничего не обещал). Запись\n'
        '    связывается с последним событием расхождения, чтобы причина читалась вместе\n'
        '    со следствием. Сбой записи не влияет на код возврата: журнал вспомогателен.\n'
        '    """\n',
        'def _note_pin_break(cfg: ProjectConfig, name: str, *,\n'
        '                    reason: str = "unknown_name",\n'
        '                    detail: str = "имени нет в описании операций") -> None:\n'
        '    """Отметить неуспешный вызов после расхождения описания.\n'
        '\n'
        '    Зачем не всегда: до расхождения такая ошибка — обычная ошибка вызова, и\n'
        '    шуметь о ней в журнале контракта нечего (пин ещё ничего не обещал). Запись\n'
        '    связывается с последним событием расхождения, чтобы причина читалась вместе\n'
        '    со следствием. Сбой записи не влияет на код возврата: журнал вспомогателен.\n'
        '\n'
        '    Причин две и обе из закрытого списка `pin.BREAK_REASONS`: имени нет\n'
        '    (`unknown_name`) и аргументы не разобраны (`bad_arguments`). Второй случай\n'
        '    раньше не писался вовсе, хотя объявлен: клиент, живущий по старому\n'
        '    контракту, чаще падает именно на аргументах, а не на имени.\n'
        '    """\n',
        "подпись _note_pin_break",
    ),
    (
        '        pin_mod.note_break(conn, name, reason="unknown_name",\n'
        '                           detail="имени нет в описании операций")\n',
        '        pin_mod.note_break(conn, name, reason=reason, detail=detail)\n',
        "передача причины",
    ),
    (
        'def cmd_query(args: argparse.Namespace, cfg: ProjectConfig) -> int:\n',
        'def _attempted_op(argv: list[str]) -> str:\n'
        '    """Имя операции из аргументов, даже если разбор не удался.\n'
        '\n'
        '    Нужно журналу контракта: ошибка аргументов сама по себе не говорит, ЧЕЙ\n'
        '    контракт нарушен. Берётся второе слово после `query`; для прочих команд —\n'
        '    первое. Служебные слова (`--help`) операцией не считаются.\n'
        '    """\n'
        '    words = [item for item in argv if item and not item.startswith("-")]\n'
        '    if not words:\n'
        '        return ""\n'
        '    if words[0] == "query":\n'
        '        return words[1] if len(words) > 1 else ""\n'
        '    return words[0]\n'
        '\n'
        '\n'
        'def _config_from_argv(argv: list[str]) -> str | None:\n'
        '    """Путь конфига из argv: разбор не удался, а журнал найти где-то надо."""\n'
        '    for index, item in enumerate(argv):\n'
        '        if item in ("-p", "--project", "--config") and index + 1 < len(argv):\n'
        '            return argv[index + 1]\n'
        '        for prefix in ("--project=", "--config="):\n'
        '            if item.startswith(prefix):\n'
        '                return item.split("=", 1)[1]\n'
        '    return None\n'
        '\n'
        '\n'
        'def _note_bad_arguments(argv: list[str]) -> None:\n'
        '    """Отметить `pin_break(bad_arguments)` после расхождения описания.\n'
        '\n'
        '    Место одно — разбор командной строки: здесь вызов уже отклонён по\n'
        '    аргументам, и имя операции ещё можно достать из argv. Внутри операции\n'
        '    такой отказ неотличим от её собственного «вход неверен», а это разные\n'
        '    вещи: одно — разошедшийся контракт, другое — ошибка в данных.\n'
        '    """\n'
        '    name = _attempted_op(argv)\n'
        '    if not name:\n'
        '        return\n'
        '    try:\n'
        '        cfg = load_config(_config_from_argv(argv))\n'
        '    except Exception:  # noqa: BLE001 — без конфига журнала нет, вызов не ломаем\n'
        '        return\n'
        '    _note_pin_break(cfg, name, reason="bad_arguments",\n'
        '                    detail="аргументы вызова не разобраны")\n'
        '\n'
        '\n'
        'def cmd_query(args: argparse.Namespace, cfg: ProjectConfig) -> int:\n',
        "три помощника журнала",
    ),
    (
        '    parser = build_parser()\n    args = parser.parse_args(argv)\n',
        '    parser = build_parser()\n'
        '    try:\n'
        '        args = parser.parse_args(argv)\n'
        '    except SystemExit as exc:\n'
        '        # Код 0 — это `--help`: вызов не отклонён, и шуметь не о чем.\n'
        '        if int(getattr(exc, "code", 0) or 0) != 0:\n'
        '            _note_bad_arguments(list(sys.argv[1:] if argv is None else argv))\n'
        '        raise\n',
        "перехват ошибки разбора",
    ),
])

TEST = '''    print()
    print("=" * 78)
    print("4б. BAD_ARGUMENTS: ОШИБКА АРГУМЕНТОВ ПОСЛЕ РАСХОЖДЕНИЯ")
    print("=" * 78)
    from ragraf import cli as cli_mod

    check(cli_mod._attempted_op(["query", "search", "--text-width", "abc"])
          == "search", "имя операции достаётся из argv при ошибке разбора")
    check(cli_mod._attempted_op(["query"]) == "",
          "команда без операции имени не выдумывает")
    check(cli_mod._attempted_op(["--help"]) == "",
          "служебное слово операцией не считается")
    check(cli_mod._config_from_argv(["-p", "config/x.yaml", "query", "search"])
          == "config/x.yaml", "путь конфига берётся из -p")
    check(cli_mod._config_from_argv(["--project=C:/p/ragraf.yaml"])
          == "C:/p/ragraf.yaml", "путь конфига берётся из --project=")
    check(cli_mod._config_from_argv(["query", "search"]) is None,
          "без пути конфига ответ пустой, а не выдуманный")

    guard = journal(sandbox / "badargs.sqlite")
    try:
        pin_mod.approve(guard, corpus, everything=True, by="проверка")
        early_args = pin_mod.note_break(guard, "alpha", reason="bad_arguments")
        check(early_args is None,
              "без расхождения bad_arguments не пишется")
        pin_mod.observe(guard, "alpha", first["alpha"], root=corpus)
        broken_args = pin_mod.note_break(guard, "alpha", reason="bad_arguments",
                                         detail="аргументы вызова не разобраны")
        check(broken_args is not None and broken_args.get("related_id"),
              "после расхождения bad_arguments связан событием",
              json.dumps(broken_args, ensure_ascii=False))
        found = [item for item in pin_mod.events(guard)
                 if item["kind"] == "pin_break"]
        check(found and "bad_arguments" in str(found[0].get("detail") or ""),
              "причина видна в записи журнала", str(found[:1]))
    finally:
        guard.close()

    seen: dict[str, list[str]] = {}
    original_note = cli_mod._note_bad_arguments
    cli_mod._note_bad_arguments = lambda argv: seen.setdefault("argv", list(argv))
    try:
        try:
            cli_mod.main(["query", "search", "--text-width", "abc"])
            bad_code = 0
        except SystemExit as exc:
            bad_code = int(getattr(exc, "code", 0) or 0)
        check(bad_code == 2 and seen.get("argv"),
              "ошибка разбора даёт код 2 и попадает в журнал",
              f"код {bad_code}, argv {seen.get('argv')}")
        seen.clear()
        try:
            cli_mod.main(["query", "--help"])
            help_code = 0
        except SystemExit as exc:
            help_code = int(getattr(exc, "code", 0) or 0)
        check(help_code == 0 and not seen.get("argv"),
              "справка не считается ошибкой аргументов",
              f"код {help_code}, argv {seen.get('argv')}")
    finally:
        cli_mod._note_bad_arguments = original_note

    early_note = cli_mod._note_bad_arguments
    try:
        cli_mod._note_bad_arguments(["-p", str(sandbox / "нет" / "конфига.yaml"),
                                     "query", "search", "--bogus"])
        survived = True
    except Exception:  # noqa: BLE001 — проверка на то, что исключения нет
        survived = False
    finally:
        cli_mod._note_bad_arguments = early_note
    check(survived, "без конфига журнал молчит, а вызов не падает")

'''

patch("tests/test_contract_pin.py", [
    (
        '    print()\n    print("=" * 78)\n'
        '    print("5. ', TEST + '    print()\n    print("=" * 78)\n'
        '    print("5. ',
        "раздел 4б",
    ),
    (
        '  4. `pin_break` пишется только ПОСЛЕ расхождения и связан с его событием;\n',
        '  4. `pin_break` пишется только ПОСЛЕ расхождения и связан с его событием,\n'
        '     причём для обеих причин закрытого списка: `unknown_name` и\n'
        '     `bad_arguments` (у ошибки аргументов — своя точка: разбор командной\n'
        '     строки);\n',
        "описание свойств",
    ),
])

print("[done]")
