"""enterprise/README.md: одна поставка, два уровня лицензии, состав папки.

Каталог `pro/` снимается (§8.23): его материалы переехали в `enterprise/`, потому
что поставка теперь одна. Планы уровней (что предстоит построить) не теряются —
они переезжают сюда же таблицей.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\AutoClaw\RAGRAF")
README = ROOT / "enterprise/README.md"

OLD = """Состав с 25.10.2026 (ПРОМТ-И16) — издание стало **поставляемым**:

| файл | что это |
|---|---|
| `ENTERPRISE-DELIVERY.md` | документ поставки: состав, права, удержанное, отличие от Pro |
| `inventory.toml` | машинный инвентарь прав: возможность → файлы → проверки |
| `README.md` | этот файл: граница между изданиями |

Пакет собирается манифестом `tools/release/manifest-enterprise.toml`, который
**наследует** манифест Pro (`inherit_chain = 2`, цепочка Enterprise → Pro →
Community) и добавляет только свою папку. Проверки:
`python tools/release/check_pro_delivery.py --manifest tools/release/manifest-enterprise.toml`,
25-я проверка чекера."""

NEW = """Состав с 26.10.2026 — это **единственная** закрытая поставка (решение владельца:
переход с Pro на Enterprise не требует установки, активируется лицензия):

| файл | что это |
|---|---|
| `ENTERPRISE-DELIVERY.md` | документ поставки: состав, проверки, удержанное, откат |
| `PRO-TIER.md` | уровень лицензии Pro: что открывает, чем отличается от Community |
| `inventory.toml` | единый инвентарь прав: возможность → уровень → файлы → проверки |
| `README.md` | этот файл: граница между Community и закрытой поставкой |

Пакет собирается манифестом `tools/release/manifest-enterprise.toml`, который
**наследует** манифест Community (`inherit_chain = 1`), объявляет закрытые модули
(поле `pro_only`) и эту папку. Проверки:
`python tools/release/check_pro_delivery.py --manifest tools/release/manifest-enterprise.toml`,
25-я проверка чекера.

Активация лицензии не устанавливает ничего: лицензия `pro` открывает две
написанные возможности уровня Pro, лицензия `enterprise` — их же плюс четыре
enterprise. Смена уровня — это замена файла лицензии и перезапуск, а не установка.

## Что предстоит построить (перенесено из снятого `pro/`)

Уровни Pro и Enterprise объявлены и поставляются; ниже — то, чего в них ещё нет.
Список ведётся здесь, чтобы урезание не выглядело как «уже сделано»:

| Слой | Состояние на 26.10.2026 |
|---|---|
| Общий индекс на команду: очередь, много читателей, ACL по проектам | `shared-index` написан (чтение по сети); очередь и ACL — нет |
| Брокер секретов для команды: области, внешние хранилища ключей, ротация, срок, break-glass | объявлен, не написан (`secret-broker`) |
| Корпоративные коннекторы: SharePoint, Confluence, Jira, S3 с политиками | объявлены, не написаны (`connectors`) |
| Управление парком индексов: приоритеты, политики, расписание на десятки корпусов | объявлено, не написано (`fleet`) |
| Межкорпусное рассуждение и контур качества ответов | не существует |"""


def main() -> int:
    text = README.read_text(encoding="utf-8")
    if text.count(OLD) != 1:
        print(f"ОТКАЗ: фрагмент встречается {text.count(OLD)} раз")
        return 1
    README.write_bytes(text.replace(OLD, NEW).encode("utf-8"))
    print(f"  enterprise/README.md: {README.stat().st_size} Б")
    return 0


if __name__ == "__main__":
    sys.exit(main())
