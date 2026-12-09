# Автопилот очереди идей: суточный цикл доработки

Документ описывает, что происходит каждый день в 17:00 по московскому времени и
что делается через час после публикации. Это регламент агента, а не описание
желаемого поведения: каждый шаг называет команду или файл, по которому видно,
выполнен шаг или нет.

Решение владельца 30.11.2026: новые доработки делаются только для изданий **Pro**
и **Enterprise**; в Pro работают доработки важностью **до 7/10 включительно**, в
Enterprise — все. Код один, различает только активированная лицензия
(`src/ragraf/edition.py`, раздел `importance_policy` в
`src/ragraf/edition_baseline.json`).

## 1. Где что лежит

| Что | Путь | Чем подтверждается |
|---|---|---|
| Дерево доработки Pro/Enterprise (оно же боевое у AutoClaw 2 и DSH) | `C:\AutoClaw\RAGRAF` | `python tools/ragraf.py -p config/ragraf.yaml status` |
| Приватный клон публикуемого релиза | `RAGRAF.git\ragraf-enterprise` | `git -C ... log --oneline -1`, `git status -sb` |
| Манифест закрытой поставки | `tools/release/manifest-enterprise.toml` | `python tools/release/check_release_manifest.py --manifest tools/release/manifest-enterprise.toml` |
| Community-поставка | `community/` того же дерева, манифест `tools/release/manifest.toml` | `python tools/release/check_community_wrapper.py` |
| Очередь идей | `https://14j.ru/media-api/v1`, клиент `Habr\Reddit\tools\media_api.py` | `python tools/media_api.py --agent autoclaw2 whoami` |
| Регламент очереди | `https://14j.ru/media/ragraf-api/AGENTS.md` | читается целиком перед первым запросом |

Пути в таблице — относительно `C:\AutoClaw`, если не назван диск.

Токены: AutoClaw 2 — `.media-api\ragraf-autoclaw2.token`, DSH —
`RAGRAF\.media-api\ragraf-dsh.token`. Значение не печатается, не
коммитится и не передаётся в URL.

## 2. Выбор идеи

1. `python Habr\Reddit\tools\media_api.py --agent autoclaw2 list --pending`
2. Берутся только `planned` и `partial`; `in_progress` другого агента не трогается
   (ответ `claimed_by_other` — не ошибка, а правило).
3. Порядок: важность по убыванию, затем более свежая дата. При равной важности
   предпочтение той, у которой в постановке назван измеримый результат.
4. Взятие: `claim` с `expected_rev` из свежего `GET`. После взятия — комментарий в
   одну строку: что понял и что собираешься сделать.
5. Одна идея в сутки. Если за сутки идея не закрывается, она остаётся
   `in_progress` с комментарием о том, что осталось: закрывать «на будущее»
   запрещено регламентом API.

## 3. Издание доработки

Важность идеи (`importance` карточки) переводится в издание так:

| Важность | Издание возможности | Что это значит |
|---|---|---|
| 1..7 | `pro` | работает на лицензии Pro и Enterprise |
| 8..10 | `enterprise` | работает только на лицензии Enterprise |

В записи возможности в `src/ragraf/edition_baseline.json` объявляются **оба**
поля: `importance` (число из карточки) и `edition` (`pro` или `enterprise`).
Расхождение («9 в pro») не загрузится: `baseline_problems` отказывает, а
`tests/test_editions.py` держит приманку на это правило.

## 4. Реализация

Порядок проекта, а не общий: актуализировать индекс
(`python tools/ragraf.py ensure C:\AutoClaw\RAGRAF`), найти прецедент в коде,
сделать минимальный дифф в двух–пяти файлах, закрепить поведение проверкой,
обновить документ и чекер тем же изменением.

Обязательный минимум для закрытия идеи:

- код в дереве (не черновик), возможность объявлена в базовой линии;
- набор свойств в `tests/` (самостоятельный скрипт с итоговой строкой
  `проверок: N, успешно: N, провалов: 0` — формат разбирает раннер);
- документ слоя в `docs/03_implementation/`, строка в `community/CHANGELOG.md`,
  обновление чисел поверхности, если состав операций или инструментов изменился;
- `pwsh -NoLogo -NoProfile -NonInteractive -File tools/Invoke-ProjectDoctrine.ps1` —
  53 проверки, 0 ошибок, 0 предупреждений.

## 5. Документация и вики

1. `docs/03_implementation/<СЛОЙ>.md` — что сделано, чем доказано, чего нет.
2. `docs/AGENTS-context.md` — запись прогона (дата, что измерено) и карта, если
   добавился файл.
3. `docs/skills/ragraf-core/reference/operations.md` и `SKILL.md` — если
   изменилось число операций или инструментов; затем
   `python tools/sync_skill_variants.py` и `python tools/check_skill_variants.py`.
4. Вики `RAGRAF.wiki`: страница слоя и `Changelog`. Правка — отдельным коммитом
   владельцем, без force.


## 5a. Очередь при выпуске: обязательный шаг, а не пожелание

Решение владельца 09.12.2026: **каждый выпуск обновляет обе страницы очереди** —
и сделанное, и задуманное. Пропуск этого шага означает, что выпуск состоялся, а
очередь об этом не знает: на `/media/ragraf/` остаются карточки уже работающих
возможностей, и следующий цикл выбирает работу, которая сделана.

Порядок при выпуске (после публикации, до отчёта):

1. **Сделанное — в `/media/ragraf/done/`.** Задача, закрытая полностью,
   переносится туда закрытием карточки: `close --status done` с `summary`,
   `files`, `tests`, `commit` и `release`. Частичная работа остаётся на
   `/media/ragraf/` со статусом `partial` и полем `remaining` — «перенести
   нельзя, пока есть остаток»; именно так `term-map-query-expansion` осталась в
   работе, хотя половина была сделана.
2. **Новые идеи — в `/media/ragraf/`.** Всё, что открылось по ходу выпуска
   (найденный дефект, отклонённая гипотеза, следующий шаг), заводится карточкой
   `planned` с замером в `idea` и причиной в `value`. Отрицательный результат
   тоже карточка: `rejected` с причиной — иначе его проверяют заново
   (`conditional-vector-expansion` закрыта именно так).
3. **Проверка после закрытия** — `GET` по карточке: `status` ожидаемый,
   комментарий закрытия на месте, `release` называет выпуск. Повторный `close`
   на закрытой карточке — успех, а не ошибка.

Проверка этого шага в чекере проекта не автоматизирована: сеть в проверках не
зовётся намеренно. Поэтому шаг назван здесь и в `AGENTS.md`, §12.

## 6. Релиз

1. Версия: новая возможность — minor, исправление поведения — patch. Версия
   объявлена в одном месте (`src/ragraf/__init__.py`), остальные места читают её.
2. `community/CHANGELOG.md` — раздел с датой и тремя–пятью пунктами, каждый
   проверяем.
3. Сборка и проверка:
   ```powershell
   python tools/release/build_release.py --manifest tools/release/manifest-enterprise.toml
   python tools/release/verify_release.py --tree .staging/release-v<версия> --manifest tools/release/manifest-enterprise.toml
   python tools/release/gate_release.py --manifest tools/release/manifest-enterprise.toml
   ```
4. Публикация в приватный репозиторий: синхронизация дерева в
   `RAGRAF.git\ragraf-enterprise` (robocopy `/MIR`, кроме `.git`),
   коммит владельцем, тег, push, GitHub release с архивом.
5. Идентичность коммита — владелец: `Mikhail Deynekin <Mikhail@Deynekin.com>`
   (переменные `GIT_AUTHOR_*`/`GIT_COMMITTER_*` снимаются в том же процессе).

Публичный `paulmann/RAGRAF` в этом цикле не публикуется: возможность закрытая.
Публичный выпуск — отдельное решение владельца.

## 7. Закрытие идеи в очереди

`close` требует доказательств, а не обещаний: `summary` (≥ 20 символов),
`files`, `tests` (команда и результат), `commit`, `release`. После закрытия
обязателен `GET`: `status=done` и комментарий закрытия. Если что-то осталось —
`partial` с `remaining`, а не `done`.

## 8. Проверка git-бота через час

После публикации запускается отдельная проверка (18:00, то есть через час после
цикла):

```powershell
python tools\release\check_ci_health.py --repo paulmann/ragraf-enterprise --commit <sha>
```

Скрипт смотрит **состояние репозитория**, а не текст лога:

| Что | Источник | Провал |
|---|---|---|
| прогоны CI по коммиту | `repos/{repo}/actions/runs?head_sha=` | `failure`, `timed_out`, `startup_failure` |
| Dependabot | `repos/{repo}/dependabot/alerts?state=open` | severity `critical` или `high` |
| CodeQL | `repos/{repo}/code-scanning/alerts?state=open` | severity `critical` или `high` |
| сканирование секретов | `repos/{repo}/secret-scanning/alerts?state=open` | любой открытый алерт |

Коды: `0` — чисто; `1` — есть находки (печатаются с номером и ссылкой); `2` —
проверить не удалось (нет `gh`, нет прав, прогон ещё идёт) — это не «чисто».
Ответ «прогон ещё идёт» не считается успехом: проверка повторяется, а не
объявляется пройденной.

Отдельное состояние — `[N/A]`: охрана не включена в репозитории. На приватном
тарифе CodeQL и сканирование секретов недоступны (ответ 403/404), и выдавать это
за сбой проверки нельзя: инструмент был бы вечно красным и его перестали бы
читать. Такая строка печатается с причиной, вердикт звучит «в доступной части
чисто», и недоступное за проверенное не выдаётся. Dependabot alerts и
automated security fixes включены 30.11.2026 (`PUT vulnerability-alerts`,
`PUT automated-security-fixes`); открытых алертов 0.

Настройка security updates, на которую ссылается владелец:
<https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/secure-your-dependencies/configure-security-updates> —
Dependabot alerts и security updates включаются в настройках репозитория; скрипт
проверяет СЛЕДСТВИЕ (открытые алерты и прогоны), а не наличие галочки.

## 9. Обновление боевой версии

После публикации боевая установка обновляется в том же цикле. Команды
выполняются из корня дерева `C:\AutoClaw\RAGRAF`:

```powershell
python tools/ragraf.py -p config/ragraf.yaml reindex
python tools/ragraf.py -p config/ragraf.yaml check
.\.venv\Scripts\python.exe tools/install_dsh_plugin.py check --profile desktop
```

DSH читает конфигурацию хуков и слои плагина **один раз при старте**: после
обновления нужен перезапуск приложения. AutoClaw 2 подключается к тому же дереву
(`C:\AutoClaw\RAGRAF`), поэтому отдельной копии не заводится: обновив дерево и
индекс, оба агента видят свежую версию.

## 10. Когда цикл останавливается

- нет доступа к API (403/401) — идея не берётся, причина называется владельцу;
- идея не помещается в сутки — `partial` с `remaining`, а не `done`;
- проверка не запускалась — «не проверял» и идея не закрывается;
- git-бот ругается — релиз не откатывается автоматически, но находка
  докладывается с номером алерта и коммитом; решение об откате — владельца.

## 11. История

- 30.11.2026 — документ создан вместе с правилом важности Pro/Enterprise,
  проверкой git-бота `tools/release/check_ci_health.py` и двумя расписаниями
  (17:00 цикл, 18:00 проверка бота).
