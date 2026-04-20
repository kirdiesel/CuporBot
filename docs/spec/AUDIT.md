# ForSmarty — аудит перед переписыванием (v3)

Дата: 2026-04-17.
Скоуп аудита: UX и сценарии, архитектура и код, продуктовая логика, база данных.
Решение, зафиксированное пользователем: переписываем с нуля по новому ТЗ (`SPEC-v3.md`). Текущий код сохраняется как референс идей, а не как базовая ветка.

> Аудит проводится перед полным rewrite. Цель документа — не «починить старое», а выделить конкретные антипаттерны, чтобы не повторить их в v3.

---

## 0. Резюме

Проект функционально охватывает 12 use-case’ов из `bot_usecases.md` (полный lifecycle задач, auth-эскалации, clarification-relay, multi-executor, deadline chain, offline recovery, отчёты). В теории всё есть; на практике кодовая база накопила критическую массу проблем, которые делают её дорогой в поддержке и недетерминированной в поведении.

Главные диагнозы:

- **Handlers раздуты и нарушают слоистую архитектуру.** `callbacks.py` — 1959 строк, `commands.py` — 1273 строк. В хендлерах напрямую создаются репозитории, делаются коммиты и формируется бизнес-логика.
- **Дублирование.** Форматирование карточки задачи, апсерт пользователя, логика сессий и коммитов повторяются в 4+ местах.
- **Состояние FSM не переживает рестарт.** `MemoryStorage` в проде — баги типа `KeyError: 'task_id'` после перезапуска.
- **Неконсистентность `assignee_user_id` vs `assignee_candidates_json`** и «мёртвые» таблицы (`clarification_sessions`) / флаги (`auto_close_enabled`) без реализации.
- **UX частично не довеёден**: у кнопок «обычные» эмодзи 🔴🟡🟢📋⚡ в смешивании с premium, нет постоянной reply-клавиатуры, breadcrumb’ов, есть дубли уведомлений исполнителю.
- **BUG-линейка v2.1** (кнопки не реагируют, отсутствующие миграции, «битый HTML») документирована в `.planning/debug/buttons-not-responding.md`, но не устранена в релизной ветке.

Сохраняем на будущее только идеи и доменные концепции (state machine, touch-policy, reminder keys, event log) — код переписываем.

---

## 1. Архитектура и код

### 1.1 Границы слоёв нарушены

Правильная схема — `handler → service → repository → db`. Фактически в нескольких местах `handler → repository → db`, без сервиса. Примеры:

- `app/bot/handlers/callbacks.py` создаёт `ChatRepository`, `AiDecisionLogRepository`, `TaskRepository` прямо внутри хендлеров (блоки вокруг строк 286–288, 437–451, 467+, 1569+).
- `app/bot/handlers/commands.py` напрямую тянет `ChatRepository(session).list_all()` (около строки 400) для отображения списка чатов.
- Сервисы зовут друг друга через сырой `AsyncSession`, пересоздавая `TaskStateService(session)` при каждом вызове (`app/tasks/services/completion.py`, `app/tasks/services/dispatch.py`). Нет единого контейнера зависимостей.

Проблема: любое изменение бизнес-правила надо искать в трёх местах сразу, тесты становятся хрупкими, переиспользовать компоненты невозможно.

### 1.2 Раздутые файлы

- `app/bot/handlers/callbacks.py` — 1959 строк, 13 хендлеров разных доменов (ambiguity, completion, assignment, reminder, inbox, task card, settings, onboarding, dashboard, tasks filter, group task, deadline preset, offline recovery).
- `app/bot/handlers/commands.py` — 1273 строк, 20+ команд и приватные хелперы.
- `app/ai/service.py` — 591 строка (OpenAI + Mock + регулярки + fallback + сериализация) в одном модуле.
- `app/reminders/service.py` — 457 строк (touch-policy, селектор, сборка due, dispatch-кондиции).

На v3 эти модули разбиваются по доменам (inbox, task card, settings, onboarding, escalations и т. д.).

### 1.3 Дублирование

- `_user_label()` (callbacks.py ≈154) и `_actor_label()` (messages.py ≈88–94) решают одну задачу разными способами (один возвращает `@username`, второй HTML-ссылку).
- Форматирование карточки задачи реализовано дважды — `_build_task_card_text()` в `callbacks.py` и `_build_task_card()` в `commands.py`.
- `UserRepository(session).upsert(...)` в одной и той же форме повторяется минимум в 4 точках callbacks.py (283, 401, 471, 1642) и в commands.py. Нужен единый middleware, собирающий `actor` из `Update`.
- Паттерн `async with session_factory() as session: ... await session.commit()` разбросан по 80+ местам; в `callbacks.py` 75 вызовов `.commit()`.

### 1.4 Обработка ошибок

- Глобальный `@dispatcher.errors()` в `app/bot/bootstrap.py` логирует исключение и закрывает callback, но не перехватывает `TelegramBadRequest`/`TelegramForbiddenError` на уровне middleware — каждая функция ловит их сама «как умеет».
- `with suppress(Exception)` в `bootstrap.py:86` (удаление отложенного job’а планировщика) глотает всё подряд, включая логические ошибки.
- В `messages.py:162` присутствует голый `except Exception: pass` без логирования.
- Импорт домена внутри `try/except` (`callbacks.py:1532–1543`) — паниковый код на случай, если миграция не применена.

### 1.5 Сессии, транзакции, конкурентность

- `expire_on_commit=False` упрощает работу с ORM-объектом после `commit()`, но в нескольких местах объект используется без `refresh()`, и это уже ловится (`callbacks.py:494`) — там, где разработчик вспомнил. Остальные — бомбы.
- `TaskRepository.mark_sent()` и подобные методы меняют поле в памяти и делают `flush()` без проверки актуального статуса. Для SQLite это терпимо, для Postgres — риск гонки (нужно либо `UPDATE ... WHERE status = :expected`, либо optimistic lock через `version_id`).
- Глобальный `_timeout_scheduler` и `_session_factory` в `bootstrap.py` — глобалки, которые мешают тестам.
- `Dispatcher(storage=MemoryStorage())` — при рестарте процесса все FSM-контексты теряются. В `app/bot/handlers/fsm_input.py:32–37` код достаёт `data["task_id"]` и упадёт `KeyError` при потерянном state.

### 1.6 CallbackData и роутинг

- Все колбэки — отдельные aiogram `CallbackData` factory в `app/bot/callback_data.py`, без версионирования. Любое изменение схемы (`task_id`, `chat_id`) ломает старые сообщения, уже висящие в Telegram.
- Роутер собирается в `bootstrap.py` неструктурированно: порядок регистрации важен (кейс RPT-01 из v1.0-audit — `/report` в DM перехватывался групповым хендлером из-за отсутствия фильтра chat-type).

### 1.7 Конфигурация и секреты

- `bot_token: str = Field(default="replace-me", ...)` в `config.py:18` — позволяет запустить приложение с дефолтом и упасть только в момент обращения к Telegram.
- `openai_api_key` имеет `default=""` — то же самое.
- `.env.example` присутствует, но не все переменные описаны; нужно унифицировать с новым `Settings`.

### 1.8 Логирование

- `structlog` настроен в `app/logging.py` — хорошо, но хендлеры почти нигде не биндят контекст (`user_id`, `chat_id`, `task_id`). Трассировка инцидента упирается в ручной grep.
- Некоторые `except`-ы пишут `error=str(exc)` без `exc_info=True`, т. е. без стека.

### 1.9 Тесты

- `tests/unit` + `tests/integration`, около 249 шт.
- Нет фикстур для in-memory Bot/CallbackQuery. Хендлеры почти не покрыты unit-тестами.
- `conftest.py` минимальный; нет фабрик для пользователей, задач и чатов.
- 4 pre-existing failures не закрыты в ветке v2.0 (encoding + keyboard API mismatch).

### 1.10 Деплой и артефакты

- `Dockerfile` простой, но нет `.dockerignore`; в образ попадает `.git`, кеши, базы.
- В корне проекта — три `run*.exe` размером ~46 МБ каждый (`run.exe`, `run_new.exe`, `run_sqlite.exe`, `run_sqlite2.exe`) и `run.spec` (PyInstaller). Это легаси-способ раздавать бота пользователям Windows; в v3 его нужно или убрать совсем, или явно сделать опциональным pipeline.
- `docker-compose.yml` подразумевает сетевые сервисы (redis/postgres), но конфиг дефолтит `redis://redis:6379/0` — сработает только в Compose.

### 1.11 Ключевые выводы по коду

В v3 архитектура должна быть:

1. Чёткие слои — `bot/` только говорит с Telegram, `application/` содержит сценарии, `domain/` — модели и инварианты, `infrastructure/` — БД/внешние API/планировщики.
2. Dependency injection через один контейнер (`dishka`, простейший ручной DI или `wireup`).
3. Хендлеры — 20–40 строк. Всё остальное — в сценариях.
4. Middleware: сессия, пользователь-актор, structlog-контекст, перехват `TelegramForbiddenError`/`TelegramBadRequest`, rate-limit.
5. Persistent FSM storage (Redis).
6. Версионированные CallbackData и единый реестр экранов.
7. Минимальный набор тестов — конвейер сценария «создание → назначение → принятие → выполнение → закрытие» прогоняется сквозной фикстурой.

---

## 2. UX и сценарии бота

### 2.1 Premium-эмодзи

Помещены в `app/bot/premium_emoji.py` как enum-подобный класс `EID` с 43 ID. Функция `pe(id)` рендерит HTML-тег `<tg-emoji>`. Фолбэк — обычный Unicode.

Недостающие (из списка пользователя):

- `CRYPTOBOT` 5260752406890711732
- `ADD_TEXT` 5771851822897566479
- `RATIO` 5778479949572738874 (разрешение/формат)
- `BACK_TRIANGLE` 5951093965452382861 (если понадобится иконка «◁ Назад»; в списке пользователя указана словом — ID нужно получить при сборке v3)

«Обычные» эмодзи, которые надо выкинуть из кода и заменить на premium / убрать:

| Файл | Строки | Эмодзи | Рекомендация |
|---|---|---|---|
| `app/bot/keyboards/dashboard.py` | 126–128 | 📋 ⚡ 🔴 | Все три убираем; используем `EID.APPS`, `EID.CLOCK`, `EID.TIME_PASSED` |
| `app/bot/keyboards/task_card.py` | 19–21 | 🔴 🟡 🟢 | Оставить только цветной кружок как текстовый маркер приоритета в подписи, либо перейти на `EID.PIN` + текст «Высокий/Средний/Низкий» |
| `app/domain/enums/__init__.py` | 162–165 | 🔴 🟡 🟢 | Убрать из доменных лейблов; приоритет должен рендериться на уровне UI, а не в домене |
| `app/bot/keyboards/inbox.py` | 47–50 | `[задача]` разделитель | Заменить на секцию с `EID.FILE` и HTML `<b>` |

Везде, где кнопка строится с `icon_custom_emoji_id`, **из текста кнопки нужно убрать Unicode-эмодзи** — иначе иконка показывается дважды.

### 2.2 Клавиатуры

- `ambiguity.py` — 5 кнопок, есть «Отключить уточнения» прямо на экране ambiguity; в v3 переносим в настройки, на экране ambiguity оставляем только «Да / Нет / Позже».
- `assignment.py` — иконка `ARROW_DOWN` на кнопке «Оставить без исполнителя» (семантика «скачать» — неверно); меняем на `CROSS` или `PERSON_X`.
- `onboarding.py` — три кнопки режима напоминаний с одинаковым `BELL`; в v3 разносим на `MEGAPHONE` (чат), `BELL` (личка), `PEOPLE` (гибрид).
- `report.py` — нет эмодзи вообще; добавляем `CALENDAR` / `CLOCK`.
- `settings.py` — 15+ кнопок на одном экране, горизонтальный скролл; v3 делит на 3 вкладки.
- `task_card.py` — back-кнопка «← Мои задачи» без иконки; единая кнопка «Назад» с треугольным символом «◁» оформляется премиум-иконкой в v3.
- `dashboard.py` — role switcher (Автор/Исполнитель) использует `✓`, но без консистентной visual-схемы. Заменяем на `EID.PERSON_OK`.

Reply-клавиатуры нет вообще. В v3 появляется постоянная reply-клавиатура в DM с 3 кнопками: «Задачи», «Поручения», «Настройки» — чтобы пользователь в любой момент мог вернуться в меню без /start.

### 2.3 Тексты

- `app/bot/texts.py` (269 строк) — тональность нормальная, но:
  - Нет шаблонов для: delegation, editing, deadline reminder (DL−2h / DL at / overdue), multi-executor prompt, observer notification, переназначения активной задачи.
  - Дубли: `build_task_confirmed_text` и `build_completion_confirmed_text` — разные сценарии, но выглядят одинаково.
  - Мусорные «пояснения»: `build_accept_notification_text()` заканчивается фразой «Вы получите уведомление о завершении» — информация, которую пользователь не просил.
  - Непоследовательный регистр ролей: «исполнитель/Исполнитель», «автор/Автор».

### 2.4 Шум в группе и спам в личке

- Исполнитель в некоторых сценариях получает два сообщения подряд: общее DM-оповещение и отдельное DM с селектором вариантов (см. `handle_group_message` в `messages.py` и `_send_assignment_flow`).
- При блокировке DM бот публикует карточку с кнопкой «Взять в работу» в чат, но при этом уже повесил auth-эскалацию через 30 мин. При неудаче вторая попытка создаёт новую `AuthEscalation`, не дедуплицируя по `(task_id, user_id, role)`.
- `OverdueSweepScheduler` помечает задачу OVERDUE, но не трогает старое escalation-сообщение в чате — оно остаётся висеть.
- При перезапуске три шедулера стартуют с `next_run_time=datetime.now()` и могут одновременно отправить отложенные напоминания за несколько периодов сразу.

### 2.5 Конкретные UX-дефекты (сводка)

| № | Где | Что | Важность |
|---|---|---|---|
| 1 | `dashboard.py` | Обычные эмодзи 📋⚡🔴 в фильтрах задач | критично |
| 2 | `task_card.py` | Обычные эмодзи 🔴🟡🟢 в приоритете | средне |
| 3 | `assignment.py` | `ARROW_DOWN` для «без исполнителя» | средне |
| 4 | `onboarding.py` | BELL повторяется на двух режимах напоминаний | средне |
| 5 | `report.py` | Кнопки без иконок | средне |
| 6 | `settings.py` | 15+ кнопок на одном экране | критично |
| 7 | `inbox.py` | `[задача]` + `-- section --` вместо эмодзи | средне |
| 8 | `task_card.py` | Back-кнопка без иконки | низко |
| 9 | `texts.py` | Нет шаблонов для delegation / edit / deadline / multi-executor / observer | критично |
| 10 | `messages.py` | Двойной DM исполнителю | критично |
| 11 | `overdue_sweep.py` | Орфанные escalation-сообщения в чате | средне |
| 12 | `bot/*` | Нет reply-клавиатуры, нет постоянного меню | критично |
| 13 | `bot/*` | Нет breadcrumb’ов / заголовков экрана | средне |
| 14 | `reminders/scheduler.py` | На рестарте может пересыпать очередь | критично |
| 15 | `texts.py` | Лишний «Вы получите уведомление о завершении» | низко |
| 16 | `commands.py` | Описание обрезается до 500 символов без expandable | низко |

---

## 3. Продуктовая логика

### 3.1 AI-слой

- Два провайдера: OpenAI и Mock (regex). Промпт содержит чёткие примеры и JSON-схему.
- Извлекаемые поля: `is_task`, `confidence`, `task_summary`, `task_description`, `creator_candidate`, `assignee_candidates`, `deadline_text`, `rationale_short`, `priority`.
- `deadline_iso` объявлен в схеме, но **нигде не заполняется**: `task.deadline_at` не записывается по данным AI. Дедлайн задаётся только вручную через FSM / кнопку `deadline_preset`.
- Fallback при любом Exception — `is_task=false, confidence=0.05`.
- Нет кэша и нет идемпотентного ключа. Если Telegram пришлёт то же `message_id` дважды (retry), AI вызывается повторно.
- В `OpenAITaskDetectionService._run_json_request` ловится `Exception` широко — могут молча теряться ошибки парсинга JSON.

### 3.2 Резолвер исполнителя

- `app/tasks/resolvers/assignee.py` matching по @username (case-insensitive) и по токенам `full_name` (whole-word). Без fuzzy — «Кирилл» не найдёт «Кирилл Уваров-Смирнов».
- Диспозиции: `single`, `ambiguous`, `multi_confirmed`, `no_assignee`.
- Автор исключается из кандидатов, если не self-assignment — без явного правила «если в тексте есть `себе`/`мне`, то self».
- `creator_candidate` может быть `None` → задача создаётся без автора, после чего «принять» через manager-only ломается (см. BUG-18 ниже).

### 3.3 Lifecycle и state machine

- Enum `TaskStatus` в `app/domain/enums/__init__.py`: NEW → SENT → ACCEPTED → IN_PROGRESS → AWAITING_ACCEPTANCE → CLOSED (terminal). Дополнительно DECLINED, CANCELED, OVERDUE, DELEGATED, REWORK.
- `TaskStateService` — «официальный» owner переходов.
- Боковые переходы в обход сервиса:
  - `TaskCompletionService.apply_detection()` вызывает `TaskRepository.mark_submitted()` напрямую.
  - `OverdueSweepScheduler` зовёт `mark_overdue()` напрямую.
  - `TaskRepository.mark_*` — публичные методы без permission-проверок; любой код может поменять статус.
- Событие `TASK_REWORK_REQUESTED` объявлено, но нигде не эмитится — «мёртвый» тип.

### 3.4 Dispatch

- «DM before DB» действительно соблюдается (`app/tasks/services/dispatch.py`): сначала `_try_send_dm`, потом `dispatch_task()` (NEW → SENT). Если DM не прошла — в БД ничего не пишется, создаётся `AuthEscalation`, возвращается `dm_blocked`.
- Асимметрия: если DM прошла, но `dispatch_task` внутренне упал — у исполнителя уже есть сообщение, а задача висит в NEW.
- Self-task обходит DM и auto-accept — ок.
- Overload-гуард: `OVERLOAD_TASK_THRESHOLD = 10`, soft-блокировка с `overload_confirmed=True` override. Логика нормальная.
- Нет счётчика попыток dispatch в самой задаче (только в `AuthEscalation.retry_count`). При ручном ре-диспатче не видно истории попыток.

### 3.5 Completion

- Есть три пути: auto-complete (AI), manual close (менеджер), executor `complete_task()` (исполнитель).
- `AWAITING_ACCEPTANCE` задумана как «исполнитель сдал — автор должен принять», но:
  - `ACCEPTANCE_AUTO_CLOSE_HOURS=24` — reminder генерируется, **но задача автоматически не закрывается**. Имя вводит в заблуждение.
  - `ChatSettings.auto_close_enabled` существует как колонка, но нигде не читается.
- «Rework» (доработка) декларирована, но без хендлеров.

### 3.6 Clarification

- `ClarificationSession` таблица существует, миграция 0004 накатывает её, репозиторий есть. **Сервис и хендлеры — отсутствуют.** Это мёртвый код.
- UC-8 (relay «исполнитель ↔ автор») не реализован или реализован частично.

### 3.7 Auth-эскалации

- `AuthEscalation(user_telegram_id, role, retry_count, next_retry_at, resolved_at)`.
- Цикл: `retry=0` — тег в чат + next_retry=+2h; `retry=1` — тег; `retry=2` — DM всем админам, resolved.
- Нет unique-ограничения по `(task_id, user_telegram_id, role)` — при баге можно создать дубли.
- После `/start` пользователь «подписывается» на бота, но автоматический resume не всегда отрабатывает (в v1.0 audit это зафиксировано как полу-сделанное).

### 3.8 Reminders

- `ReminderService`: touch-policy в `DEFAULT_TOUCH_POLICY` (30 min / 2d / +24h) + deadline chain (DL−2h, DL±5min, OVERDUE, DL+2.5h admin).
- Scheduler interval — 300 сек. На рестарте стартует с `next_run_time=datetime.now()` — возможно «прорвало» для нескольких окон сразу. Нет семафора «одна отправка на `(task_id, reminder_key)`».
- Идемпотентность — через `_has_sent_reminder()`, проверка по `task_events.event_type = REMINDER_SENT`. Работает, пока БД не потеряла события; unique-индекса нет.

### 3.9 Reports

- Weekly + on-demand. Поля: open, completed, canceled, reminders, stale list (top-5 oldest open).
- Нет: разбивка по исполнителям, приоритетам, среднее время закрытия, динамика неделя-к-неделе, per-чат сводка если бот в нескольких чатах у одного менеджера.
- В `app/bot/handlers/commands.py` группа-хендлер `/report` перехватывает DM-запрос (RPT-01).

### 3.10 Settings

- `ChatSettings.reminder_mode`: CHAT_ONLY / DM_ONLY / HYBRID. HYBRID — дефолт. Логика delivery разумна.
- `ambiguity_prompts_enabled` — управляемо.
- `auto_close_enabled` — мёртвое поле.
- `weekly_report_*` — день недели + время + TZ. ОК.
- Нет настройки «чей чат считать тихим» (в v3 должен появиться режим «бот пишет только upon explicit /mention»).

### 3.11 Конкретные продуктовые баги

| ID | Место | Описание | Важность |
|---|---|---|---|
| PROD-01 | `app/ai/service.py` | `deadline_iso` объявлен, но не заполняется — дедлайны из AI не сохраняются | критично |
| PROD-02 | `app/ai/service.py:_run_json_request` | Широкий `except Exception` прячет ошибки парсинга | средне |
| PROD-03 | `app/tasks/resolvers/assignee.py` | Нет fuzzy-matching full_name; нет правила self-assignment по ключевым словам «себе/мне» | средне |
| PROD-04 | `app/tasks/services/dispatch.py` | Асимметрия: DM прошла, dispatch_task упал → задача NEW, DM orphan | критично |
| PROD-05 | `app/tasks/services/completion.py` | `mark_submitted()` в обход state service | средне |
| PROD-06 | `app/reminders/overdue_sweep.py` | `mark_overdue()` в обход state service; escalation сообщение не чистится | средне |
| PROD-07 | `app/domain/enums/__init__.py` | `ACCEPTANCE_AUTO_CLOSE_HOURS=24` — reminder есть, close нет | критично |
| PROD-08 | `app/storage/models.py:ChatSettings.auto_close_enabled` | Мёртвое поле | средне |
| PROD-09 | `app/storage/repositories/clarification_sessions.py` | Мёртвая таблица без сервиса | средне |
| PROD-10 | `app/reminders/scheduler.py` | Нет дедупликации при рестарте; можно отправить 5–6 копий | критично |
| PROD-11 | `app/storage/repositories/auth_escalations.py` | Нет уникального индекса по `(task_id, user_telegram_id, role)` | средне |
| PROD-12 | `app/storage/models.py:Task.observer_user_ids` | Observers в JSON-списке, N+1 при чтении | средне |
| PROD-13 | `app/storage/models.py:Task.assignee_candidates_json` | Денормализация рассинхронизируется с `assignee_user_id` | средне |
| PROD-14 | `app/storage/models.py:Task.completed_at` | Может быть NULL при status CLOSED | низко |
| PROD-15 | `app/domain/enums/__init__.py:TaskEventType.TASK_REWORK_REQUESTED` | Событие есть, эмиттера нет | низко |
| PROD-16 | `app/reports/service.py` | Stale list без учёта priority | низко |
| PROD-17 | `app/tasks/services/automation.py` | `creator_candidate=None` → задача без автора | критично |
| PROD-18 | `app/bot/handlers/commands.py` | Group `/report` перехватывает DM (RPT-01) | средне |
| PROD-19 | `app/bot/handlers/fsm_input.py:32–37` | `data["task_id"]` падает, если FSM state потерян (MemoryStorage + рестарт) | критично |
| PROD-20 | `app/storage/models.py:TaskEvent.created_at` | Не проиндексирован → медленные исторические запросы | средне |

---

## 4. База данных и миграции

### 4.1 Таблицы

users, chats, chat_settings, messages, tasks, task_events, ai_decision_logs, auth_escalations, clarification_sessions, bot_state. Описаны в `app/storage/models.py` (176 строк). Миграции лежат в `alembic/versions/`:

```
0001  initial schema
0002  observer_user_ids
0003  auth_escalations
0004  clarification_sessions
0005  chats.is_tracked
0006  bot_state
0007  chat_settings.auto_close_enabled
0008  tasks.priority
0009  tasks.author_notification_message_id
0010  tasks.group_claim_message_id
```

### 4.2 Проблемы схемы

- `tasks.assignee_candidates_json` и `tasks.observer_user_ids` — JSON-поля вместо отдельных таблиц. Потеря нормализации + N+1.
- `task_events.created_at` — не в индексе.
- Нет составного индекса на `(task_id, event_type)` — `_has_sent_reminder()` будет деградировать.
- Нет unique constraint в `auth_escalations` → дубли.
- Нет soft-delete на `tasks` — при CASCADE теряем историю.
- `bot.db` (рядом с кодом, 617 KB) включён в репозиторий и может быть не на последней миграции (debug-заметка `.planning/debug/buttons-not-responding.md` указывает, что миграция 0008 `priority` могла не примениться в рантайме).
- Нет механизма проверки версии схемы при старте (`alembic current` vs expected).

### 4.3 Данные, которые надо взять из старой БД в v3

Если нужно сохранить текущую историю задач — готовим скрипт `scripts/migrate_to_v3.py`, который:

1. Читает `tasks`, `task_events`, `users`, `chats`, `chat_settings`.
2. Перекладывает в новую схему (см. `SPEC-v3.md`, раздел 8).
3. Пересчитывает актуальный статус из последних событий (verification).

Если история не важна, в v3 начинаем с пустой БД и сохраняем текущую `bot.db` как архив.

---

## 5. Что унести из v2 в v3 (и что — выбросить)

Берём:

- Идею state-machine (TaskStateService) и туч-политики.
- Enum’ы статусов и событий (почти без изменений — выкидываем неиспользуемые).
- Набор reminder-ключей и их тайминги.
- ChatSettings как модель настроек чата.
- Промпт для AI-детекции задач.
- Premium-emoji реестр (`EID` + `pe`), с дозаполнением недостающих ID.
- Список 12 use-case’ов из `bot_usecases.md` — как основу спецификации (перепроверяем и уточняем).

Выбрасываем:

- Все монолитные хендлеры.
- `run*.exe` и PyInstaller-spec.
- `MemoryStorage` в проде.
- Денормализованные JSON-поля (observer, assignee candidates).
- Мёртвые флаги / таблицы (`auto_close_enabled`, `clarification_sessions` без сервиса).
- SQLite как prod-БД.
- Глобальные синглтоны (`_timeout_scheduler`, `_session_factory`).

---

## 6. Метрики «было / цель»

| Метрика | Было (v2.x) | Цель (v3) |
|---|---|---|
| LOC в одном файле handler’ов | до 1959 | ≤ 200 |
| Хендлеров в одном модуле | до 13 разных доменов | 1 домен = 1 модуль |
| Количество `session.commit()` прямо в хендлерах | 75 (только `callbacks.py`) | 0 (только в middleware/сценарии) |
| Тесты для хендлеров | ~0 | каждый экран покрыт unit-тестом с in-memory Bot |
| End-to-end сценарии в тестах | фрагментарно | 6 основных потоков с фикстурами |
| Reply-клавиатуры | 0 | 1 постоянная (главное меню) |
| Обычных эмодзи в коде | ≥ 8 мест | 0 в inline-кнопках, только fallback в `pe()` |
| FSM storage | MemoryStorage | Redis |
| Миграционный drift | есть (bot.db отстаёт) | alembic-check при старте |

---

## 7. Дорожная карта перехода

1. Утвердить `SPEC-v3.md` (см. соседний файл) — продуктовое видение, сценарии, UX, архитектура, схема БД, roadmap спринтов.
2. Создать отдельную ветку `v3` (или новый репозиторий) — не трогать `main`.
3. По спринтам из `SPEC-v3.md`: спринт 0 (инфраструктура: pyproject, dishka, Redis, alembic, тесты), спринт 1 (MVP ingest → detect → dispatch → accept → close), дальше функциональность по UC.
4. Когда v3 достигает паритета с v2 — переключаем прод, бэкапим `bot.db`, опционально мигрируем данные.

Старый код хранится в `main` как справочник до закрытия v3.

---

*Сгенерировано 2026-04-17.*
