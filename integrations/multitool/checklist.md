# Чек-лист MultiTool

Смоука нет: клиент — GUI-приложение. Проверка идёт по шагам, каждый называет
наблюдаемый признак.

- [ ] приложение установлено, версия видна в «О программе» (проверено на
      1.0.20261207)
- [ ] блок `mcp.ragraf` лежит в `~/.config/gigatool/opencode.json` либо в
      проектном `opencode.json`
- [ ] `type: local`, `command` — массив строк, `timeout` не меньше 120000
- [ ] переданы `--agent MultiTool --agent-kind external` (либо те же значения
      в `environment`)
- [ ] путь к `ragraf-mcp` существует: `<python> -c "import os,sys;
      print(os.path.exists(r'<repo>/tools/ragraf-mcp.py'))"`
- [ ] приложение перезапущено после правки конфигурации
- [ ] агент вызвал `ragraf_catalog` и получил перечень корпусов
- [ ] `ragraf.py -p <конфиг> usage` показывает строку `MultiTool / external`
- [ ] блок «сначала CLI» из `../CLI-FIRST.md` вставлен в глобальные инструкции
- [ ] известная граница названа: без `-p` корпус берётся по рабочему каталогу
