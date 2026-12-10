# -*- coding: utf-8 -*-
"""X13: разбор командной строки для новой подкоманды (без запуска индекса)."""
import sys

sys.path.insert(0, "src")
from ragraf import cli  # noqa: E402

parser = cli.build_parser()
for argv in (["query", "contract_pin_history", "--limit", "3"],
             ["query", "contract_pin_history", "--contract-kind", "all"],
             ["query", "contract_pin_history", "--op-name", "search", "--contract-kind", "op"],
             ["query", "contract_pin_approve", "--all-ops", "--approved-by", "Михаил"]):
    args = parser.parse_args(argv)
    print(argv, "→", {k: getattr(args, k) for k in
                      ("op", "op_name", "contract_kind", "limit", "all_ops", "approved_by")
                      if hasattr(args, k)})
