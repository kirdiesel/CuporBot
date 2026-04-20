# Telegram AI Task Assistant

## Описание продукта

Тихий Telegram-бот для управления lifecycle задач в рабочих групповых чатах. Распознаёт задачи из естественной переписки через NLP, ведёт их через весь жизненный цикл без изменений в коммуникации команды.

## Бизнес-цель

Убрать потерю задач в переписке: автоматически фиксировать, назначать, отслеживать и закрывать задачи без ручного ввода в PM-систему.

## Стек

Python 3.11 / aiogram 3.x / SQLAlchemy 2 async / SQLite (dev) / APScheduler / Structlog

## Текущее состояние (после v2.0)

**Shipped:** v2.0 — Full Flowchart Coverage (2026-04-10)
**LOC:** ~20 400 Python · **Phases:** 16 · **Plans:** 28 · **Tests:** 249 passing

Все UC-1…UC-12 из `bot_usecases.md` реализованы. Бот готов к production-деплою.

### Реализованные возможности

- Полный task lifecycle (NEW→SENT→IN_PROGRESS→REWORK→CLOSED) через event log
- AI-extraction задач из Telegram-сообщений (assignee, deadline, priority, title)
- Multi-executor routing: split/shared tasks, observer notifications
- Auth escalation: tag→+30m→+2h→admin retry chain, /start resume
- Clarification relay: executor↔author DM relay sessions
- Edit notifications: OK/Отклонить при изменении, reassignment flow
- Offline recovery: startup sweep для stale tasks >12h
- Deadline chain: DL-0 notify, DL+2h admin, acceptance auto-close
- Button-driven UX: FSM+ForceReply inline editing, full task card buttons
- /tasks с фильтрами по роли/статусу/дедлайну, приоритет, пагинация
- Author controls: /closetask, /deletetask, /deadline, /chats, /removechat
- Settings menu с nav-вкладками, report period picker (7д/30д/всё время)

## Принципы, не нарушать

- **DM before DB** — DM к исполнителю всегда до записи в БД
- **Idempotent ingest** — повторный апдейт Telegram не создаёт дублей (dedup по message_id)
- **Single source of truth** — статусы задач только в `domain/enums.py`
- **Event log is sacred** — все переходы через TaskEvent, никаких UPDATE без event
- **Scheduler не источник правды** — только trigger; состояние в DB

## Текущий Milestone: v2.1 — Stability & UX

**Goal:** Починить все неработающие callback-кнопки и добавить постоянный вход в главное меню.

**Target features:**
- Диагностика и исправление регрессии callback-обработчиков (все DM-меню)
- Исправление кнопок task card и фильтра задач
- Постоянная кнопка "Меню" — вход в главное меню без /start

## Следующий milestone (v3.0 — Production Readiness)

Бот функционально завершён. v3.0 = production-готовность:
- Postgres вместо SQLite (WAL, concurrent writes)
- Dockerfile + docker-compose для деплоя
- CI/CD (GitHub Actions: lint, test, deploy)
- Rate limiting на Telegram-вызовы
- Мониторинг/алертинг (Prometheus + Grafana или аналог)
- Производительность: startup sweep < 5 сек на 100 сообщений

## Зависимости

- Telegram DM требует что пользователь сначала открыл /start боту
- APScheduler должен пережить перезапуск (задачи в DB, не in-memory)
- SQLite без WAL не подходит для prod нагрузки — для prod переключить на Postgres

## Принятые архитектурные решения

- CLOSED — terminal success state; новые задачи стартуют как NEW
- OPEN_TASK_STATUSES и TERMINAL_TASK_STATUSES определены один раз в domain
- TaskStateService — единственный авторитет по lifecycle mutations
- DM delivery MUST happen BEFORE any DB mutation in dispatch
- Self-task branch пропускает DM и auto-accepts
- TelegramBadRequest перехватывается вместе с TelegramForbiddenError для dm_blocked
- OVERLOAD_TASK_THRESHOLD=10 — soft warning, обходится overload_confirmed=True
- TouchPolicy — frozen dataclass в domain/enums, single source of truth для timing
- open_clarification НЕ меняет статус задачи
- approve_delegation() сбрасывает в NEW; caller должен вызвать dispatch_task()
- expire_on_commit=False на session factory — task ORM object safe post-commit
- FSM storage: MemoryStorage (достаточно для текущего масштаба; для multi-instance → Redis)

---

*Last updated: 2026-04-10 after v2.1 milestone start*
