# Протокол проверки ЛР2 · 28.12.2026

Локальный прогон выполнен на Windows с Docker Compose, Python 3.12 и Chromium. Порт 8082 выбран, чтобы не остановить ЛР1 на 8080. [Проверка кода в GitHub Actions](../../.github/workflows/ci.yml) повторяет основную часть при каждом изменении PR.

## Контракты и логика

```sh
python -m unittest discover -s tests -v
python -m ml.evals
python -m pip install openapi-spec-validator==0.7.2
python -m openapi_spec_validator api/openapi.yaml
npx aact@beta check
npx aact@beta model
```

24 модульных теста прошли. Проверены 45 эталонов и пересчитаны 64 результата. OpenAPI — OK. Рендеринг PlantUML 1.2025.4 завершён для пяти диаграмм. Команда и исходники в [карте](../architecture/README.md).

```text
aact 3.0.0-beta.29
No violations found.
Elements: 9
  Container        6
  ContainerDb      1
  System           2
Boundaries: 1
  support (System) — 7 element(s), 0 nested
Relations: 8
```

## Сборка и отказ

Для точного повтора локальной проверки в PowerShell из корня выполнить команды ниже. Для обычного запуска без занятого порта достаточно [инструкции в README](../../README.md). Параметр `-p` изолирует тома ЛР2. Команда остановки ниже предназначена только для тестовой заглушки.

```powershell
$env:DEMO_PORT = '8082'
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
docker compose -p sii-lab2 -f compose.dev.yml up --build --wait -d
docker compose -p sii-lab2 -f compose.dev.yml ps --format "{{.Service}} {{.Health}} {{.Ports}}"
docker compose -p sii-lab2 -f compose.dev.yml exec -T db psql -U support -d support -v ON_ERROR_STOP=1 -f /database/check.sql
Get-Content -Raw -Encoding UTF8 tests/design_smoke.py | docker compose -p sii-lab2 -f compose.dev.yml exec -T demo python -
try {
  docker compose -p sii-lab2 -f compose.dev.yml stop inference
  Get-Content -Raw -Encoding UTF8 tests/design_smoke.py | docker compose -p sii-lab2 -f compose.dev.yml exec -T demo python - --failure
} finally {
  docker compose -p sii-lab2 -f compose.dev.yml up -d --wait inference
}
docker compose -p sii-lab2 -f compose.dev.yml restart db
docker compose -p sii-lab2 -f compose.dev.yml up -d --wait db
python tests/smoke.py http://127.0.0.1:8082
```

```text
db healthy
demo healthy 127.0.0.1:8082->8080/tcp
facts healthy
inference healthy
triage healthy
BEGIN
DO
ROLLBACK
Facts 14/17, stub contract, invalid status, revision of article and clarification limit OK
Unavailable inference -> 503, no fabricated answer
Same PostgreSQL cluster after restart
7
Ran 6 tests in 0.649s
OK
```

У PostgreSQL сравнили `system_identifier` из `pg_control_system()` до и после перезапуска, посчитали таблицы схемы public. SQL-тест откатывает свои записи. [Скрипт](../../tests/design_smoke.py) сравнил полномочия 14/17, ответ заглушки и отказ принять некорректные поля, в том числе слишком длинную историю. БД не выставлена на хост. Схема загружается при первом запуске нового тома. Для отдельной чистой БД есть [миграция](../../database/migrations/001_initial.sql), повторно на заполненной схеме её не запускать.

## Проверка экранов

В двух вкладках Chromium проверены четыре пути. Вопрос о ТФ дал источник, «Помогло» закрыло обращение. После «Не получается загрузить» и «Не знаю» получен маршрут `admin`. Восстановление почты появилось в очереди. Серия «ответ → закрытие → возврат → дополнение» сохранила номер 21 и историю. У № 10 сводка раскрыта. Проверены 1440×920 и 390×844, горизонтальной прокрутки на мобильном экране нет. [Снимки](../../frontend/prototype/README.md).

Проверка разработчика не заменяет [внешнее прохождение](../use-cases/README.md). Связка UI с новыми таблицами и реальной моделью в этом прогоне не проверялась. Она относится к ЛР3.
