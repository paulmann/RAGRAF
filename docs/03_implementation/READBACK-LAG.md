# Read-back и лаг реплики: проверка применимости (readback-lag-consistency)

Карточка 14j `readback-lag-consistency` (7/10, planned rev 1).
Проверка 28.12.2026: реплик и eventual consistency в RAGRAF нет; ближайшее —
`recheck` читает ЖИВОЙ файл (primary), а вердикт `missing` выносится только по
диску. Код не менялся; правило уже выполнено → предложено `disproved`.

## Что просит карточка
Read-back обязан идти в источник истины (primary), а не в лагающую реплику;
ноль от лагающей реплики — «ещё не видно», ноль от primary — retry, две строки
— human; idempotency-ключ закрывает лаг.

## Что есть в RAGRAF
- **Хранилище одно**: SQLite контрольного хранилища корпуса, реплик и
  репликации нет (`store.py`; второй копии состояния не заводится).
- **`recheck`** (`src/ragraf/facade.py:14138` `op_recheck`, `src/ragraf/recheck.py`):
  - читает файл с диска без кэша: `recheck.py:84-97` `live_sha` открывает
    файл по пути внутри корня и считает sha256 байтов; `FileNotFoundError`
    даёт вердикт `missing` («файла нет на диске»); `PermissionError`/`OSError`
    — `unreadable`;
  - **`missing` выносится только по диску (primary)**: `recheck.py:115-118` —
    если `live_sha` не дал sha, вердикт берётся из чтения (`missing`/
    `unreadable`) до всякой сверки с индексом; индекс
    (`file.sha256` активной ревизии) используется только для `not_indexed`
    (файл есть на диске, но не в ревизии), `fresh` и `stale`;
  - заявки проверяются по живому тексту (`_live_lines`), на `stale` заявка не
    подтверждается (`stale_source`).
- Свежесть ответа (`watch.check`, `stale_warnings`) — про устаревание индекса
  относительно кода, а не про чтение записи после действия.

## Вывод
Read-back эффектов (запись → перечитать → вердикт) и лагающей реплики в
RAGRAF нет; единственный read-back-подобный путь (`recheck`) читает живой
источник истины, а `missing` не может прийти из снимка индекса. Правило
карточки («read-back идёт в primary») выполнено по построению.
Документ: этот файл; вики: `.work/wiki/88-Readback-Lag.md`; существующая
проверка `tests/test_recheck.py` (fresh/stale/missing/not_indexed/unreadable
на живом файле). Код, тесты и CHANGELOG не менялись.

Рекомендация: `close --status disproved` (условия: RAGRAF без реплик; recheck
читает primary — живой файл; `missing` — только по диску).
