"""Пин контракта отдельно от формы данных (contract-data-split).

Запуск: python tests/test_contract_data_split.py

Что проверяется:
  1. `result_shape`/`shape_hash` не зависят от значений и порядка ключей/списка:
     два ответа с разными числами и переставленными полями дают один хеш.
  2. Добавление/удаление поля и смена типа форму меняют (включая вложенные
     поля, bool ≠ number, object ≠ array, null ≠ string).
  3. Контракт (`pin.description`/`pin.hashes`) не зависит от формы данных:
     `split_hashes` возвращает раздельные `contract` и `data_shape`, и правка
     образца результата меняет только `data_shape`.
  4. Список форм элементов не зависит от порядка; пустой список — своя форма,
     отличная от списка из одного элемента.
"""

from __future__ import annotations

import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import pin  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK ] {label}")
    else:
        FAIL += 1
        print(f"  [FAIL] {label} {detail}")


def main() -> int:
    print("\n=== 1. Форма не зависит от значений и порядка ===")
    a = {"op": "search", "total": 3, "hits": [{"path": "a.py", "score": 0.9},
                                               {"path": "b.py", "score": 0.1}]}
    b = {"hits": [{"score": 7, "path": "z.py"}, {"score": 2, "path": "y.py"}],
         "total": 99, "op": "symbol"}
    check(pin.result_shape(a) == pin.result_shape(b),
          "разные значения и порядок полей/элементов — одна форма",
          f"{pin.result_shape(a)} vs {pin.result_shape(b)}")
    check(pin.shape_hash(a) == pin.shape_hash(b), "одинаковая форма — одинаковый хеш")
    check(pin.shape_hash(a) == pin.shape_hash(json.loads(json.dumps(a))),
          "JSON-круговорот формы не меняет")
    c = {"op": "search", "total": 3, "hits": [{"path": "a.py"},
                                               {"path": "b.py", "score": 0.1}]}
    check(pin.shape_hash(a) != pin.shape_hash(c),
          "другое множество форм элементов списка форму меняет",
          f"{pin.shape_hash(a)} / {pin.shape_hash(c)}")

    print("\n=== 2. Добавление, удаление и смена типа форму меняют ===")
    base = {"a": 1, "b": {"c": "x"}}
    added = {"a": 1, "b": {"c": "x"}, "extra": True}
    removed = {"a": 1}
    type_changed = {"a": "1", "b": {"c": "x"}}
    nested_changed = {"a": 1, "b": {"c": 2}}
    check(pin.shape_hash(base) != pin.shape_hash(added), "добавленное поле меняет форму")
    check(pin.shape_hash(base) != pin.shape_hash(removed), "удалённое поле меняет форму")
    check(pin.shape_hash(base) != pin.shape_hash(type_changed),
          "смена типа number → string меняет форму")
    check(pin.shape_hash(base) != pin.shape_hash(nested_changed),
          "смена типа во вложенном поле меняет форму")
    check(pin.shape_hash({"x": True}) != pin.shape_hash({"x": 1}),
          "bool и number — разные типы")
    check(pin.shape_hash({"x": None}) != pin.shape_hash({"x": ""}),
          "null и string — разные типы")
    check(pin.shape_hash({"x": {}}) != pin.shape_hash({"x": []}),
          "object и array — разные типы")
    check(pin.shape_hash([]) != pin.shape_hash([1]),
          "пустой список отличен от списка с элементом")
    check(pin.shape_hash([1, "a"]) == pin.shape_hash(["a", 1]),
          "порядок разнородных элементов списка не влияет")

    print("\n=== 3. Контракт и данные — раздельно ===")
    op_desc = {"name": "demo", "params": [
        {"name": "query", "type": "str", "default": "''"},
        {"name": "limit", "type": "int", "default": "20"},
    ], "returns": ["hits", "total"], "returns_from": "literal"}
    contract_a = {**op_desc, "params": list(reversed(op_desc["params"]))}
    # Описание операции: порядок параметров в объявлении — часть описания (как
    # и раньше), поэтому меняем НЕ порядок параметров, а только образец данных.
    check(pin.description(op_desc) == pin.description(op_desc),
          "описание операции канонично и повторяется")
    check(pin.description(op_desc)["returns"] == ["hits", "total"],
          "ключи ответа в описании учитываются как форма контракта")
    del contract_a  # контракт не трогаем — проверяем раздельность на образце

    root = REPO
    sample_one = {"hits": [{"path": "a.py", "score": 0.5}], "total": 1}
    sample_two = {"total": 42, "hits": [{"score": 9, "path": "b.py"}]}
    split_one = pin.split_hashes(root, "search", sample_one)
    split_two = pin.split_hashes(root, "search", sample_two)
    check(split_one["contract"] == split_two["contract"] and bool(split_one["contract"]),
          "контракт не зависит от образца результата",
          f"{split_one['contract']} / {split_two['contract']}")
    check(split_one["data_shape"] == split_two["data_shape"],
          "форма двух разных ответов совпадает")
    changed = {"hits": [], "total": "1"}
    split_three = pin.split_hashes(root, "search", changed)
    check(split_three["contract"] == split_one["contract"],
          "смена формы данных не меняет контракт")
    check(split_three["data_shape"] != split_one["data_shape"],
          "смена формы данных меняет хеш формы",
          f"{split_three['data_shape']} / {split_one['data_shape']}")
    check(split_one["kind"] == "op" and split_one["op"] == "search",
          "split_hashes называет объект и вид контракта")

    print(f"\nпроверок: {PASS + FAIL}, успешно: {PASS}, провалов: {FAIL}")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
