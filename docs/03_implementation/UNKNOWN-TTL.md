# TTL и состояния unknown/stale: проверка применимости (unknown-ttl-escalates-not-resolves)

Карточка 14j `unknown-ttl-escalates-not-resolves` (7/10, planned rev 2).
Проверка применимости 28.12.2026: кода не добавлялось — правило уже выполнено
по построению, а сущностей, которых карточка запрещает, в модели фактов нет.

## Что проверено (факты с `файл:строка`)

| Что | Где | Факт |
|---|---|---|
| состояния проверки записи | `src/ragraf/facts.py:73` | `REVIEW_STATES = ("pending", "active", "rejected")` — `unknown`/`resolved` в модели НЕТ |
| TTL-классы | `src/ragraf/facts.py:63` | `TTL_CLASSES` (identity 0, topic 90, stance 180, tone 14, link 365, rule 0); истечение задаёт `expires_at` (`:1171`) |
| признак истечения | `src/ragraf/facts.py:1867` | `expired = expires_at <= now`; это флаг чтения, не состояние записи |
| что делает recall | `src/ragraf/facts.py:2858-2861` | истёкшие скрываются и считаются в `expired_hidden`; строка не удаляется и `review_state` не меняется |
| свежесть источника | `src/ragraf/facts.py:2571-2609` | `SOURCE_STALE/FRESH/UNKNOWN`; `source_staleness` пересчитывается от mtime файла-источника и `stated_at`, TTL в нём не участвует; `None` — «не доказано» с причиной |
| неизвестность источника | `src/ragraf/facts.py:1834-1869` | `stale: None` + `stale_reason` остаётся `None` и после истечения TTL (проба ниже) |

## Проба 28.12.2026

Факт `source_kind=stated`, внешний URL (свежесть не проверяется → `stale=None`),
`ttl_days=1`; чтение через 2 суток:

```
recall after ttl: total 0 expired_hidden 1
include_expired: expired True review_state active stale None
stale_reason: внешний источник (URL): свежесть не проверяется
```

Истечение TTL: (1) не переводит строку в `resolved` — такого состояния нет;
(2) не делает `stale` свежим — `stale` не зависит от TTL и пересчитывается от
источника; (3) не меняет `review_state` — строка остаётся `active` с
`expired=true`, скрыта из обычного recall и считана в `expired_hidden`
(осознанное решение модели TTL: истечение только скрывает, строки не удаляются,
см. `HARNESS-MEMORY.md` §«Классы»).

## Вывод

Предпосылки карточки нет: «часы», способные вывести запись из `unknown` в
`resolved` или сделать `stale` свежим, в RAGRAF отсутствуют; аналог
неизвестности (`stale=None`) сохраняет причину и после TTL. Эскалация человеку
по истечении TTL не вводилась — истечение и так только скрывает, а решение о
судьбе строки остаётся за `fact_approve`/`fact_reject`/`fact_replace`.
Рекомендация: закрыть `rejected` (причина: правило выполнено, сущностей
`unknown`/`resolved` в модели фактов нет). Код, CHANGELOG не менялись;
проверка — проба выше и существующие `tests/test_fact_ttl_classes.py`,
`tests/test_fact_source_stale.py`.
