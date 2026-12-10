"""Краткий вид ответа: убрать книжку учёта, не тронув факты (общий для каналов).

Зачем отдельный модуль. Режим `brief` родился в MCP-сервере, где клиент
показывает модели ТОЛЬКО текстовые блоки, и замеренные размеры ответов были
расточительны: `catalog` ≈ 10,3 КБ, `index_status` ≈ 3,4 КБ. Но политика
проекта — «CLI первым», и обещание «оба канала возвращают одно и то же»
ломается, если дешёвый режим есть только у одного из них: агент, работающий
через терминал, платит полную книжку учёта за тот же факт.

Правило одно и то же в обоих каналах (`src/ragraf/brief.py`):

  * ФАКТЫ не удаляются ни при каком режиме: ссылки `path:line`, найденные
    символы, строки схемы, шаги обхода. Ради них операция и вызывается.
  * Убирается книжка учёта: суммы контрольных сумм во `freshness`,
    подробности журнала расхождений, хвост предупреждений, длинный список
    записей реестра.
  * Что именно выброшено — перечислено в поле `brief_omitted`: «короткий
    ответ» не должен превращаться в «ответ, о котором нельзя сказать, что из
    него выбросили».
"""

from __future__ import annotations

#: Сколько записей реестра и предупреждений остаётся в кратком виде.
KEEP_ENTRIES = 10
KEEP_WARNINGS = 3


def brief_view(data: dict) -> dict:
    """Вернуть копию ответа без служебной части; факты остаются на месте."""
    if not isinstance(data, dict):
        return data
    out = dict(data)
    omitted: list[str] = []

    fresh = out.get("freshness")
    if isinstance(fresh, dict):
        keep = ("checked", "stale", "changed_since_index", "index_present",
                "rev_id", "reindexed", "from_cache", "reindex_mode",
                "reindex_rev")
        reduced = {k: fresh.get(k) for k in keep if k in fresh}
        dropped = sorted(k for k in fresh if k not in keep)
        if dropped:
            omitted.append("freshness." + ",freshness.".join(dropped))
        out["freshness"] = reduced

    warnings = out.get("stale_warnings")
    if isinstance(warnings, list) and len(warnings) > KEEP_WARNINGS:
        out["stale_warnings"] = warnings[:KEEP_WARNINGS]
        out["stale_warnings_omitted"] = len(warnings) - KEEP_WARNINGS
        omitted.append(f"stale_warnings[{KEEP_WARNINGS}:]")

    drift = out.get("drift")
    if isinstance(drift, dict):
        keep_drift = ("entries", "files", "harmless")
        reduced_drift = {k: drift.get(k) for k in keep_drift if k in drift}
        if len(reduced_drift) != len(drift):
            omitted.append("drift:подробности")
        out["drift"] = reduced_drift

    res = out.get("result")
    if isinstance(res, dict) and isinstance(res.get("entries"), list):
        # Реестр разработок: строки реестра — не факты о коде. В кратком
        # ответе достаточно состояния каждой разработки.
        res = dict(res)
        total = len(res["entries"])
        if total > KEEP_ENTRIES:
            res["entries"] = res["entries"][:KEEP_ENTRIES]
            res["entries_omitted"] = total - KEEP_ENTRIES
            omitted.append(f"result.entries[{KEEP_ENTRIES}:] из {total}")
        out["result"] = res

    corpus = out.get("corpus")
    if isinstance(corpus, dict):
        keep_corpus = ("category", "root", "source", "confirmed", "mismatch")
        out["corpus"] = {k: corpus.get(k) for k in keep_corpus if k in corpus}

    out["brief"] = True
    out["brief_omitted"] = omitted
    return out
