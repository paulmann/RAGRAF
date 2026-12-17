---
description: Найти строку или файл в индексе RAGRAF через CLI
argument-hint: <запрос>
allowed-tools: Bash
---

Найди `$ARGUMENTS` в индексе RAGRAF через CLI-обёртку плагина.

1. Если проект ещё не проиндексирован в этом сеансе, начни с процедуры входа:
   `python "${CLAUDE_PLUGIN_ROOT}/scripts/ragraf.py" catalog`, затем
   `python "${CLAUDE_PLUGIN_ROOT}/scripts/ragraf.py" ensure "<каталог проекта>"`.
2. Найди конфиг корпуса проекта (по `catalog`) и выполни:
   `python "${CLAUDE_PLUGIN_ROOT}/scripts/ragraf.py" -p "<конфиг>" query search "<запрос>" --limit 8`
   Для нескольких строк сразу используй `query search_multi --queries "a|b"`.
3. Покажи хиты со ссылками `файл:строка`. Если `found=false` (код 0) — скажи
   прямо, что в индексе такого нет, и предложи переформулировать запрос или
   расширить поиск; не переходи к файловому поиску без этой причины.
