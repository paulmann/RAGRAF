# Откат этапа И18

Дата: 26.10.2026. Решение: `secret-broker` написан, `connectors` и `fleet` сняты
в раздел `roadmap` базовой линии.

## Что где лежит

| что | где |
|---|---|
| копия документов и данных ДО правки | `archive/20261026-224913-i18-connectors-fleet/files/**` (13 файлов, sha256 в `MANIFEST.md`) |
| снимок кода ПОСЛЕ правки | `.ragraf/backup-i18/code/**` (этот каталог) |
| опубликованная версия сайта до правки | коммит `afdb703` репозитория `paulmann/ragraf-site` |
| бэкап docroot на сервере | `/root/ragraf-fix/docroot-pre-deploy-7bd9ae5-20261026-231226.tgz` |

## Код: все правки — вставки, кроме перечисленных

| файл | что вставлено | как убрать |
|---|---|---|
| `src/ragraf/broker.py` | весь файл | удалить файл |
| `tests/test_broker.py` | весь файл | удалить файл |
| `src/ragraf/settings.py` | блок «Брокер секретов: выдача по запросу и плановая смена (этап И18)» перед последней строкой `STORE_KEYS = EDITABLE + GLOBAL_ONLY` | удалить блок |
| `src/ragraf/facade.py` | блок «брокер секретов (уровень лицензии pro)» перед `def close(self)` | удалить блок |
| `src/ragraf/mcp_server.py` | описания двух инструментов перед `ragraf_quality_suite`; пометки перед `"ragraf_quality_suite": {`; обработчики после `ragraf_secret_policy` | удалить три блока |
| `src/ragraf/edition.py` | проверка раздела `roadmap` перед `return problems` в `baseline_problems` | удалить блок |
| `tools/release/manifest.toml` | два `[[exclude]]` (broker.py, test_broker.py) | удалить |
| `tools/release/manifest-enterprise.toml` | две строки в `pro_only` | удалить |

Модификации (не вставки), каждая — обратная замена по фрагменту:

| файл | что изменено |
|---|---|
| `src/ragraf/edition_baseline.json` | `secret-broker`: `declared`→`shipped`, убрано поле `planned`; удалены блоки `connectors` и `fleet`; добавлен раздел `roadmap` — восстанавливается копией из keep_cut |
| `tests/test_editions.py` | 52→54, механика `declared` на синтетике, `declared`→`roadmap`, `broker.py` в списке отсутствующих модулей |
| `tests/test_quality_loop.py`, `tests/test_offline_attest.py` | 11→12 возможностей, перечень объявленных → пустой |
| `tools/release/check_pro_delivery.py` | свойство про `missing` без опоры на «объявленные есть» |

## Документы

`community/EULA.md`, `enterprise/inventory.toml`, `enterprise/PRO-TIER.md`,
`enterprise/ENTERPRISE-DELIVERY.md`, `editions/editions.toml`,
`docs/03_implementation/EDITIONS.md`, `docs/03_implementation/EDITIONS-PRO.md`,
`docs/03_implementation/SECRETS-VAULT.md`, `docs/03_implementation/RELEASE-SOURCES.md`,
`README.md`, `AGENTS.md`, `docs/AGENTS-context.md`,
`docs/03_implementation/{HARNESS_INTEGRATION,AUTOCLAW_INTEGRATION,AGENTS_SETUP_AND_CAPABILITIES}.md`,
`docs/05_article/RAGRAF_ARTICLE.md` — восстанавливаются копией из keep_cut там, где
копия есть, иначе обратной заменой по названному фрагменту.

## Сайт

```powershell
cd C:\AutoClaw\RAGRAF.git\ragraf-site
git revert 7bd9ae5 --no-edit    # или: git reset --hard afdb703
git push origin main
ssh bs535 ragraf-site-deploy
```

## Проверка после отката

```powershell
python tools\ragraf.py -p config\ragraf.yaml reindex
python tests\test_editions.py
python tests\test_vault.py
pwsh -NoLogo -NoProfile -NonInteractive -File tools\Invoke-ProjectDoctrine.ps1
```
