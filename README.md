# CuporBot

Локальный Telegram-ассистент, который превращает поручения в рабочих чатах в задачи и сопровождает их до закрытия. Windows-first: один EXE, локальная папка `data/` рядом с ним, без облака и внешних зависимостей.

## Что умеет

- Распознаёт задачи из естественной переписки (AI: OpenAI или встроенный mock-провайдер).
- Ведёт полный жизненный цикл задачи: создание → назначение → выполнение → проверка → закрытие.
- Шлёт напоминания исполнителю и автору по дедлайну и таймерам бездействия.
- Эскалация прав и реассайнмент: если исполнитель молчит — пинг, потом тег, потом переход к админу.
- Настраиваемые каналы доставки (DM, чат, гибрид) через `/settings`.
- Отчёты автору и admin: открытые, закрытые, просроченные задачи за период.
- Tray-иконка и мастер первого запуска (Bot Token / OpenAI Key) — без редактирования конфигов вручную.

Подробное ТЗ — `docs/spec/SPEC.md`. UX-макеты — `docs/spec/SCREENS.md`. Бизнес-документы (КП, ТЗ, сценарии приёмки) — `docs/business/`.

## Стек

- Python 3.11 / 3.12
- aiogram 3.x — Telegram-слой
- SQLAlchemy 2 async + aiosqlite + Alembic — хранилище и миграции
- APScheduler — напоминания, отчёты, таймеры
- Pydantic 2 / pydantic-settings — конфиг
- structlog — структурные логи
- pystray + Pillow — иконка в трее
- PyInstaller — onefile-сборка под Windows

## Запуск (разработка)

Требуется Python 3.11 или 3.12 и Git.

```cmd
git clone https://github.com/<owner>/CuporBot.git
cd CuporBot
scripts\dev.bat
```

`dev.bat` создаёт `.venv/`, ставит зависимости и запускает `python -m app.main`. При первом запуске откроется графический мастер: попросит Bot Token, опционально OpenAI API Key — и сохранит всё в `data/config.ini`.

Альтернатива вручную:

```cmd
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
python -m app.main
```

### Переменные окружения (опционально)

Конфигурация по умолчанию хранится в `data/config.ini`. Любое поле можно переопределить переменной окружения вида `FORSMARTY_<section>__<field>` — пример смотри в `.env.example`.

## Тесты

```cmd
.venv\Scripts\activate
pytest
```

Линтер и тайп-чекер:

```cmd
ruff check app tests
mypy app
```

## Сборка EXE

```cmd
scripts\build.bat
```

На выходе — `dist\run.exe` (onefile, без чёрной консоли). Кладёте в отдельную папку, запускаете. Рядом появится `data/` с БД, логами и конфигом. Обновление — просто замените `run.exe` новой версией, `data/` не трогайте.

PyInstaller-конфиг: `run.spec`.

## Структура

```
app/
  bot/              Telegram-слой (handlers, keyboards, middleware, FSM)
  application/      use-case'ы (ingest, tasks, reminders, reports, settings)
  domain/           чистые типы (статусы, переходы, политики)
  infrastructure/   БД, AI, планировщик, tray, telegram-клиент
  ui_setup/         мастер первого запуска (tkinter)
  config.py / logging.py / main.py / paths.py / container.py
alembic/            миграции схемы БД
tests/              pytest (unit + integration)
scripts/            dev.bat, build.bat, import_env.py
docs/
  spec/             SPEC, SCREENS, AUDIT — техническое ТЗ и аудит
  business/         КП, E2E-сценарии, отчёты
  planning/         PROJECT, ROADMAP, STATE — планы и текущий статус
.github/workflows/  CI: ruff + mypy + pytest + сборка EXE
run.spec            PyInstaller spec
```

## CI/CD

`.github/workflows/ci.yml` запускает на каждом push/PR в `main`:

1. ruff + mypy + pytest на Python 3.11 и 3.12 (Ubuntu).
2. После зелёных тестов на push в `main` — сборка `run.exe` на Windows и публикация артефакта.

> Workflow по умолчанию настроен на ветку `main`. Если вы используете другую — поправьте `branches:` в `.github/workflows/ci.yml`.

## Принципы архитектуры

- **TaskStateService** — единственный источник правды по lifecycle; хендлеры не мутируют статус напрямую.
- **Event log** — каждый переход пишет `TaskEvent` (audit + восстановление).
- **DM before DB** — DM исполнителю всегда до записи мутации в БД.
- **Idempotent ingest** — повторный апдейт от Telegram не создаёт дублей (dedup по `message_id`).
- **Single source of truth для статусов** — в `app/domain/enums.py`.
- **Scheduler — только триггер**; состояние всегда в БД (SQLite + WAL).

## Лицензия

Proprietary. См. [LICENSE](LICENSE). Использование, распространение и модификация — только с письменного согласия правообладателя.

## Публикация на GitHub

Пошаговая инструкция: [GITHUB_SETUP.md](GITHUB_SETUP.md).

## Контакты

- Текущий мейнтейнер: Виктор (komandin.viktor@gmail.com)
