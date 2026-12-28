# Первая линия · поддержка LMS

[![CI ЛР1](https://github.com/Millitarian/sii-lms-support/actions/workflows/ci.yml/badge.svg?branch=lab1-all-initiation)](https://github.com/Millitarian/sii-lms-support/actions/workflows/ci.yml) · [ЛР1 по четырём ролям](docs/lab1.md) · [Бриф](docs/brief.md) · [Эксперимент](docs/experiments/lab1.md)

Проект [БЗ17 «Разбор обращений в поддержку»](https://sii.sergeivolchkov.ru/projects/ai-support-triage) по дисциплине «Системы искусственного интеллекта». Команда **«поддержка lms»**. Один автор — Dima Charkin (имя в Git). В Disputa выбрана роль «Модель». Продукт, Модель, Качество и Выкатка выполняются одним автором с применением ИИ для подготовки кода, документов и синтетических примеров.

Студенту нужен следующий шаг, оператору — причина и история обращения. На примерах 01 и 06 видно, почему одной фразы «Почему следующий курс не открывается?» недостаточно. Решение зависит от сведений учебной платформы.

## Запуск стенда

Требуется Docker с Compose v2 и доступом к реестрам образов и пакетов при первой сборке. Чтобы проверить именно ЛР1 до слияния в основную ветку, получите рабочую ветку проекта.

```sh
git clone --branch lab1-all-initiation https://github.com/Millitarian/sii-lms-support.git
cd sii-lms-support
```

Для запуска из корня проекта выполните одну команду.

```sh
docker compose -f compose.dev.yml up --build -d --wait
```

Откройте **[локальный стенд](http://127.0.0.1:8080/)** и [проверку готовности](http://127.0.0.1:8080/health). Если порт занят, задайте другой `DEMO_PORT` в локальном `.env` по [.env.example](.env.example). Для остановки выполните `docker compose -f compose.dev.yml down`.

Выберите 01, раскройте инструкцию, нажмите «Помогло», затем «Открыть заново». Сравните с 06 и срочными случаями 03 и 10. Десять примеров синтетические. На стенде представлены эталонные решения и временное состояние интерфейса. Запись заявок, интеграция с LMS и вызов модели на сайте пока отсутствуют. Исследовательский код запускается [отдельно](docs/experiments/lab1.md).

**Публичный стенд ещё не опубликован.** [Порядок развёртывания и результаты локальных проверок](docs/deploy.md). [Проверки GitHub Actions](https://github.com/Millitarian/sii-lms-support/actions).

## Проверки

Python 3.12. Тесты работают без установки модели. Для последней команды нужен запущенный стенд.

```sh
python -m unittest discover -s tests -v
python tests/smoke.py
```

Для другого порта передайте `python tests/smoke.py http://127.0.0.1:8081`. Проверки Ruff указаны в [workflow](.github/workflows/ci.yml), проверка TypeScript и Prettier выполняется при сборке Docker. [Выполненный ноутбук](docs/experiments/lab1.ipynb) пересчитывает результаты по JSON.

## Карта проекта

| Где искать | Содержимое |
|---|---|
| [docs](docs/) | Продукт, [гипотезы](docs/hypotheses.md), [словарь](docs/glossary.md), [исследование и ADR-001](docs/research.md) |
| [docs/quality](docs/quality/) | Метрики, план данных, эталоны и критерии ЛР2 |
| [docs/experiments](docs/experiments/) и [ml](ml/) | Ноутбук, необработанные результаты и воспроизводимый эксперимент с Qwen3 |
| [data](data/) | Учебные инструкции для вымышленной LMS |
| [frontend](frontend/) | React, TypeScript, примеры и переходы состояний |
| [backend](backend/) | FastAPI, чтение примеров и раздача собранной страницы |
| [tests](tests/) | Целостность набора и результатов, проверки HTTP |
| [.github](.github/) | Шаблон PR и workflow CI |
| [Dockerfile](Dockerfile) и [compose.dev.yml](compose.dev.yml) | Сборка и запуск без секретов |

## Организация работы

Для каждой лабораторной используем один pull request в собственном репозитории GitHub. Все четыре направления представлены в коммитах и [описании PR](.github/pull_request_template.md). В карточке Disputa один участник отвечает за все роли.

Для [ЛР1](https://sii.sergeivolchkov.ru/labs/lab1.md) рабочая ветка `lab1-all-initiation` направлена в `main`. Заголовок — `Lab1: All roles — Initiation Deliverables`. Обозначение `all` выбрано для индивидуального формата. В поле «Ссылка на PR» передаём URL страницы обсуждения. Замечания исправляем новыми коммитами в ту же ветку. Оставляем PR открытым на время проверки.

В Git не включаются токены, пользовательские записи, окружения, файлы весов и локальные настройки.
