# ЛР2 · Проектирование системы

[Задание](https://sii.sergeivolchkov.ru/labs/lab2.md) · [Результаты запуска](checks/lab2.md) · [Все 16 шагов](quality/dod.md) · [Версия ЛР1](https://github.com/Millitarian/sii-lms-support/tree/lab1-v1)

**Самопроверка — 15 из 15.** Автор сверил результаты прохождения четырёх сценариев внешним участником. Один автор выполняет четыре роли. Оценка преподавателя и сдача в Disputa ещё впереди.

| Критерий Disputa | Что показать |
|---|---|
| lab2-uc-lived | 4 из 4 пройдены. [Лист участнику](use-cases/tasks.md) и [результаты прохождения](use-cases/README.md) |
| lab2-uc-diagram | [Четыре UC](use-cases/README.md), [PlantUML](use-cases/use-cases.puml) и [диаграмма](use-cases/use-cases.svg) |
| lab2-roadmap-scope | [Границы и этапы](roadmap.md), [словарь](glossary.md) |
| lab2-adr-price | [Разбор решений и цены](adr/README.md) |
| lab2-c4 | [Контекст и контейнеры](architecture/README.md) |
| lab2-aact-clean | [Восемь правил](../aact.config.ts) и [фактический результат](checks/lab2.md) |
| lab2-spike-notes | [Две пробы](experiments/lab2.md) и [выполненный ноутбук](experiments/lab2.ipynb) |
| lab2-erd-api | [ERD](architecture/erd.puml) · [схема](../database/schema.sql) · [OpenAPI](../api/openapi.yaml) |
| lab2-model-choice | [ADR-002](model-candidates.md), [сырые результаты](experiments/lab2-results.json) |
| lab2-ai-pipeline | [Границы данных и проверки](ai-pipeline.md) |
| lab2-compose-dev | [Compose](../compose.dev.yml), [пять healthy и тест отказа](checks/lab2.md), [прототип](../frontend/prototype/README.md) |
| lab2-dod-written | [Условия приёмки](quality/dod.md) |
| lab2-golden-dataset | [Версия 1](quality/golden-dataset/README.md), 45 синтетических входов и ожидаемых результатов |
| lab2-test-plan | [Уровни, PR и выпуск](quality/test-plan.md) |
| lab2-threat-model | [Десять категорий OWASP и входы](quality/threat-model.md) |

## На защите

1. Сравнить 14/17. Одно сообщение, два разных назначения. В первом случае есть основание показать статью, во втором нужен администратор.
2. Объяснить четыре отношения в схеме данных. Одна заявка, несколько реплик, отдельное решение для ревизии, конкретная версия источника.
3. Открыть результаты опыта. У Qwen3 1.7B полнота высокой метки идеальна только потому, что она назначила её всем. Поэтому нужна отдельная метрика ложных срабатываний.
4. Показать заглушку, затем отказ и сохранность очереди интерфейса. Назвать границу демонстрации. Сейчас хранилище прототипа и новый контур данных раздельны.
