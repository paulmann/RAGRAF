"""Аудит отказа: попал ли запрещённый объект в model-visible текст.

Карточка `denied-name-reached-prompt-audit` (Reddit, 2026-12-17) просит для
каждого отказа по области/запрету писать два поля: унифицированный результат
отказа (не раскрывающий существование объекта) и булево «имя запрещённого
объекта встречается в model-visible тексте» — вопросе, собранном промпте,
схеме, примерах. Два поля вместе показывают, где утечка: в пайплайне или в
самом вопросе пользователя.

Границы. В модели фактов RAGRAF поля `scope` ещё нет (`fact-scope-isolation`,
`fact-quarantine` — planned), поэтому здесь минимальный слой поверх уже
существующих отказов: конверт `refused` (издание/возможность/факт) и текст
ошибки. Имя запрещённого объекта берётся из `refused.feature`,
`refused.operation` или `refused.scope`, если он появится; значения и
свободный текст в журнал не пишутся — только унифицированный код и 0/1/NULL.
"""

from __future__ import annotations

import re

#: Унифицированные коды отказа в журнале: не раскрывают, существует ли объект
#: (в отличие от `EditionRefusal: feature ...` в ответе пользователю).
REFUSAL_EDITION = "edition_denied"
REFUSAL_FEATURE = "feature_unavailable"
REFUSAL_SCOPE = "scope_denied"
REFUSAL_FACT = "fact_refused"

_FACT_RE = re.compile(r"^FactError:\s*([a-z][a-z0-9_]*):")


def _texts(surface_map: dict[str, str] | None) -> dict[str, str]:
    return {str(k): str(v or "") for k, v in (surface_map or {}).items() if str(v or "")}


def forbidden_names(refused: dict | None, error: str = "",
                    extra_names: list[str] | None = None) -> list[str]:
    """Имена запрещённых объектов, о которых говорит отказ.

    Из `refused` берутся `scope`, `feature`, `operation`; из текста ошибки
    вида `EditionRefusal`/`FeatureUnavailable` — имя возможности, если оно
    названо. Возвращаются только имена, не значения и не причины.
    """
    names: list[str] = []
    if isinstance(refused, dict):
        for key in ("scope", "feature", "operation"):
            value = str(refused.get(key) or "").strip()
            if value and value not in names:
                names.append(value)
    text = str(error or "")
    for prefix in ("FeatureUnavailable:", "EditionRefusal:"):
        if text.startswith(prefix):
            detail = text[len(prefix):].strip()
            for token in re.findall(r"[A-Za-z][A-Za-z0-9_.-]{2,}", detail):
                if token.lower() not in ("feature", "edition", "requires", "operation",
                                         "module", "модуля"):
                    if token not in names:
                        names.append(token)
    for value in extra_names or []:
        name = str(value or "").strip()
        if name and name not in names:
            names.append(name)
    return names


def name_in_model_text(denied_names: list[str],
                       surfaces: dict[str, str] | None) -> dict:
    """Найти запрещённые имена в model-visible тексте.

    `surfaces` — карта «место → текст»: `question`, `prompt`, `schema`,
    `examples`, `error`. Сравнение регистронезависимое. Возвращает булево
    `reached`, список мест и число срабатываний; сами имена не включаются в
    результат журнала (журнал не должен становиться вторым каналом утечки),
    но в ответе этой функции они есть в поле `matched_names` для теста/аудита.
    """
    names = [str(n).strip() for n in (denied_names or []) if str(n).strip()]
    found: list[str] = []
    matched_names: list[str] = []
    if names:
        for where, text in _texts(surfaces).items():
            low = text.lower()
            for name in names:
                if name.lower() in low:
                    if where not in found:
                        found.append(where)
                    if name not in matched_names:
                        matched_names.append(name)
    return {
        "reached": bool(found),
        "surfaces": found,
        "matched_names": matched_names,
        "match_count": len(matched_names),
    }


def unified_refusal_code(data: dict | None, error: str = "") -> str:
    """Унифицированный код отказа из конверта или текста ошибки.

    `refused.code` имеет приоритет (факты уже кладут туда машинный код).
    Иначе различаем издание, отсутствующую возможность и область видимости;
    для FactError берём его код. Пустая строка — это не отказ.
    """
    if isinstance(data, dict):
        refused = data.get("refused")
        if isinstance(refused, dict):
            code = str(refused.get("code") or "").strip()
            if code:
                return code
            if refused.get("scope"):
                return REFUSAL_SCOPE
            if refused.get("requires_edition") or refused.get("edition"):
                return REFUSAL_EDITION
            if refused.get("feature") or refused.get("module"):
                return REFUSAL_FEATURE
    text = str(error or "").strip()
    if text:
        if text.startswith("EditionRefusal:"):
            return REFUSAL_EDITION
        if text.startswith("FeatureUnavailable:"):
            return REFUSAL_FEATURE
        matched = _FACT_RE.match(text)
        if matched:
            return matched.group(1)
    if isinstance(data, dict) and isinstance(data.get("refused"), dict) and data["refused"]:
        return REFUSAL_FACT
    return ""


def analyze_refusal(data: dict | None, error: str = "", *,
                    question: str = "", prompt: str = "",
                    schema_text: str = "", examples_text: str = "",
                    extra_names: list[str] | None = None) -> dict:
    """Два поля записи отказа: код и «имя попало в model-visible текст».

    `question` — первичный аргумент вызова (вопрос/запрос), `prompt` —
    собранный промпт или его след (`served_context`), `schema_text` и
    `examples_text` — схема/примеры, если слой их видит. Если имён нет
    (отказ без объекта), второе поле — `None`: «не измерялось», а не 0.
    """
    code = unified_refusal_code(data, error)
    if not code:
        return {"refusal_code": "", "refused_name_in_prompt": None,
                "surfaces": [], "checked_names": 0}
    refused = data.get("refused") if isinstance(data, dict) else None
    names = forbidden_names(refused if isinstance(refused, dict) else None,
                            error, extra_names)
    # У фактов код ошибки может совпасть с именем запрещённого объекта
    # (например, `scope_denied`); проверяем и его, и поле scope.
    if code and code not in names and isinstance(refused, dict) and refused.get("scope"):
        names.append(code)
    surfaces = {"question": question, "prompt": prompt,
                "schema": schema_text, "examples": examples_text}
    audit = name_in_model_text(names, surfaces)
    return {
        "refusal_code": code,
        "refused_name_in_prompt": (1 if audit["reached"] else 0) if names else None,
        "surfaces": audit["surfaces"],
        "checked_names": len(names),
    }
