# Дополнительный локальный стенд ЛР4

[Сравнение и решение](experiments/lab4-rag.md) · [Инструкция для обычной сборки](environments.md)

Обычная сборка и CI работают без новых весов. Для демонстрации расширения используется тот же клиент и сервер с отдельным профилем запуска. Запускайте команды из корня репозитория в PowerShell. Нужны Windows x64, Python 3.12, Docker с Compose, Node.js и npm. Используйте вымышленные данные.

## Подготовка

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r backend/requirements.txt
npm --prefix frontend ci --ignore-scripts
npm --prefix frontend run build
& $py scripts/rag_assets.py e5 qwen
```

[Загрузчик](../scripts/rag_assets.py) проверяет SHA‑256 архива [llama.cpp b13806](https://github.com/ggml-org/llama.cpp/releases/tag/b13806) и файлов весов [E5 Q8_0](https://huggingface.co/janusz-bit/multilingual-e5-small-gguf) и [Qwen3.5‑2B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF). По умолчанию каталог `.local/cpu-models`. Если уже есть веса, задайте `RAG_HOME` и при необходимости `LLAMA_SERVER` с абсолютными путями. Процессы слушают только 127.0.0.1. Ключи локальных процессов создаются при запуске. Они не совпадают с ключом шлюза. Для воспроизведения A и A+ также установите зависимости переносимой версии и скачайте её веса. При сборке llama-cpp-python из исходников нужны компилятор C++ и CMake.

```powershell
& $py -m pip install -r backend/portable.txt
& $py scripts/weights.py .local/smol-135-q8.gguf
$env:SUPPORT_GGUF = (Resolve-Path .local/smol-135-q8.gguf).Path
```

## Выбор режима

В каждом запуске активен один профиль. Остановите его через Ctrl+C перед сменой. Команда ниже включает A+. Откройте [чат](http://127.0.0.1:8088/#chat) или [инбокс](http://127.0.0.1:8088/#inbox).

```powershell
& $py scripts/rag.py search --demo-db --serve 8088
```

| Имя вместо search | Что используется |
|---|---|
| control | A, штатный режим CPU |
| search | A+, штатный режим и E5 |
| local | B, Qwen3.5‑2B и E5, только для экспериментов |
| gateway | C, закрытый шлюз и E5. Требует переменных процесса из [описания сред](environments.md) |

Только для gateway укажите `LITELLM_URL`, `LITELLM_MODEL`, `LOCAL_MODELS_LITELLM_API_KEY` в частном окружении. Для резервного перехода на SmolLM2 подготовьте её веса. Не передавайте ключи в аргументах, репозитории и публичном демо.

Флаг `--demo-db` создаёт отдельный проект Docker Compose `sii-lab4-rag` с PostgreSQL на 127.0.0.1:55435. При запуске обновляется пароль только его роли rag_app. История сохраняется в томе. Вместо флага можно использовать подготовленную учебную базу через `SUPPORT_DB`. Не используйте рабочую базу. Для остановки учебной БД с сохранением данных выполните `docker compose -p sii-lab4-rag -f compose.yml -f compose.host.yml stop db`.

Для проверки A+ выберите Ивана Орлова и спросите «Где посмотреть присланные ребятами из этой группы практические работы?». Повторите с профилем Софьи Крыловой. Только Иван получает ссылку. У Софьи в этом сценарии остаётся ошибка маршрута, описанная в [отчёте](experiments/lab4-rag.md). В локальном режиме черновики видны в [трассировке](http://127.0.0.1:8088/traces), пользователю передаётся проверенная формулировка.

## Воспроизведение

Сохранённые A/B и проверки второго цикла пересчитываются без ключей и моделей. Для повторного живого запуска выберите новый каталог. Для четырёх режимов нужны веса и настроенный частный шлюз. Последняя команда обращается к нему по сети для 85 учебных заявок.

```powershell
& $py tests/evals/rag_report.py --verify
& $py tests/evals/semantic.py --out .local/repeat/retrieval.json
& $py scripts/rag.py control --out .local/repeat
& $py scripts/rag.py search --out .local/repeat
& $py scripts/rag.py local --out .local/repeat
& $py scripts/rag.py gateway --out .local/repeat
```

Запуск с совпадающими настройками и хешами может продолжить прерванный прогон. Для контрольного теста прав и обработки ошибок без весов выполните `& $py -m unittest discover -s tests -p rag_contract.py`. Для первичного отбора чат-моделей доступны `& $py scripts/rag_assets.py q4 lfm3` и `& $py tests/evals/pilot.py --out .local/pilot qwen q4 lfm3 smol q06`. Для q06 используйте файл Qwen3‑0.6B из ЛР2 в `.local/Qwen3-0.6B-Q8_0.gguf`. Имена и хеши зафиксированы в [настройках запуска](../scripts/local_runtime.py).

Измерения выполнены на Ryzen 7 5700U, 16 ГБ RAM, CPU. Для llama.cpp использованы 5 потоков и 6 при обработке входа, контекст 2048, один слот. Это последовательные запросы внутри каждого варианта. Прогон CI проверяет сохранённые результаты и отдельно запускает штатный CPU по всем 69 сценариям. Новые веса и доступ к рабочему API для CI не требуются.
