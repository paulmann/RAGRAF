"""Семантический слой C#: типы, члены, получатели вызовов, наследование.

ЗАЧЕМ ЭТОТ МОДУЛЬ
    Общий разбор по профилю грамматики (`extract/generic.py`) видит вызов как
    «имя метода» и больше ничего. Для C# этого мало, и замер 30.11.2026 на
    корпусе CONBAT BSL WIZARD показал цену: `callers OTHET_RIH` вернул
    `stated=0` и 20 связей по имени с достоверностью 0,4 — то есть ни одного
    доказанного вызова. Причина не в грамматике: в C# у вызова есть ПОЛУЧАТЕЛЬ
    (`this.P`, `device.Start()`, `new Foo().Bar()`), и по его типу цель
    находится однозначно.

    Отсюда задача модуля: превратить «имя метода» в «метод такого-то типа»,
    связать член с типом-владельцем, тип — с базами и интерфейсами, а поле —
    с типом, который в нём лежит. Это и есть логический граф, о котором
    говорит постановка: кто сущность, кто над ней, кто под ней, кто её
    использует и как.

ЧТО СТРОИТСЯ
    Узлы (обогащение уже созданных общим разбором, плюс недостающие):
      * тип:   `class | interface | struct | enum` + `qname` = `Пространство.Тип`;
      * член:  `method | property` + `qname` = `Пространство.Тип.Член`,
               `owner`, `ret`, `params`, `modifiers`, `member_kind`;
      * поле:  вид `property` с `member_kind="field"` (общий разбор поля
               пропускал: у `field_declaration` нет поля `name`, и имя не
               находилось вовсе — проверено вызовом грамматики).

    Рёбра (виды взяты из уже разрешённых в проекте, новых видов нет):
      * `extends`    тип → база или интерфейс (цель `@ext:cs:t:<qname>`);
      * `overrides`  член с `override` → член базы;
      * `calls`      член → член (получатель разрешён по типу);
      * `instantiates` член → тип (`new T()`);
      * `references` член → поле/свойство (props `access=read|write`) или тип,
                     использованный в сигнатуре (props `via=type`);
      * `contains` / `defines` — как у общего разбора.

ЧЕГО МОДУЛЬ НЕ ДЕЛАЕТ
    * Не выводит тип выражения. `var x = Get(); x.Foo()` остаётся связью по
      имени: тип `Get()` неизвестен, и выдавать догадку за факт нельзя.
      Такие вызовы уходят в общий резолвер имён с достоверностью 0,4.
    * Не разбирает поток данных между методами — это работа CPG, а не
      дерева. Сводка потока управления (`cf`) — СЧЁТЧИКИ узлов, а не
      блок-схема: она отвечает «сколько ветвлений и циклов», но не «какой
      путь выполнится».
    * Не разрешает цели между файлами сам: он оставляет адрес
      `@ext:cs:…`, а привязку делает индексатор по полному имени
      (`indexer._resolve_csharp_members`). Один проход по файлу не видит
      остальных файлов корпуса.

ИМЕНА УЗЛОВ ГРАММАТИКИ
    Все имена ниже проверены вызовом грамматики на реальных файлах корпуса
    (Source.15/Transposition.cs, синтетические образцы с вызовом, созданием
    объекта, присваиванием, `throw`, приведением), а не взяты из памяти.
"""

from __future__ import annotations

from .. import util
from .php_ast import EXT_PREFIX, EdgeRec, SymbolRec, TextRec

#: Префикс адреса цели, который разрешает индексатор по полному имени.
#: Живёт под общим `@ext:`, чтобы неразрешённая цель осталась ЗАГЛУШКОЙ, а не
#: ребром в никуда: проверка целостности считает такие рёбра дефектом.
CS_PREFIX = f"{EXT_PREFIX}cs:"

#: Объявления типов.
TYPE_NODES = {
    "class_declaration": "class",
    "struct_declaration": "struct",
    "interface_declaration": "interface",
    "record_declaration": "class",      # record struct уточняется по слову
    "enum_declaration": "enum",
}

#: Объявления членов, у которых есть имя и тело.
MEMBER_NODES = {
    "method_declaration": "method",
    "constructor_declaration": "method",
    "destructor_declaration": "method",
    "operator_declaration": "method",
    "conversion_operator_declaration": "method",
    "property_declaration": "property",
    "indexer_declaration": "property",
    "event_declaration": "property",
    "event_field_declaration": "property",
}

#: Узлы типов в позиции объявления переменной/параметра/возврата.
TYPE_EXPR_NODES = {
    "identifier", "predefined_type", "qualified_name", "generic_name",
    "nullable_type", "array_type", "pointer_type", "tuple_type",
    "scoped_type_identifier", "implicit_type",
}

#: Встроенные типы языка. Рёбра «использует тип» на них не ставятся: `int` и
#: `string` есть в любом файле, и связь с ними ничего не говорит о сущности,
#: зато добавляет в граф тысячи заглушек. Замер на первом прогоне: 33 ребра
#: `references` в файле из 27 символов, из них полезных — единицы.
BUILTIN_TYPES = frozenset({
    "int", "uint", "long", "ulong", "short", "ushort", "byte", "sbyte",
    "float", "double", "decimal", "bool", "char", "string", "object",
    "void", "dynamic", "var", "nint", "nuint",
})

#: Узлы потока управления для сводки.
CF_NODES = {
    "if_statement": "if",
    "for_statement": "for",
    "foreach_statement": "foreach",
    "while_statement": "while",
    "do_statement": "do",
    "switch_statement": "switch",
    "switch_expression": "switch",
    "try_statement": "try",
    "catch_clause": "catch",
    "throw_statement": "throw",
    "throw_expression": "throw",
    "return_statement": "return",
    "await_expression": "await",
    "lock_statement": "lock",
    "using_statement": "using",
}

_MODIFIER_WORDS = {
    "public", "private", "protected", "internal", "static", "readonly",
    "const", "virtual", "override", "abstract", "sealed", "async", "extern",
    "partial", "unsafe", "new", "required", "volatile", "ref",
}


def split_words(name: str) -> list[str]:
    """Разбиение идентификатора на слова — общая функция `util.split_words`.

    Обёртка оставлена, потому что имя функции уже используется в модуле; сама
    реализация живёт в `util`: она нужна ещё смысловому ключу чанка.
    """
    return util.split_words(name)


def type_text(node, data: bytes) -> str:
    """Имя типа из узла объявления: последний сегмент, без `?`, `[]`, аргументов.

    `System.Collections.Generic.List<Foo>?` → `List`. Полное имя здесь не
    нужно: в C# тип ищется по короткому имени внутри пространства имён, а
    длинная форма только мешала бы сопоставлению с объявлением.
    """
    if node is None:
        return ""
    text = data[node.start_byte:node.end_byte].decode("utf-8", errors="replace")
    text = text.strip()
    # Снимаем модификаторы, которые грамматика иногда кладёт в тот же узел.
    for word in ("ref ", "out ", "in ", "params ", "this ", "scoped ", "readonly "):
        if text.startswith(word):
            text = text[len(word):]
    # Аргументы обобщения и массивы не часть имени.
    for cut in ("<", "[", "?"):
        idx = text.find(cut)
        if idx > 0:
            text = text[:idx]
    text = text.strip().rstrip("*").strip()
    if "." in text:
        text = text.rsplit(".", 1)[-1]
    return text.strip()


def _modifiers(node, data: bytes) -> list[str]:
    out: list[str] = []
    for child in node.children:
        if child.type == "modifier":
            word = data[child.start_byte:child.end_byte].decode(
                "utf-8", errors="replace").strip()
            if word in _MODIFIER_WORDS:
                out.append(word)
    return out


class _Analyzer:
    """Один проход по файлу: таблицы типов и членов, затем тела."""

    def __init__(self, root, data: bytes, res, file_id: str) -> None:
        self.root = root
        self.data = data
        self.res = res
        self.file_id = file_id
        self.path = res.path

        # qname типа → описание
        self.types: dict[str, dict] = {}
        # короткое имя типа → [qname, ...] (для разрешения получателя)
        self.types_by_short: dict[str, list[str]] = {}
        # qname типа → {имя члена: {"qname","type","member_kind"}}
        self.members: dict[str, dict[str, dict]] = {}
        # node_id символа → SymbolRec (обогащение вместо дублирования)
        self.by_node_id: dict[str, SymbolRec] = {}
        # объявления членов: node → (owner_qname, имя, вид)
        self.member_nodes: list[tuple] = []
        # поля и свойства типа: qname → {имя: тип}
        self.slot_types: dict[str, dict[str, str]] = {}

    # ---------------- сбор ----------------

    def run(self) -> None:
        for sym in self.res.symbols:
            self.by_node_id[sym.node_id] = sym
        self._collect(self.root, namespace="", outer="")
        self._emit_types()
        self._emit_members()
        self._emit_docs()
        self._analyze_bodies()

    def _collect(self, node, namespace: str, outer: str) -> None:
        # `compilation_unit` обходится ПО ПОРЯДКУ: объявление
        # `namespace Demo;` (file-scoped) действует на все следующие за ним
        # объявления того же файла, а не только на своих детей (их у него
        # нет: типы — СОСЕДИ, а не потомки). Первая редакция рекурсии это
        # пропускала, и полное имя становилось `Policy.Current` без
        # пространства имён — замер на пробном корпусе.
        if node.type == "compilation_unit":
            current = namespace
            for child in node.children:
                if child.type == "file_scoped_namespace_declaration":
                    name_node = self._namespace_name(child)
                    ns = self._ns_text(name_node)
                    current = f"{namespace}.{ns}" if namespace and ns else (ns or namespace)
                    continue
                if child.type == "namespace_declaration":
                    self._collect(child, current, outer)
                    continue
                self._collect(child, current, outer)
            return
        if node.type == "file_scoped_namespace_declaration":
            # Действие объявлено выше, в обходе `compilation_unit`; здесь — на
            # случай, если грамматика вложит типы внутрь (тогда они — дети).
            name_node = self._namespace_name(node)
            ns = self._ns_text(name_node)
            prefix = f"{namespace}.{ns}" if namespace and ns else (ns or namespace)
            for child in node.children:
                if child.type in TYPE_NODES:
                    self._collect_type(child, prefix, "")
            return
        if node.type == "namespace_declaration":
            name_node = self._namespace_name(node)
            ns = self._ns_text(name_node)
            prefix = f"{namespace}.{ns}" if namespace and ns else (ns or namespace)
            body = node.child_by_field_name("body")
            for child in (body.children if body is not None else node.children):
                self._collect(child, prefix, outer)
            return
        if node.type in TYPE_NODES:
            self._collect_type(node, namespace, outer)
            return
        if node.type in ("using_directive", "declaration_list",
                         "global_statement", "extern_alias_directive"):
            for child in node.children:
                self._collect(child, namespace, outer)

    def _namespace_name(self, node):
        name_node = node.child_by_field_name("name")
        if name_node is None:
            for child in node.children:
                if child.type in ("identifier", "qualified_name"):
                    name_node = child
                    break
        return name_node

    def _ns_text(self, name_node) -> str:
        if name_node is None:
            return ""
        return self.data[name_node.start_byte:name_node.end_byte].decode(
            "utf-8", errors="replace").strip()

    def _collect_type(self, node, namespace: str, outer: str) -> None:
        name_node = node.child_by_field_name("name")
        if name_node is None:
            for child in node.children:
                if child.type == "identifier":
                    name_node = child
                    break
        if name_node is None:
            return
        name = self.data[name_node.start_byte:name_node.end_byte].decode(
            "utf-8", errors="replace").strip()
        if not name:
            return
        kind = TYPE_NODES.get(node.type, "class")
        if node.type == "record_declaration":
            head = self.data[node.start_byte:node.end_byte][:200].decode(
                "utf-8", errors="replace")
            if "struct" in head.replace("(", " ( ").split():
                kind = "struct"
        qname = f"{outer}.{name}" if outer else (f"{namespace}.{name}" if namespace else name)
        bases: list[tuple[str, int]] = []
        base_list = None
        for child in node.children:
            if child.type == "base_list":
                base_list = child
                break
        if base_list is not None:
            for child in base_list.children:
                if child.type in ("identifier", "qualified_name", "generic_name",
                                  "predefined_type"):
                    short = type_text(child, self.data)
                    if short and short != name:
                        bases.append((short, child.start_point[0] + 1))
        line = node.start_point[0] + 1
        modifiers = _modifiers(node, self.data)
        self.types[qname] = {
            "name": name, "qname": qname, "kind": kind, "bases": bases,
            "line": line, "end_line": node.end_point[0] + 1,
            "start_byte": node.start_byte, "end_byte": node.end_byte,
            "modifiers": modifiers, "node_id": self._node_id(kind, name, line),
            "namespace": namespace,
        }
        self.types_by_short.setdefault(name, []).append(qname)
        body = None
        for child in node.children:
            if child.type == "declaration_list":
                body = child
                break
        if body is None:
            return
        for child in body.children:
            if child.type in MEMBER_NODES:
                self._collect_member(child, qname)
            elif child.type == "field_declaration":
                self._collect_field(child, qname)
            elif child.type in TYPE_NODES:
                self._collect_type(child, namespace, qname)

    def _node_id(self, kind: str, name: str, line: int) -> str:
        return util.stable_id(kind, name, self.path, line)

    def _collect_member(self, node, owner: str) -> None:
        kind = MEMBER_NODES.get(node.type, "method")
        name = ""
        if node.type in ("indexer_declaration",):
            name = "this[]"
        else:
            name_node = node.child_by_field_name("name")
            if name_node is None:
                for child in node.children:
                    if child.type == "identifier":
                        name_node = child
                        break
            if name_node is not None:
                name = self.data[name_node.start_byte:name_node.end_byte].decode(
                    "utf-8", errors="replace").strip()
        if not name:
            return
        line = node.start_point[0] + 1
        qname = f"{owner}.{name}"
        ret = ""
        params: list[tuple[str, str]] = []
        # Возвращаемый тип: узел перед именем; у property — тип свойства.
        seen_name = False
        for child in node.children:
            if child is not None and child.type == "identifier" and \
                    self.data[child.start_byte:child.end_byte].decode(
                        "utf-8", errors="replace").strip() == name:
                seen_name = True
                continue
            if not seen_name and child.type in TYPE_EXPR_NODES and kind == "property":
                ret = type_text(child, self.data)
            elif not seen_name and child.type in TYPE_EXPR_NODES and not ret:
                ret = type_text(child, self.data)
            if child.type == "parameter_list":
                for p in child.children:
                    if p.type == "parameter":
                        pname = ""
                        ptype = ""
                        for pc in p.children:
                            if pc.type == "identifier":
                                if ptype == "" and pc == p.children[0]:
                                    ptype = type_text(pc, self.data)
                                else:
                                    pname = self.data[pc.start_byte:pc.end_byte].decode(
                                        "utf-8", errors="replace").strip()
                            elif pc.type in TYPE_EXPR_NODES and not ptype:
                                ptype = type_text(pc, self.data)
                        if pname:
                            params.append((ptype, pname))
        modifiers = _modifiers(node, self.data)
        self.members.setdefault(owner, {})[name] = {
            "qname": qname, "type": ret, "kind": kind,
            "member_kind": "field" if node.type == "event_field_declaration" else "member",
        }
        self.member_nodes.append((node, owner, name, kind, line, qname, ret, params,
                                  modifiers))

    def _collect_field(self, node, owner: str) -> None:
        ftype = ""
        modifiers = _modifiers(node, self.data)
        for child in node.children:
            if child.type == "variable_declaration":
                for vc in child.children:
                    if vc.type in TYPE_EXPR_NODES and not ftype:
                        ftype = type_text(vc, self.data)
                    elif vc.type == "variable_declarator":
                        name_node = None
                        for d in vc.children:
                            if d.type == "identifier":
                                name_node = d
                                break
                        if name_node is None:
                            continue
                        name = self.data[name_node.start_byte:name_node.end_byte].decode(
                            "utf-8", errors="replace").strip()
                        if not name:
                            continue
                        line = vc.start_point[0] + 1
                        qname = f"{owner}.{name}"
                        self.members.setdefault(owner, {})[name] = {
                            "qname": qname, "type": ftype, "kind": "property",
                            "member_kind": "field",
                        }
                        self.slot_types.setdefault(owner, {})[name] = ftype
                        self.member_nodes.append(
                            (vc, owner, name, "property", line, qname, ftype, [], modifiers))

    # ---------------- запись ----------------

    def _emit_types(self) -> None:
        for qname, info in self.types.items():
            node_id = info["node_id"]
            sym = self.by_node_id.get(node_id)
            props = {
                "lang": "csharp", "qname": qname, "namespace": info["namespace"],
                "modifiers": info["modifiers"],
                "bases": [b[0] for b in info["bases"]],
            }
            if sym is None:
                sym = SymbolRec(
                    node_id=node_id, kind=info["kind"], name=info["name"],
                    fqn=f"{self.path}:{info['name']}", start_line=info["line"],
                    end_line=info["end_line"], start_byte=info["start_byte"],
                    end_byte=info["end_byte"], signature=None, parent_fqn=None,
                    props=props,
                )
                self.res.symbols.append(sym)
                self.by_node_id[node_id] = sym
                self.res.edges.append(
                    EdgeRec(self.file_id, node_id, "defines", "stated", info["line"], 1.0))
            else:
                sym.props.update(props)
            for base, line in info["bases"]:
                # Вид ребра уточнит индексатор: если цель — интерфейс, ребро
                # станет `implements`. Здесь интерфейс от класса неотличим:
                # в другом файле может быть что угодно с таким же именем.
                self.res.edges.append(
                    EdgeRec(node_id, f"{CS_PREFIX}t:{base}", "extends", "derived",
                            line, 0.7, props={"base": base}))

    def _emit_members(self) -> None:
        for node, owner, name, kind, line, qname, ret, params, modifiers in self.member_nodes:
            node_id = self._node_id(kind, name, line)
            sym = self.by_node_id.get(node_id)
            props = {
                "lang": "csharp", "qname": qname, "owner": owner,
                "modifiers": modifiers,
                "member_kind": "field" if kind == "property" and
                               node.type in ("variable_declarator",) else "member",
            }
            if ret:
                props["ret"] = ret
            if params:
                props["params"] = [f"{t} {n}".strip() for t, n in params]
            if sym is None:
                sym = SymbolRec(
                    node_id=node_id, kind=kind, name=name,
                    fqn=f"{self.path}:{name}", start_line=line,
                    end_line=node.end_point[0] + 1, start_byte=node.start_byte,
                    end_byte=node.end_byte, signature=None,
                    parent_fqn=self.path, props=props,
                )
                self.res.symbols.append(sym)
                self.by_node_id[node_id] = sym
                self.res.edges.append(
                    EdgeRec(self.file_id, node_id, "contains", "stated", line, 1.0))
            else:
                sym.props.update(props)
            # `overrides`: база неизвестна на уровне файла — адрес несёт имя
            # базы и члена, привязку делает индексатор.
            if "override" in modifiers:
                for base, _line in self.types.get(owner, {}).get("bases", []):
                    self.res.edges.append(
                        EdgeRec(node_id, f"{CS_PREFIX}m:{base}.{name}", "overrides",
                                "derived", line, 0.7,
                                props={"member": name, "base": base}))
            # Использованные в сигнатуре типы: параметры, возврат, тип поля.
            # Встроенные типы пропускаются: `int` не сущность корпуса.
            used = {ret} | {t for t, _n in params}
            for t in sorted(x for x in used if x and x not in BUILTIN_TYPES):
                self.res.edges.append(
                    EdgeRec(node_id, f"{CS_PREFIX}t:{t}", "references", "derived",
                            line, 0.5, props={"via": "type"}))

    def _emit_docs(self) -> None:
        """Doc-комментарий члена/типа — отдельным текстом и в свойствах.

        Зачем. Русская формулировка не содержит идентификатора: «политика
        разряда» не совпадает с `DischargePolicy` ни одним словом. Если у
        сущности есть описание (`/// <summary>`), оно и есть мост между
        словами и именем. Замер 30.11.2026: два из трёх `search` промахнулись
        именно так.

        Комментарий пишется видом `docblock` намеренно: `op_symbol` уже умеет
        привязывать docblock к символу по позиции, и второй механизм не нужен.
        """
        for node, _owner, name, kind, line, qname, *_rest in self.member_nodes:
            doc, start, end = self._doc_above(node, line)
            if not doc:
                continue
            node_id = self._node_id(kind, name, line)
            sym = self.by_node_id.get(node_id)
            if sym is not None:
                sym.props["doc"] = doc["head"]
            self.res.texts.append(
                TextRec(
                    chunk_id=util.stable_id("doc", self.path, qname, start),
                    owner_node_id=node_id, start_line=start, end_line=end,
                    text_kind="docblock", raw=doc["raw"],
                )
            )
        for qname, info in self.types.items():
            doc, start, end = self._doc_above_node(info["start_byte"], info["line"])
            if not doc:
                continue
            sym = self.by_node_id.get(info["node_id"])
            if sym is not None:
                sym.props["doc"] = doc["head"]
            self.res.texts.append(
                TextRec(
                    chunk_id=util.stable_id("doc", self.path, qname, start),
                    owner_node_id=info["node_id"], start_line=start, end_line=end,
                    text_kind="docblock", raw=doc["raw"],
                )
            )

    def _doc_above(self, node, line: int) -> tuple[dict | None, int, int]:
        return self._doc_above_node(node.start_byte, line)

    def _doc_above_node(self, start_byte: int, line: int) -> tuple[dict | None, int, int]:
        """Собрать комментарии непосредственно над объявлением (по строкам)."""
        text = self.data[:start_byte].decode("utf-8", errors="replace")
        lines = text.split("\n")
        # Последняя строка перед объявлением — отступ; идём вверх, пока
        # строки начинаются с комментария.
        idx = len(lines) - 2
        picked: list[str] = []
        while idx >= 0:
            raw = lines[idx].strip()
            if not raw:
                break
            if raw.startswith("///") or raw.startswith("//") or raw.startswith("/*") \
                    or raw.startswith("*") or raw.endswith("*/"):
                picked.append(raw)
                idx -= 1
                continue
            break
        if not picked:
            return None, 0, 0
        picked.reverse()
        start = max(1, line - len(picked))
        cleaned = []
        for raw in picked:
            s = raw
            for mark in ("///", "//", "/*", "*/", "*"):
                if s.startswith(mark):
                    s = s[len(mark):]
            s = s.strip()
            # Теги XML-документации: оставляем текст, убираем разметку.
            for tag, repl in (("<summary>", ""), ("</summary>", ""),
                              ("<param name=\"", "param "), ("</param>", ""),
                              ("<returns>", "returns "), ("</returns>", ""),
                              ("<remarks>", ""), ("</remarks>", "")):
                s = s.replace(tag, repl)
            s = s.replace('">', " ").strip()
            if s:
                cleaned.append(s)
        if not cleaned:
            return None, 0, 0
        full = "\n".join(cleaned)
        head = " ".join(cleaned)[:200]
        return {"raw": full[:1200], "head": head}, start, max(start, line - 1)

    # ---------------- тела ----------------

    def _analyze_bodies(self) -> None:
        for node, owner, name, kind, line, _qname, _ret, params, _modifiers in self.member_nodes:
            body = None
            for child in node.children:
                if child.type in ("block", "arrow_expression_clause",
                                  "accessor_list", "constructor_declaration"):
                    body = child
                    break
            if body is None and node.type in ("property_declaration", "indexer_declaration"):
                body = node
            if body is None:
                continue
            node_id = self._node_id(kind, name, line)
            scope: dict[str, str] = {}
            for ptype, pname in params:
                if pname:
                    scope[pname] = ptype
            self._collect_locals(body, scope)
            self._walk_body(body, owner, node_id, scope)
        # Инициализаторы полей: `new Foo()` в объявлении — тоже создание.
        for node, owner, name, kind, line, _qname, _ret, _params, _modifiers in self.member_nodes:
            if node.type != "variable_declarator":
                continue
            node_id = self._node_id(kind, name, line)
            self._walk_body(node, owner, node_id, {})

    def _collect_locals(self, node, scope: dict[str, str]) -> None:
        if node.type in ("local_declaration_statement",):
            for child in node.children:
                if child.type == "variable_declaration":
                    self._declare(child, scope)
            return
        if node.type in ("for_statement", "using_statement", "fixed_statement"):
            for child in node.children:
                if child.type == "variable_declaration":
                    self._declare(child, scope)
        if node.type in ("declaration_expression", "declaration_pattern"):
            self._declare(node, scope)
        if node.type in ("catch_declaration",):
            self._declare(node, scope)
        if node.type == "foreach_statement":
            # `foreach (string paragraph in ...)`: переменная объявлена прямо
            # в заголовке, а не variable_declaration; без этого её тип терялся,
            # и `paragraph.Split(...)` уходил в @ext:method:Split (замер
            # MD.Viewer: 31 ребро).
            kids = list(node.children)
            for i, child in enumerate(kids[:-1]):
                if child.type in TYPE_EXPR_NODES:
                    nxt = kids[i + 1]
                    if nxt.type == "identifier":
                        tname = type_text(child, self.data)
                        vname = self.data[nxt.start_byte:nxt.end_byte].decode(
                            "utf-8", errors="replace").strip()
                        if vname and tname and tname != "var":
                            scope[vname] = tname
                    break
        for child in node.children:
            self._collect_locals(child, scope)

    def _declare(self, node, scope: dict[str, str]) -> None:
        tname = ""
        for child in node.children:
            if child.type in TYPE_EXPR_NODES and not tname:
                tname = type_text(child, self.data)
            elif child.type == "variable_declarator":
                name_node = None
                for d in child.children:
                    if d.type == "identifier":
                        name_node = d
                        break
                if name_node is not None and tname:
                    vname = self.data[name_node.start_byte:name_node.end_byte].decode(
                        "utf-8", errors="replace").strip()
                    if vname and tname != "var":
                        scope[vname] = tname
                # `var x = new Foo()` — тип известен по созданию.
                if tname in ("", "var") and name_node is not None:
                    for d in child.children:
                        if d.type == "object_creation_expression":
                            ctype = self._created_type(d)
                            if ctype:
                                vname = self.data[
                                    name_node.start_byte:name_node.end_byte
                                ].decode("utf-8", errors="replace").strip()
                                if vname:
                                    scope[vname] = ctype
            elif child.type == "identifier" and tname:
                vname = self.data[child.start_byte:child.end_byte].decode(
                    "utf-8", errors="replace").strip()
                if vname:
                    scope[vname] = tname

    def _created_type(self, node) -> str:
        for child in node.children:
            if child.type in ("identifier", "qualified_name", "generic_name",
                              "predefined_type"):
                return type_text(child, self.data)
        return ""

    def _receiver_type(self, expr, owner: str, scope: dict[str, str]) -> str:
        """Тип получателя вызова — насколько он известен без вывода типов."""
        if expr is None:
            return owner
        t = expr.type
        if t == "this_expression":
            return owner
        if t == "base_expression":
            bases = self.types.get(owner, {}).get("bases", [])
            return bases[0][0] if bases else ""
        if t == "identifier":
            name = self.data[expr.start_byte:expr.end_byte].decode(
                "utf-8", errors="replace").strip()
            if name in scope:
                return scope[name]
            # Поле или свойство этого типа.
            slot = self.slot_types.get(owner, {}).get(name)
            if slot:
                return slot
            member = self.members.get(owner, {}).get(name)
            if member is not None and member.get("type"):
                return member["type"]
            # Имя типа: статический вызов `Helper.Run()`.
            if name in self.types_by_short or name in self.types:
                return name
            return ""
        if t in ("member_access_expression", "conditional_access_expression"):
            # `this.поле.Метод(...)`, `ctx.G.DrawString(...)`: тип поля/свойства
            # выводится из объявления члена его типа. Цепочка `ctx.G` раньше
            # давала пустой тип, и вызов уходил в @ext:method:DrawString.
            parts = [c for c in expr.children if c.type in ("identifier", "generic_name")]
            base_expr = expr.children[0] if expr.children else None
            if parts and base_expr is not None:
                nm = self.data[parts[-1].start_byte:parts[-1].end_byte].decode(
                    "utf-8", errors="replace").strip()
                btype = self._receiver_type(base_expr, owner, scope)
                if btype and nm:
                    mt = self._member_type(btype, nm)
                    if mt:
                        return mt
                    # База известна, а член — нет (объявлен в другом файле или
                    # тип внешний: `ctx.G.DrawString`, где PaintContext из
                    # соседнего файла). Возвращаем маркер «член неизвестен»:
                    # вызов не должен попадать в поиск по одному имени метода
                    # и приклеиваться к чужому одноимённому методу корпуса.
                    if not btype.startswith("~"):
                        return "~"
            for child in expr.children:
                if child.type == "object_creation_expression":
                    return self._created_type(child)
                if child.type == "cast_expression":
                    for cc in child.children:
                        if cc.type in TYPE_EXPR_NODES:
                            return type_text(cc, self.data)
            return ""
        if t == "invocation_expression":
            # `Сделать().Метод(...)`: тип результата — возвращаемый тип метода
            # этого же типа, если он объявлен в файле.
            func = None
            for child in expr.children:
                if child.type in ("identifier", "member_access_expression",
                                  "generic_name", "qualified_name"):
                    func = child
                    break
            mname = ""
            if func is not None:
                if func.type == "identifier":
                    mname = self.data[func.start_byte:func.end_byte].decode(
                        "utf-8", errors="replace").strip()
                else:
                    ids = [c for c in func.children if c.type == "identifier"]
                    if ids:
                        mname = self.data[ids[-1].start_byte:ids[-1].end_byte].decode(
                            "utf-8", errors="replace").strip()
            if mname:
                member = self.members.get(owner, {}).get(mname)
                if member is not None and member.get("type"):
                    return member["type"]
            for child in expr.children:
                if child.type == "object_creation_expression":
                    return self._created_type(child)
            return ""
        if t == "object_creation_expression":
            return self._created_type(expr)
        if t == "cast_expression":
            for cc in expr.children:
                if cc.type in TYPE_EXPR_NODES:
                    return type_text(cc, self.data)
            return ""
        if t in ("predefined_type", "qualified_name", "generic_name"):
            return type_text(expr, self.data)
        return ""

    @staticmethod
    def _base_type(rtype: str) -> str:
        """Имя типа без дженерик-аргументов и `?`: `List<string>?` → `List`."""
        return str(rtype or "").split("<", 1)[0].strip().rstrip("?").strip()

    def _member_type(self, owner_type: str, name: str) -> str:
        """Тип члена `name` у типа `owner_type` (короткое имя или полное qname)."""
        owner_type = str(owner_type or "").strip()
        if not owner_type:
            return ""
        short = owner_type.rsplit(".", 1)[-1]
        keys: list[str] = []
        if owner_type in self.members or owner_type in self.slot_types:
            keys.append(owner_type)
        for q in (self.types_by_short.get(short) or []):
            if q not in keys:
                keys.append(q)
        for key in keys:
            member = (self.members.get(key) or {}).get(name)
            if member is not None and member.get("type"):
                return str(member["type"])
            slot = (self.slot_types.get(key) or {}).get(name)
            if slot:
                return str(slot)
        return ""

    def _call_target(self, func, owner: str, scope: dict[str, str]) -> tuple[str, str]:
        """Куда идёт вызов: (адрес цели, короткое имя)."""
        if func is None:
            return "", ""
        if func.type == "identifier":
            name = self.data[func.start_byte:func.end_byte].decode(
                "utf-8", errors="replace").strip()
            # Свой метод этого типа — цель известна на уровне файла.
            if name in self.members.get(owner, {}):
                return f"{CS_PREFIX}m:{owner}.{name}", name
            return f"{CS_PREFIX}m:{owner}.{name}", name
        if func.type in ("member_access_expression", "conditional_access_expression"):
            parts = [c for c in func.children if c.type in (
                "identifier", "this_expression", "base_expression",
                "invocation_expression", "object_creation_expression",
                "member_access_expression", "generic_name",
                # `string.Join`, `int.TryParse`, `char.IsLetter`: в грамматике
                # это predefined_type, а не identifier; без него получатель
                # терялся и вызов уходил в @ext:method:string.Join (замер
                # MD.Viewer: 56+45+41+38+27+38+20+19+18 рёбер).
                "predefined_type", "qualified_name")]
            if len(parts) < 2:
                name = self.data[func.start_byte:func.end_byte].decode(
                    "utf-8", errors="replace").strip()
                return f"{EXT_PREFIX}method:{name}", name
            recv, name_node = parts[0], parts[-1]
            name = self.data[name_node.start_byte:name_node.end_byte].decode(
                "utf-8", errors="replace").strip()
            rtype = self._receiver_type(recv, owner, scope)
            if not rtype and recv.type == "identifier":
                # `DischargePolicy.DischargeCurrent(...)`: получатель — имя
                # типа, объявленного в ДРУГОМ файле. На уровне файла его нет
                # в таблице, но запись с заглавной буквы — это имя типа, а не
                # переменной (соглашение C#), и цель `Тип.Член` разрешит
                # индексатор. Без этого все статические вызовы уходили в
                # связь по имени с достоверностью 0,4: замер 09.12.2026 —
                # `callers DischargeCurrent` отвечал stated=0 при семи живых
                # вызовах в соседнем файле.
                raw = self.data[recv.start_byte:recv.end_byte].decode(
                    "utf-8", errors="replace").strip()
                if raw[:1].isupper() or raw in BUILTIN_TYPES:
                    rtype = raw
            if rtype == "~":
                # Получатель — член типа, объявленного не в этом файле: цель
                # внешняя, по одному имени метода не угадывается.
                return f"{CS_PREFIX}ext:member.{name}", name
            if rtype:
                # Вызов на встроенном типе (`string.Trim`, `char.IsWhiteSpace`)
                # — это BCL, а не метод корпуса. Раньше такой получатель давал
                # `@ext:method:Trim`, и резолвер имён искал одноимённые методы
                # корпуса (замер MD.Viewer: 2031 «неоднозначных» ребра — почти
                # всё `StartsWith`/`Trim`/`Parse`/`string.Join`). Помечаем
                # целью `@ext:cs:ext:builtin.<тип>.<член>`: резолвер имён её не
                # трогает, а `_resolve_csharp_members` не находит в корпусе и
                # оставляет заглушкой, не считая «неоднозначностью метода».
                base = self._base_type(rtype)
                if base in BUILTIN_TYPES:
                    return f"{CS_PREFIX}ext:builtin.{base}.{name}", name
                return f"{CS_PREFIX}m:{rtype}.{name}", name
            return f"{EXT_PREFIX}method:{name}", name
        if func.type in ("generic_name", "qualified_name", "predefined_type"):
            name = type_text(func, self.data)
            return f"{CS_PREFIX}m:{owner}.{name}", name
        text = self.data[func.start_byte:func.end_byte].decode(
            "utf-8", errors="replace").strip()
        return f"{EXT_PREFIX}method:{text}", text

    def _emit_call(self, container: str, target: str, name: str, line: int) -> None:
        if target.startswith(f"{CS_PREFIX}m:") or target.startswith(f"{CS_PREFIX}t:"):
            self.res.edges.append(
                EdgeRec(container, target, "calls", "derived", line, 0.7,
                        props={"callee": name}))
        else:
            self.res.edges.append(
                EdgeRec(container, target, "calls", "derived", line, 0.4,
                        props={"callee": name}))

    def _walk_body(self, node, owner: str, container: str, scope: dict[str, str]) -> None:
        t = node.type
        if t == "invocation_expression":
            func = None
            for child in node.children:
                if child.type in ("identifier", "member_access_expression",
                                  "conditional_access_expression", "generic_name",
                                  "qualified_name", "predefined_type"):
                    func = child
                    break
            target, name = self._call_target(func, owner, scope)
            if target and name:
                line = node.start_point[0] + 1
                # Свой метод того же файла — доказанный вызов, а не вывод.
                if target.startswith(f"{CS_PREFIX}m:{owner}.") and \
                        name in self.members.get(owner, {}):
                    self.res.edges.append(
                        EdgeRec(container, target, "calls", "derived", line, 0.9,
                                props={"callee": name}))
                else:
                    self._emit_call(container, target, name, line)
        elif t == "object_creation_expression":
            ctype = self._created_type(node)
            if ctype:
                self.res.edges.append(
                    EdgeRec(container, f"{CS_PREFIX}t:{ctype}", "instantiates",
                            "derived", node.start_point[0] + 1, 0.7,
                            props={"type": ctype}))
        elif t == "assignment_expression":
            self._field_access(node, owner, container, scope, write=True)
        elif t in ("identifier", "member_access_expression"):
            self._slot_read(node, owner, container, scope)
        elif t == "throw_statement" or t == "throw_expression":
            for child in node.children:
                if child.type == "object_creation_expression":
                    ctype = self._created_type(child)
                    if ctype:
                        self.res.edges.append(
                            EdgeRec(container, f"{CS_PREFIX}t:{ctype}", "references",
                                    "derived", node.start_point[0] + 1, 0.5,
                                    props={"via": "throws", "type": ctype}))
        for child in node.children:
            self._walk_body(child, owner, container, scope)

    def _slot_read(self, node, owner: str, container: str,
                   scope: dict[str, str]) -> None:
        """Обращение к полю/свойству этого типа — ребро `references` с `access=read`.

        Только поля СВОЕГО типа: обращение к чужим полям без вывода типов
        неизвестно, и связь была бы выдуманной. Левый край присваивания
        пропускается: он уже учтён как запись, и «и читает, и пишет» на
        одном и том же адресе — двойной факт.
        """
        slots = self.slot_types.get(owner, {})
        if not slots:
            return
        name = ""
        if node.type == "identifier":
            parent = getattr(node, "parent", None)
            if parent is not None and parent.type == "assignment_expression" \
                    and parent.children and parent.children[0] is node:
                return
            # `this.P`: обращение разбирает ветка `member_access_expression`,
            # и второе ребро на тот же адрес было бы повтором.
            if parent is not None and parent.type in (
                    "member_access_expression", "conditional_access_expression"):
                return
            name = self.data[node.start_byte:node.end_byte].decode(
                "utf-8", errors="replace").strip()
        else:
            parts = [c for c in node.children if c.type in (
                "identifier", "this_expression", "base_expression")]
            if len(parts) < 2 or parts[0].type not in ("this_expression", "base_expression"):
                return
            parent = getattr(node, "parent", None)
            if parent is not None and parent.type == "assignment_expression" \
                    and parent.children and parent.children[0] is node:
                return
            name = self.data[parts[-1].start_byte:parts[-1].end_byte].decode(
                "utf-8", errors="replace").strip()
        if not name or name not in slots:
            return
        self.res.edges.append(
            EdgeRec(container, f"{CS_PREFIX}s:{owner}.{name}", "references",
                    "derived", node.start_point[0] + 1, 0.8,
                    props={"access": "read", "slot": name}))

    def _field_access(self, node, owner: str, container: str,
                      scope: dict[str, str], write: bool) -> None:
        """Левый край присваивания → ребро `references` с видом доступа.

        Учтены три формы записи: `field = …`, `this.field = …` и
        `field[i] = …` (элемент массива/словаря). Третья — не редкость в
        расчётах, и без неё запись в таблицу коэффициентов оставалась незаметной
        (замер на образце: запись `_factors[0] = capacity` не попадала в граф,
        хотя чтение того же поля попадало).
        """
        lhs = node.children[0] if node.children else None
        if lhs is None:
            return
        if lhs.type == "element_access_expression":
            lhs = lhs.children[0] if lhs.children else None
            if lhs is None:
                return
        names: list[str] = []
        if lhs.type == "identifier":
            names.append(self.data[lhs.start_byte:lhs.end_byte].decode(
                "utf-8", errors="replace").strip())
        elif lhs.type == "member_access_expression":
            parts = [c for c in lhs.children if c.type in (
                "identifier", "this_expression", "base_expression")]
            if len(parts) >= 2:
                recv = parts[0]
                nm = self.data[parts[-1].start_byte:parts[-1].end_byte].decode(
                    "utf-8", errors="replace").strip()
                if recv.type in ("this_expression", "base_expression"):
                    names.append(nm)
        for nm in names:
            if nm in self.slot_types.get(owner, {}) or nm in self.members.get(owner, {}):
                self.res.edges.append(
                    EdgeRec(container, f"{CS_PREFIX}s:{owner}.{nm}", "references",
                            "derived", node.start_point[0] + 1, 0.8,
                            props={"access": "write" if write else "read",
                                   "slot": nm}))


def analyze(root, data: bytes, res, file_id: str) -> dict:
    """Обогатить извлечение C# семантикой. Возвращает сводку для отчёта."""
    an = _Analyzer(root, data, res, file_id)
    an.run()
    an._emit_cf_stats()
    return {
        "types": len(an.types),
        "members": sum(len(v) for v in an.members.values()),
    }


def _emit_cf_stats(self) -> None:
    """Сводка потока управления по каждому члену — счётчики, не блок-схема."""
    for node, _owner, name, kind, line, _qname, _ret, _params, _modifiers in self.member_nodes:
        cf: dict[str, int] = {}
        throws: list[str] = []
        for child in node.children:
            if child.type not in ("block", "arrow_expression_clause"):
                continue
            stack = [child]
            while stack:
                cur = stack.pop()
                label = CF_NODES.get(cur.type)
                if label:
                    cf[label] = cf.get(label, 0) + 1
                if cur.type in ("throw_statement", "throw_expression"):
                    for cc in cur.children:
                        if cc.type == "object_creation_expression":
                            ctype = self._created_type(cc)
                            if ctype and ctype not in throws:
                                throws.append(ctype)
                stack.extend(cur.children)
        if not cf:
            continue
        node_id = self._node_id(kind, name, line)
        sym = self.by_node_id.get(node_id)
        if sym is None:
            continue
        sym.props["cf"] = dict(sorted(cf.items()))
        if throws:
            sym.props["throws"] = throws


_Analyzer._emit_cf_stats = _emit_cf_stats
