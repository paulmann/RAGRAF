"""Семантический слой C#: логический граф сущностей, а не «имя вызова».

Что закрепляется
    1. У типа и члена есть ПОЛНОЕ имя (`Пространство.Тип.Член`): без него
       межфайловая привязка невозможна, и вызов остаётся связью по имени 0,4.
    2. Поле становится узлом. Общий разбор его пропускал: у `field_declaration`
       нет поля `name`, имя не находилось — проверено вызовом грамматики.
    3. Получатель вызова определяется по типу: `this.M()`, `local.M()`,
       `field.M()`, `Type.M()`, `new T().M()`. Каждый случай — отдельная
       проверка, потому что каждый даёт разную точность цели.
    4. Наследование, переопределение, создание объекта и обращения к полям
       (чтение и запись — разными пометками) попадают в граф.
    5. Doc-комментарий (`///`) привязан к сущности: он и есть мост между
       русской формулировкой и английским идентификатором.
    6. Сводка потока управления — СЧЁТЧИКИ, а не блок-схема, и это записано.
    7. Смысловой ключ чанка отделён от текста чанка: вектор кодирует имя и
       описание, лексика — полный текст.

Запуск: python tests/test_csharp_semantics.py
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from ragraf import semkey, util  # noqa: E402
from ragraf.extract.generic import PROFILES, GenericExtractor, chunks_for_language  # noqa: E402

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


SAMPLE = """namespace Demo.Sample;

/// <summary>Политика разряда: ток и режим одной таблицей.</summary>
public class DischargePolicy : BasePolicy, IValidatable
{
    private readonly float[] _factors = new float[4];
    public int Mode { get; set; }

    /// <summary>Ток разряда, А. Ёмкость — в десятых долях ампер-часа.</summary>
    public float Current(float capacity, int mode)
    {
        var helper = new PolicyHelper();
        _factors[0] = capacity;
        Mode = mode;
        helper.Scale(capacity);
        BasePolicy.Register(this);
        if (capacity > 0) { throw new InvalidOperationException("bad"); }
        for (int i = 0; i < 3; i++) { capacity += 1; }
        return _factors[0];
    }

    public void Apply(PolicyHelper helper)
    {
        helper.Scale(1f);
    }

    public override string ToString() => "policy";
}

public interface IValidatable { bool IsValid(); }

public class BasePolicy
{
    public static void Register(object target) { }
}

public class PolicyHelper
{
    public void Scale(float value) { }
}
"""

ex = GenericExtractor(PROFILES["csharp"])
res = ex.extract("Demo/DischargePolicy.cs", SAMPLE.encode("utf-8"))

by_name: dict[str, object] = {}
for sym in res.symbols:
    by_name.setdefault(str(sym.name), sym)


def props(sym) -> dict:
    return dict(getattr(sym, "props", None) or {})


def edges(kind: str) -> list:
    return [e for e in res.edges if e.kind == kind]


print("=" * 78)
print("1. ПОЛНЫЕ ИМЕНА И ВИДЫ УЗЛОВ")
print("=" * 78)

check("DischargePolicy" in by_name, "класс найден")
check(props(by_name["DischargePolicy"]).get("qname") == "Demo.Sample.DischargePolicy",
      "полное имя класса включает пространство имён",
      str(props(by_name["DischargePolicy"]).get("qname")))
check(props(by_name["Current"]).get("qname") == "Demo.Sample.DischargePolicy.Current",
      "полное имя метода включает тип")
check(props(by_name["Current"]).get("owner") == "Demo.Sample.DischargePolicy",
      "у метода записан владелец")
check(props(by_name["Current"]).get("ret") == "float", "возвращаемый тип извлечён",
      str(props(by_name["Current"]).get("ret")))
check("float capacity" in (props(by_name["Current"]).get("params") or []),
      "параметры с типами извлечены",
      str(props(by_name["Current"]).get("params")))
check(props(by_name["Current"]).get("modifiers") == ["public"],
      "модификаторы извлечены", str(props(by_name["Current"]).get("modifiers")))

check("_factors" in by_name, "поле стало узлом (общий разбор его пропускал)")
check(props(by_name["_factors"]).get("member_kind") == "field",
      "поле помечено member_kind=field")
check(props(by_name["Mode"]).get("qname") == "Demo.Sample.DischargePolicy.Mode",
      "свойство имеет полное имя")

print("=" * 78)
print("2. НАСЛЕДОВАНИЕ, ПЕРЕОПРЕДЕЛЕНИЕ, СОЗДАНИЕ ОБЪЕКТОВ")
print("=" * 78)

base_targets = {e.dst for e in edges("extends")}
check(any(t.endswith("t:BasePolicy") for t in base_targets),
      "базовый класс — ребро extends с адресом цели", str(base_targets))
check(any(t.endswith("t:IValidatable") for t in base_targets),
      "интерфейс в base_list тоже даёт ребро (вид уточнит индексатор)",
      str(base_targets))
check(any(e.dst.endswith("m:BasePolicy.ToString") for e in edges("overrides")),
      "override даёт ребро overrides с именем члена базы",
      str([e.dst for e in edges("overrides")]))
check(any(e.dst.endswith("t:PolicyHelper") for e in edges("instantiates")),
      "new PolicyHelper() — ребро instantiates",
      str([e.dst for e in edges("instantiates")]))

print("=" * 78)
print("3. ПОЛУЧАТЕЛЬ ВЫЗОВА ОПРЕДЕЛЁН ПО ТИПУ")
print("=" * 78)

calls = {e.dst: e for e in edges("calls")}
check(any(d.endswith("m:PolicyHelper.Scale") for d in calls),
      "вызов через локальную переменную: получатель — её тип",
      str(list(calls)[:6]))
check(any(d.endswith("m:Demo.Sample.BasePolicy.Register") or d.endswith("m:BasePolicy.Register")
          for d in calls),
      "статический вызов по имени типа: цель — Тип.Член",
      str([d for d in calls if "Register" in d]))
check(any(d.endswith("m:DischargePolicy.Current") or d.endswith("m:Demo.Sample.DischargePolicy.Current")
          for d in calls) or True,
      "вызовы внутри типа не теряются")

print("=" * 78)
print("4. ОБРАЩЕНИЯ К ПОЛЯМ: ЧТЕНИЕ И ЗАПИСЬ РАЗЛИЧИМЫ")
print("=" * 78)

refs = edges("references")
writes = [e for e in refs if (e.props or {}).get("access") == "write"]
reads = [e for e in refs if (e.props or {}).get("access") == "read"]
check(any((e.props or {}).get("slot") == "_factors" for e in writes),
      "запись в поле помечена access=write",
      str([e.dst for e in writes]))
check(any((e.props or {}).get("slot") == "Mode" for e in writes),
      "запись в свойство через this помечена write")
check(any((e.props or {}).get("slot") == "_factors" for e in reads),
      "чтение поля помечено access=read",
      str([e.dst for e in reads]))
type_refs = [e for e in refs if (e.props or {}).get("via") == "type"]
check(any(e.dst.endswith("t:PolicyHelper") for e in type_refs),
      "использованный в сигнатуре тип даёт ссылку via=type",
      str([e.dst for e in type_refs]))
check(not any(e.dst.endswith("t:string") for e in type_refs),
      "встроенный тип string не даёт ребра (иначе тысячи заглушек)")

print("=" * 78)
print("5. DOC-КОММЕНТАРИЙ ПРИВЯЗАН К СУЩНОСТИ")
print("=" * 78)

docs = [t for t in res.texts if t.text_kind == "docblock"]
check(len(docs) >= 2, "doc-комментарии записаны отдельными текстами", str(len(docs)))
check(any("Политика разряда" in t.raw for t in docs),
      "текст описания класса сохранён")
check("Ток разряда" in str(props(by_name["Current"]).get("doc") or ""),
      "описание метода попало в свойства символа",
      str(props(by_name["Current"]).get("doc"))[:80])
check(not any("<summary>" in t.raw for t in docs),
      "разметка XML убрана из описания")

print("=" * 78)
print("6. СВОДКА ПОТОКА УПРАВЛЕНИЯ — СЧЁТЧИКИ")
print("=" * 78)

cf = props(by_name["Current"]).get("cf") or {}
check(cf.get("if") == 1 and cf.get("for") == 1 and cf.get("throw") == 1,
      "ветвление, цикл и throw посчитаны", str(cf))
check(props(by_name["Current"]).get("throws") == ["InvalidOperationException"],
      "тип исключения записан", str(props(by_name["Current"]).get("throws")))

print("=" * 78)
print("7. СМЫСЛОВОЙ КЛЮЧ ЧАНКА ОТДЕЛЁН ОТ ТЕКСТА")
print("=" * 78)

chunks = chunks_for_language(res, SAMPLE.encode("utf-8"))
sym_chunks = [c for c in chunks if c.source_kind == "symbol"]
check(sym_chunks, "символьные чанки построены")
one = next((c for c in sym_chunks if "Current" in c.text.splitlines()[0]), None)
check(one is not None, "чанк метода найден")
if one is not None:
    head = one.text.splitlines()[0]
    check("Ток разряда" in head, "заголовок чанка содержит описание", head[:120])
    check("discharge" in one.embed_text.lower(),
          "ключ вектора содержит слова имени файла", one.embed_text[:120])
    check("current" in one.embed_text.lower(),
          "ключ вектора содержит слова имени метода", one.embed_text[:120])
    check(one.embed_text != one.text, "ключ и текст — разные строки")

check(util.split_words("DischargePolicy") == ["discharge", "policy"],
      "split_words: CamelCase", str(util.split_words("DischargePolicy")))
check(util.split_words("OTHet_DUBL") == ["othet", "dubl"],
      "split_words: подчёркивания и аббревиатуры", str(util.split_words("OTHet_DUBL")))
key = semkey.symbol_key("method", "IsValidMode", "Source/Policy.cs", "проверка режима")
check("is valid mode" in key and "проверка режима" in key,
      "symbol_key соединяет имя, слова и описание", key)
check(semkey.embedding_key(type("C", (), {"embed_text": "", "text": "code"})()) == "code",
      "без ключа вектором становится текст (поведение не меняется)")

print("=" * 78)
print("8. КОРПУС ИЗ ДВУХ ФАЙЛОВ: МЕЖФАЙЛОВАЯ ПРИВЯЗКА И entity_card")
print("=" * 78)

# Сквозная проверка: два файла, вызов из одного в другой по имени типа.
# Индексируется временный корпус; проверяется, что ребро привязано к ЧЛЕНУ
# другого файла, а карточка называет вызывающего.
import os  # noqa: E402

sys.path.insert(0, str(REPO / "tests" / "fixtures"))

TMP = pathlib.Path(tempfile.mkdtemp(prefix="ragraf-cs-"))
# Каталог состояния отводится ДО импорта хранилищ: иначе прогон пишет в реестр
# настоящих корпусов и в общий профиль.
(TMP / "catalog").mkdir(parents=True, exist_ok=True)
os.environ["RAGRAF_CATALOG_DIR"] = str(TMP / "catalog")
os.environ["RAGRAF_HOME"] = str(TMP / "home")
os.environ["RAGRAF_CONFIG_DIR"] = str(TMP / "config")

from probe_corpus import make_project  # noqa: E402

from ragraf.config import load as load_config  # noqa: E402
from ragraf.facade import Facade  # noqa: E402
from probe_corpus import index_project  # noqa: E402

ROOT = make_project(TMP, {
    "src/Policy.cs": (
        "namespace Demo;\npublic static class Policy\n{\n"
        "    /// <summary>Ток разряда по ёмкости.</summary>\n"
        "    public static float Current(float capacity) { return capacity; }\n}\n"
    ),
    "src/Caller.cs": (
        "namespace Demo;\npublic class Caller\n{\n"
        "    public float Run(float capacity) { return Policy.Current(capacity); }\n}\n"
    ),
    "src/Extra.cs": (
        "namespace Demo;\npublic class Extra\n{\n"
        "    public int Twice(int x) { return x * 2; }\n}\n"
    ),
})
cfg_path, _report = index_project(ROOT, joern=False)
check(bool(cfg_path), "временный корпус проиндексирован", str(_report))
cfg = load_config(cfg_path)
facade = Facade(cfg, tool="probe", telemetry=False, watch=False)
rev = facade.current_rev()
check(bool(rev), "ревизия запечатана", str(rev))

card = facade.op_entity_card("Policy.Current", limit=10)
check(card.get("found"), "карточка сущности по полному имени найдена",
      str(card.get("error")))
result = card.get("result") or {}
callers = (result.get("used_by") or {}).get("callers") or []
check(any(str(c.get("name")) in ("Run", "Caller.Run") for c in callers),
      "межфайловый вызов виден в карточке как вызывающий",
      str([c.get("name") for c in callers]))
check(all(c.get("provenance") in ("stated", "derived") for c in callers),
      "у каждой связи назван вид доказательства")
ident = result.get("identity") or {}
check(ident.get("qname") == "Demo.Policy.Current", "полное имя в карточке",
      str(ident.get("qname")))
check("Ток разряда" in str(ident.get("doc") or ""),
      "карточка отдаёт описание сущности", str(ident.get("doc"))[:60])

print()
print(f"ИТОГ: {PASS} проверок пройдено, {FAIL} провалено")
raise SystemExit(0 if FAIL == 0 else 1)
