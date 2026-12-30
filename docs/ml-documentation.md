# ЛР5 · Как повторить разбор обращений

## Воспроизведение

Тег [lab5-v1](https://github.com/Millitarian/sii-lms-support/tree/lab5-v1), коммит `7c7dbc0b9b2d72d37d7fbbcfebfafb8b588fcdb5` содержит исполняемую часть и проверяющие программы. Замеры и отчёты добавлены поверх тега в учебном PR. Нужны Git, Python 3.12, Docker с Linux-контейнерами amd64 и Compose с поддержкой !override. Первая сборка требует доступа к реестрам и репозиторию весов. Ключи и рабочая LMS не нужны.

Из корня клона с материалами ЛР5 выполнить в PowerShell. Каталог для результатов должен быть новым.

```powershell
git fetch origin tag lab5-v1
git worktree add --detach ../support-lab5 lab5-v1
Set-Location ../support-lab5
$env:APP_REVISION = git rev-parse HEAD
$env:STAGE_PORT = '8090'
$stack = @('compose','-p','sii-lab5','-f','compose.yml','-f','compose.staging.yml')
docker @stack up -d --wait --build app
docker run --rm --network none sii-lab5-app sha256sum /app/model.gguf
$out = (New-Item -ItemType Directory ../release-results).FullName
docker run --rm --network none -e SUPPORT_MODEL=portable -e SUPPORT_CACHE=0 -v "${PWD}:/src:ro" -v "${out}:/out" sii-lab5-app python /src/tests/evals/release.py /out/measurements
python tests/evals/release.py "$out/measurements" --verify
python tests/evals/control.py "$out/measurements/v3.json"
python tests/release_http.py local "$out/local.json"
```

[CI на теге](https://github.com/Millitarian/sii-lms-support/actions/runs/52657721956) выполняет [те же оценки](../.github/workflows/quality-gates.yml) без сети внутри контейнера. Вывод последнего отрицательного контроля содержит `BLOCK` на специально изменённой копии и нулевой код возврата самой проверки. Чтобы пересчитать сохранённые результаты без Docker из корня ветки с отчётом, достаточно `python tests/evals/release.py docs/experiments/lab5/measurements --verify`. Для новой серии нужен пустой каталог.

## Что зафиксировано

- [Сборка](../Dockerfile) закрепляет образы Python 3.12 и Node 24 по digest. [PostgreSQL 17](../compose.yml) закреплён аналогично. [Frontend](../frontend/package-lock.json) устанавливается через npm ci. Для Python используются [основные зависимости](../backend/requirements.txt), [обвязка llama.cpp](../backend/portable.txt) и [дополнительные ограничения](../backend/runtime.lock). Сборка запускает pip check.
- [Загрузчик](../scripts/weights.py) проверяет SmolLM2‑135M‑Instruct Q8_0, SHA-256 `5a1395716f7913741cc51d98581b9b1228d80987a9f7d3664106742eb06bba83`. Хеш проверен и внутри собранного контейнера. Локальный образ имел ID `sha256:e68cf52b5ff34cb4b6537547ca81faaa4e7fc410bc2c72962ea1eafe6896ac41`. Пакеты ОС из apt и метаданные сборки могут меняться. Проверяем поведение и версии зависимостей, побайтовое совпадение образов не гарантируется.
- [Параметры](../ml/models/portable.py) — CPU, один поток, n_ctx 1024, n_batch и n_ubatch 96, seed 42, температура 0, максимум 3 выходных токена, грамматика допускает 0 или 1. В [протоколе](experiments/lab5/measurements/v3.json) записаны хеши исходников и версия инструкции `85a32a66d713`.

## Порядок работы и границы

1. [Сервер](../backend/postgres.py) определяет профиль и полномочия для объекта, сохраняет сообщение, резервирует бюджет. Одно уточнение разрешено. Для повторной отправки создания нужен тот же client_key.
2. [Подготовка](../ml/models/baseline.py) учитывает справочник, [группы понятий](../ml/models/rank.py) и [уточнения контекста](../ml/models/context.py). Последние применяются в автономной конфигурации без E5 при первом обычном обращении с актуальной базой. Для массового сбоя также уточняется приоритет в portable. Разрешение берётся из профиля. При повторном открытии и устаревшей базе действует передача.
3. Автономная инструкция использует категорию и первые 25 символов запроса. Модель выбирает стиль по подсказке `Reply style (0 detailed, 1 brief)`. Маршрут и срочность задаёт код. Сервер сопоставляет предложение с допустимыми источниками и состоянием заявки. Для ответа берётся статья, сокращение допускается только при точном совпадении с утверждённым вариантом. Право проверяется также при сохранении и чтении истории.
4. [Инструмент get_article](../ml/tools/reader.py) принимает только id и version. Роль, полномочия, допустимые пары и идентификатор запроса поступают от сервера. Чтение ограничено 350 мс, при ошибке рекомендация отклоняется. В переносимом режиме проверку выполняет приложение. В режиме шлюза возможен отдельный выбор инструмента моделью. Инструментов изменения учётной записи или закрытия заявки у модели нет.
5. [Первая инструкция](../prompts/lab3.txt), [варианты ЛР4](../ml/prompts_v2/) и [эксперимент с E5](experiments/lab4-rag.md) сохранены для сравнения. В режиме шлюза применяется balanced.txt. Релиз ЛР5 работает с автономным шаблоном, внешние вызовы исключены из замера.

[Отказы](failure-scenarios.md) · [Нагрузка](load-testing.md) · [Проверки качества](quality/final-quality-report.md)
