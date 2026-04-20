# Публикация CuporBot на GitHub

Пошаговая инструкция, как залить этот код в свой GitHub-репозиторий и запустить разработку.

## Что вы получаете в этой папке

- Полный исходный код бота (`app/`, `alembic/`, `tests/`).
- PyInstaller-конфиг и сборочные скрипты (`run.spec`, `scripts/`).
- CI/CD на GitHub Actions, настроенный на ветку `main`.
- Документацию: техническое ТЗ, UX-макеты, бизнес-документы, текущие планы (`docs/`).
- Лицензию (Proprietary), README, `.gitignore`, шаблон `.env.example`.

В папке нет секретов, БД, сборок и виртуальных окружений — всё это игнорируется в `.gitignore`.

## Шаг 1. Создать репозиторий на GitHub

1. Зайдите на github.com → `New repository`.
2. Имя: `CuporBot` (или любое своё).
3. Видимость: **Private** (это proprietary-проект).
4. **Не добавляйте** README, .gitignore, LICENSE — они уже есть.
5. Жмите `Create repository`.

## Шаг 2. Инициализировать git локально

В PowerShell или cmd, в папке `CuporBot/`:

```cmd
git init
git add .
git commit -m "chore: initial commit — CuporBot baseline"
git branch -M main
git remote add origin https://github.com/<your-user>/CuporBot.git
git push -u origin main
```

После пуша CI запустится автоматически — увидите вкладку `Actions` с прогоном lint + tests. Сборка EXE стартует следующим job только если `lint-and-test` прошёл успешно.

## Шаг 3. Настроить GitHub Actions

CI работает из коробки, но проверьте:

1. **Settings → Actions → General → Workflow permissions** — поставьте `Read and write permissions`, чтобы артефакты сборки публиковались.
2. Если нужны секреты для AI/Telegram в тестах (необязательно — есть mock-провайдер): **Settings → Secrets and variables → Actions** → добавьте `OPENAI_API_KEY`, `BOT_TOKEN`. Workflow их сейчас не использует, но пригодится для e2e.

## Шаг 4. Защитить main-ветку (опционально, но рекомендую)

**Settings → Branches → Add branch protection rule:**

- Branch name pattern: `main`
- ✅ Require a pull request before merging
- ✅ Require status checks to pass before merging → выберите `lint-and-test (3.11)` и `lint-and-test (3.12)`
- ✅ Require conversation resolution before merging

Так в `main` не попадёт код, который не прошёл тесты.

## Шаг 5. Первый локальный запуск разработчиком

```cmd
git clone https://github.com/<your-user>/CuporBot.git
cd CuporBot
scripts\dev.bat
```

`dev.bat`:
- создаёт `.venv/`
- устанавливает зависимости (`pip install -e .[dev]`)
- запускает `python -m app.main`

При первом запуске откроется графический мастер — попросит Bot Token (получить у [@BotFather](https://t.me/BotFather)) и опционально OpenAI API Key. Сохранит их в `data/config.ini`.

## Шаг 6. Сборка EXE

```cmd
scripts\build.bat
```

Получите `dist\run.exe` — onefile-сборка под Windows, без чёрного окна, с tray-иконкой. Положите в любую папку, рядом появится `data/`.

CI делает то же самое автоматически на push в `main` и публикует артефакт `run.exe` в Actions → Workflow run → Artifacts (хранится 14 дней).

## Шаг 7. Что читать дальше

- `README.md` — общий обзор и команды.
- `docs/spec/SPEC.md` — полное техническое ТЗ.
- `docs/spec/SCREENS.md` — UX-макеты экранов.
- `docs/spec/AUDIT.md` — аудит текущего состояния.
- `docs/business/КП.pdf` — коммерческое предложение.
- `docs/business/ТЗ-Следующие-доработки.pdf` — что планируется дальше.
- `docs/business/E2E-Сценарий-приёмки.pdf` — приёмочные сценарии.
- `docs/planning/PROJECT.md`, `ROADMAP.md`, `STATE.md` — текущий статус и план работ.

## Шаг 8. Ведение разработки

Принятый процесс:

1. Новая фича → отдельная ветка от `main` (`git checkout -b feat/<short-name>`).
2. Локально: тесты (`pytest`), линт (`ruff check app tests`), типы (`mypy app`).
3. Коммитим atomic-коммитами с conventional-prefix (`feat:`, `fix:`, `docs:`, `chore:`).
4. Push → Pull Request → CI зелёный → merge в `main`.
5. После merge — CI собирает свежий EXE, скачиваете из артефактов.

## Что хранится только локально, никогда не коммитится

`.gitignore` уже исключает:

- `.venv/`, `__pycache__/`, `*.egg-info/`
- `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`
- `build/`, `dist/`, `*.exe`
- `data/` — runtime-данные пользователя (БД, логи, config с токенами)
- `.env` (если создадите) — переменные окружения с секретами

Если случайно закоммитили токен — немедленно отзовите его в BotFather / OpenAI и пересоздайте.

## Контакты

По вопросам прав использования и передачи кода:
**Виктор Командин** — komandin.viktor@gmail.com
