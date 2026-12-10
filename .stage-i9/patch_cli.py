"""Команда `ragraf compact` (этап 9): план и выполнение политики хранения.

Три вещи, которые команда обязана делать и которые проверяются тестом:

  * без флагов — только ПЛАН (по умолчанию ничего не меняется);
  * `--apply` без `--yes` — отказ с кодом 2 и объяснением, что нужно сначала;
  * `--apply --yes` — выполнение, печатающее числа ДО и ПОСЛЕ по каждому
    хранилищу, чтобы результат был виден без второго вызова.
"""

from __future__ import annotations

import pathlib
import sys

PATH = pathlib.Path(r"C:\AutoClaw\RAGRAF\src\ragraf\cli.py")

FUNC_ANCHOR = '''def cmd_selftest(args: argparse.Namespace, cfg: ProjectConfig) -> int:
'''

FUNC_NEW = '''def cmd_compact(args: argparse.Namespace, cfg: ProjectConfig) -> int:
    """Политика хранения `.ragraf`: план (по умолчанию) или выполнение очистки.

    Зачем команда, а не только настройка. Политика «что удаляется вместе с
    ревизией» до этого жила в коде ротации и не имела ни отчёта, ни способа
    посмотреть числа до удаления. Замер 30.10.2026: `.ragraf` занимал 26 829 МБ,
    из них 17 831 МБ — артефакты CPG ревизий, данных которых в хранилищах уже
    нет; увидеть это можно было только обходом диска.

    Порядок, который команда НЕ даёт нарушить: `--apply` без `--yes` — отказ.
    Отказ печатает, что нужно раньше: план, бэкап и согласие владельца.
    """
    from .facade import Facade

    apply = bool(getattr(args, "apply", False))
    if apply and not bool(getattr(args, "yes", False)):
        print("очистка меняет диск необратимо и требует подтверждения:\\n"
              "  1) `ragraf compact --plan` — числа до;\\n"
              "  2) копия .ragraf вне дерева (бэкап);\\n"
              "  3) `ragraf compact --apply --yes`.", file=sys.stderr)
        return EXIT_USAGE
    vacuum: bool | None = None
    if bool(getattr(args, "vacuum", False)):
        vacuum = True
    if bool(getattr(args, "no_vacuum", False)):
        vacuum = False
    fc = Facade(cfg, tool="cli", agent=_agent_from_env()[0],
                agent_kind=_agent_from_env()[1], task=_task_from_env())
    try:
        data = fc.op_compact(apply=apply, vacuum=vacuum,
                             retain=getattr(args, "retain", None))
    finally:
        fc.close()
    if args.json:
        _print(data, True)
        return EXIT_OK if data.get("found") else EXIT_ERROR
    _print_compact(data, apply)
    return EXIT_OK if data.get("found") else EXIT_ERROR


def _print_compact(answer: dict, applied: bool) -> None:
    """Печать ответа `compact`: числа до/после и что именно удалено."""
    if answer.get("error"):
        print(f"[compact] ОТКАЗ: {answer['error']}", file=sys.stderr)
        return
    result = answer.get("result") or {}
    if applied:
        before = result.get("before") or {}
        after = result.get("after") or {}
        print(f"[compact] очистка выполнена за {result.get('seconds')} с")
        for label in ("graph", "lexvec", "control", "cpg"):
            one = before.get(label) or {}
            two = after.get(label) or {}
            freed = (result.get("freed_mb") or {}).get(label)
            print(f"  {label:8s} {one.get('mb')} МБ → {two.get('mb')} МБ "
                  f"(освобождено {freed} МБ)")
        print(f"  всего освобождено: {result.get('freed_total_mb')} МБ")
        active = result.get("active") or {}
        print(f"  активная ревизия: {active.get('rev')} — числа до {active.get('before')}, "
              f"после {active.get('after')}")
        rows = result.get("removed_rows") or {}
        for label, counters in rows.items():
            total = sum(int(v) for v in counters.values())
            print(f"  строк удалено из {label}: {total} ({len(counters)} таблиц)")
        cpg = result.get("cpg_removed") or {}
        print(f"  артефактов CPG удалено: файлов {cpg.get('bins')}, каталогов Joern "
              f"{cpg.get('workspaces')}, выгрузок {cpg.get('exports')}")
        temp = result.get("temp_removed") or {}
        print(f"  временных файлов удалено: {temp.get('files')}")
        for label, item in (result.get("vacuum") or {}).items():
            if item.get("ran"):
                print(f"  VACUUM {label}: {item.get('before_mb')} → {item.get('after_mb')} МБ "
                      f"за {item.get('seconds')} с")
            else:
                print(f"  VACUUM {label}: не выполнялся — {item.get('reason')}")
        left = result.get("orphans_left") or []
        print(f"  хвоста ротации осталось: {len(left)} ревизий"
              + (f" ({', '.join(left[:5])})" if left else ""))
        return

    policy = result.get("policy") or {}
    print(f"[compact] план, ничего не изменено — {result.get('project')} "
          f"({result.get('root')})")
    print(f"  политика: хранить ревизий {policy.get('retain_revs')}, артефактов CPG "
          f"{policy.get('storage_keep_cpg_revs')} ревизий, предел tmp "
          f"{policy.get('storage_tmp_max_mb')} МБ, возраст {policy.get('storage_tmp_age_hours')} ч, "
          f"порог VACUUM {policy.get('storage_vacuum_free_percent')} %")
    print(f"  ревизий в хранилищах: {result.get('revisions_in_stores')}; "
          f"хранятся: {', '.join(result.get('revisions_kept') or [])}")
    for label, entry in (result.get("stores") or {}).items():
        print(f"  {label:8s} {entry.get('mb')} МБ "
              f"(свободных страниц {entry.get('free_mb')} МБ)")
    cpg = result.get("cpg") or {}
    print(f"  cpg      {cpg.get('mb')} МБ: файлов CPG {cpg.get('bins')}, каталогов Joern "
          f"{cpg.get('workspaces')}, выгрузок {cpg.get('exports')}, tmp "
          f"{round(int(cpg.get('tmp_bytes') or 0) / 1_048_576, 1)} МБ")
    orphans = result.get("orphans") or {}
    print(f"  хвост ротации: {orphans.get('revisions')} ревизий, "
          f"{orphans.get('rows_total')} строк — {orphans.get('rows')}")
    temp = result.get("temp") or {}
    print(f"  временные выгрузки старше {temp.get('age_hours')} ч: {temp.get('files')} файлов; "
          f"временные каталоги сверх предела: "
          f"{round(int(temp.get('overflow_bytes') or 0) / 1_048_576, 1)} МБ")
    print(f"  артефактов CPG к удалению: {cpg.get('remove_revs')} ревизий, "
          f"{cpg.get('remove_mb')} МБ")
    for label, needed in (result.get("vacuum") or {}).items():
        reason = (result.get("vacuum_reason") or {}).get(label, "")
        print(f"  VACUUM {label}: {'да' if needed else 'нет'} — {reason}")
    print(f"  предполагается освободить: "
          f"{round(int(result.get('delete_bytes') or 0) / 1_048_576, 1)} МБ "
          f"(строки вернёт только VACUUM)")
    print("  выполнение: `ragraf compact --apply --yes` после бэкапа")


def cmd_selftest(args: argparse.Namespace, cfg: ProjectConfig) -> int:
'''

PARSER_ANCHOR = '''    pdr = sub.add_parser("drop", help="удалить данные текущей ревизии (история сохраняется)")
    pdr.set_defaults(func=cmd_drop)
'''

PARSER_NEW = '''    pdr = sub.add_parser("drop", help="удалить данные текущей ревизии (история сохраняется)")
    pdr.set_defaults(func=cmd_drop)

    pco = sub.add_parser("compact", help="политика хранения: объём, хвост ротации, VACUUM")
    pco.add_argument("--plan", action="store_true",
                     help="только числа, ничего не менять (поведение по умолчанию)")
    pco.add_argument("--apply", action="store_true",
                     help="выполнить очистку; требует --yes")
    pco.add_argument("--yes", action="store_true",
                     help="подтверждение необратимой очистки")
    pco.add_argument("--vacuum", action="store_true",
                     help="выполнить VACUUM независимо от порога свободных страниц")
    pco.add_argument("--no-vacuum", action="store_true",
                     help="не выполнять VACUUM даже при превышении порога")
    pco.add_argument("--retain", type=int, default=None,
                     help="сколько последних ревизий хранить (по умолчанию retain_revs)")
    pco.set_defaults(func=cmd_compact)
'''


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    if "def cmd_compact" in text:
        print("cli.py: уже применено")
        return 0
    for label, anchor, replacement in (
        ("cmd_compact", FUNC_ANCHOR, FUNC_NEW),
        ("subparser", PARSER_ANCHOR, PARSER_NEW),
    ):
        if text.count(anchor) != 1:
            print(f"СТОП: {label}: вхождений {text.count(anchor)}, ожидалось 1")
            return 1
        text = text.replace(anchor, replacement, 1)
    PATH.write_text(text, encoding="utf-8", newline="\n")
    print(f"cli.py обновлён ({len(text)} байт)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
