# Normeat

Telegram-бот на polling, который считает калорийность рациона и хранит историю в MongoDB.
Все LLM-сценарии (распознавание еды по фото/аудио/тексту, советы по рецептам, недельный анализ)
обслуживает Gemini.

## Сценарии

1. **Записать приём пищи** — пользователь присылает фото еды, голосовое или текстовое описание
   (например: «капучино пол-литра без сахара»). Бот оценивает калории и БЖУ и сохраняет запись
   в `food_logs`.
2. **Что приготовить?** — пользователь описывает, что есть под рукой (текстом, фото/видео
   холодильника или голосовым), Gemini предлагает конкретный рецепт под остаток БЖУ на сегодня.
3. **Моя неделя** — текстовая сводка по калориям за последние 7 дней.

## Структура проекта

```
telegram_bot/      # всё, что относится к Telegram: поллинг, хэндлеры, клавиатуры, FSM-состояния
  bot.py              # создание Bot/Dispatcher, запуск polling
  config.py           # BotSettings — токен, allowed_user_ids, polling timeout
  keyboards.py         # inline-клавиатуры (главное меню)
  states.py             # FSM-состояния диалогов
  handlers/              # хэндлеры по сценариям (start, food_log, coach, weekly)

app/                # бизнес-логика и инфраструктура
  main.py             # entrypoint процесса
  config.py            # AppSettings — Mongo/Redis/Gemini, типизировано через pydantic
  logger.py             # настройка логирования, get_logger(__name__) в каждом модуле
  db/                     # подключение к MongoDB и репозитории коллекций
  cache/                   # Redis-кэш (пока без бизнес-логики)
  llm/                      # клиент LLM и конфиги моделей
    gemini_client.py          # клиент Gemini — распознавание еды, рецепты, ротация ключей
    schemas.py                    # общая схема ответа FoodEstimate и парсинг JSON
    configs.py                     # конфиг клиента Gemini
    prompts/                        # системные промпты
  services/                # процессы: что происходит, когда бот получает данные от пользователя
    food_log.py               # распознавание еды из фото/текста/голоса + сохранение
    coach.py                    # советы «что приготовить»
    weekly_report.py             # недельная сводка калорий
```

## MongoDB

- `user_profiles` — то, что вводит пользователь: рост, вес, ИМТ, цель, уровень активности.
  Используется для будущих расчётов нормы калорий.
- `food_logs` — фактическое потребление: что съедено, калории, БЖУ, когда, каким способом
  определено (текст/фото).

## LLM-провайдер

- **Gemini** — обслуживает все сценарии: распознавание еды (фото/аудио/текст), советы по
  рецептам, недельный анализ. Можно указать несколько ключей через запятую — клиент перебирает
  их по кругу, если очередной ключ вернул ошибку (лимит, недоступность и т.д.).

## Переменные окружения

Минимум:

```dotenv
TELEGRAM__BOT_TOKEN=...
GEMINI__API_KEYS=key1,key2
```

Опционально ограничить бота по Telegram user id:

```dotenv
TELEGRAM__ALLOWED_USER_IDS=123456789
```

Mongo/Redis по умолчанию рассчитаны на docker-compose (имена сервисов `cacounter_base` /
`cacounter_cache`):

```dotenv
MONGO__URI=mongodb://cacounter_base:27017
MONGO__DB=normeat
REDIS__URI=redis://cacounter_cache:6379/0
REDIS__KEY_PREFIX=normeat
```

## Docker

Сервисы: `cacounter_app` (бот + приложение), `cacounter_base` (MongoDB), `cacounter_cache`
(Redis).

```bash
docker compose up --build
```

## Локально

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e .
python -m app.main
```
