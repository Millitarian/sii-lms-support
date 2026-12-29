# ЛР4 · Запуск и выпуск

Требуются Docker с Compose v2.24.4+ для !override, Linux amd64, Python 3.12 и Git. Запускать команды из корня проекта. Сборка загружает зависимости и проверяет веса. На вход подаются только синтетические данные.

| Среда | Приложение и хранилище | Пределы на профиль за сутки UTC | Диагностика |
|---|---|---|---|
| Основной локальный контур | localhost:8084, проект sii-lab4, том PostgreSQL 17 и том трасс | 50 обращений, 150 000 токенов | /health, /traces, журнал процесса |
| Staging | localhost:8085, проект sii-lab4-staging, отдельные сеть, БД, пароли и тома | 10 обращений, 4 096 токенов | Те же адреса и [Grafana](../monitoring/) на 3004 |
| Render Free | [sii-lms-support.onrender.com](https://sii-lms-support.onrender.com/), тот же Dockerfile, PostgreSQL внутри временного контейнера | Базовые лимиты и дополнительные ограничения демо | /health и журнал сервиса, закрытый доступ к диагностическим маршрутам |

В локальных средах используется общая база Compose. Render собирает Dockerfile напрямую, без отдельного постоянного диска. Публикация или перезапуск может удалить историю публичного демо. Для пользователя ключей нет. Во всех трёх средах по умолчанию работает SmolLM2. Опциональный вариант для разрешённого локального шлюза использует `compose.gateway.yml` и переменные процесса `LITELLM_URL`, `LITELLM_MODEL`, `LOCAL_MODELS_LITELLM_API_KEY` через секреты Compose. Не сохранять значения в Git, CI, ноутбуке, staging или публичном сервисе.

```sh
docker compose -f compose.yml up --build --wait -d
docker compose -f compose.yml -f compose.staging.yml --profile monitor up --build --wait -d
python tests/mvp_smoke.py
python tests/lab3_http.py
docker compose -f compose.yml exec -T app python - < tests/integration4.py
docker compose -f compose.yml exec -T app python - < tests/guard_contract.py
```

В PowerShell для передачи скриптов в контейнер используйте UTF-8.

```powershell
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Get-Content tests/integration4.py -Raw -Encoding utf8 | docker compose -f compose.yml -f compose.staging.yml exec -T app python -
Get-Content tests/guard_contract.py -Raw -Encoding utf8 | docker compose -f compose.yml exec -T app python -
```

[Суточный бюджет](../backend/limits/daily.py) привязан к демонстрационному пространству и профилю. Под блокировкой строки фиксируется резерв 64 000 для шлюза или 512 для CPU. Недостаток для шлюза переключает обработку на CPU при разрешённом резервном режиме. Исчерпание обоих бюджетов сохраняет обращение и передаёт администратору. При завершении списывается использование, при недоступности без полной статистики удерживается консервативный резерв. Ручной ответ администратора не расходует вызов модели. Это учебный идентификатор. В настоящей LMS требуется привязка к серверной учётной записи.

## Проверка выпуска

[CI](../.github/workflows/ci.yml) запускает сборку, тесты и [полный контроль](../.github/workflows/quality-gates.yml). Правило main требует успешных verify и quality / full-evaluation. [Технический PR](https://github.com/Millitarian/sii-lms-support/pull/5) отделён от учебной цепочки. После слияния в main повторяются тесты. Затем [delivery](../.github/workflows/deploy.yml) проверяет актуальность main и добавляет коммит того же дерева поверх stand без переписывания истории. Для PR запись выключена.

**Режим выпуска ручной по решению владельца.** Когда stand обновлён, на Render требуется запустить Deploy latest commit. Проверка ждёт совпадения версии и статуса БД по [health](https://sii-lms-support.onrender.com/health), затем создаёт синтетическую заявку. Прежняя версия на URL не засчитывается. Для полностью автоматического запуска позднее достаточно включить On Commit на stand либо создать секрет RENDER_DEPLOY_HOOK. [Механизм Render](https://render.com/docs/deploy-hooks) · [Идентификатор сборки](https://render.com/docs/environment-variables). Пока ручной запуск сохраняется, DoD 4.1 выполнен частично.

## Откат

На отдельном staging заранее тегировать предыдущий работоспособный образ и кандидата. Для чистого компьютера можно собрать предыдущую версию из Git-контекста lab3-v1. Если сохранён локальный образ с этим тегом, повторная сборка не нужна.

```sh
docker build -t sii-lab4:before-rollout https://github.com/Millitarian/sii-lms-support.git#lab3-v1
docker build -t sii-lab4:candidate .
python scripts/rollout.py rollback
python scripts/rollout.py restore
```

Одна команда переключает только приложение. Скрипт проверяет ID реально запущенного образа и /health. [Репетиция](experiments/lab4/rollback.json) прошла с двумя разными образами, заявка №31, request_id и сообщения сохранились в PostgreSQL. Изменения схемы добавочные. Для несовместимых миграций такого отката недостаточно.

Для stand команда `gh workflow run deploy.yml --ref main -f action=rollback` публикует дерево родителя текущего релиза следующим коммитом. Ручной запуск Render нужен и при откате. Это возврат исходников с новой сборкой. Если откат ведёт к ЛР3, её /health ещё не возвращает SHA. Проверка версии тогда останется красной и потребует сверки коммита в Render. Откат в публичном сервисе не репетировался.
