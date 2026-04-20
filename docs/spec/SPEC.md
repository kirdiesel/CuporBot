# ForSmarty v3 — техническое задание

> Переписываемая с нуля версия. Windows-first. Локальное хранилище. Тихий в чате, удобный в ЛС.
> Автор: Виктор · Дата: 2026-04-17 · Версия SPEC: 3.1 (после согласования механик).

Старый SPEC 3.0 сохранён в `.planning/v3/SPEC.old.md` как исторический референс.

---

## 1. Продуктовое видение

**ForSmarty v3** — локальный Telegram-ассистент, который помогает команде не терять поручения в рабочих чатах. Он слушает переписку, распознаёт поручения через AI, заводит задачу, ведёт её по пути «создано → принято → сдано → закрыто» с аккуратным сопровождением в личных сообщениях. В общий чат почти ничего не пишет — только реакция ✓ на исходное сообщение. Карточка появляется в чате лишь тогда, когда ЛС недоступна.

Ключевые принципы v3:

1. **Чат — для общения.** Боту там почти нечего делать. Всё управление — в ЛС.
2. **Каждый автор — менеджер своих задач.** Нет роли «админ чата». Закрывать/отменять чужие задачи нельзя. Эскалация через 24 ч — это усиленный сигнал автору, а не DM «админу».
3. **Никакого шума при двойной уверенности.** Ставим ✓ на исходное сообщение, задача уходит в ЛС. Всё.
4. **Когда ЛС недоступна — одна карточка в чате, которая эволюционирует.** Редактируем то же сообщение, не плодим хвосты.
5. **Кнопки понимают, кому они адресованы.** Чужие клики — вежливый alert «Эта кнопка не для вас», без изменения состояния.
6. **AI не принимает решения за человека.** Автосоздание только при confidence ≥ 0.85. Ниже — спрашиваем в ЛС. AI накапливает мягкую память предпочтений, но не auto-assigns.
7. **Работает локально на Windows.** Один EXE + папка `data/` рядом. Открыл, вошёл в tray, пользуешься. Без Docker/Redis/Postgres.
8. **Готов к прод-деплою, но не требует его.** Архитектура DI-friendly; переключение на Postgres + Redis — конфигурационное, не архитектурное.

### Что бот делает

- Слушает текстовые сообщения в подключённых чатах (групповых и каналах с обсуждением).
- Через AI выделяет поручения, определяет автора, исполнителя, дедлайн, приоритет, признак «самоназначение».
- Создаёт задачу в локальной SQLite-базе.
- Пишет исполнителю в ЛС карточку с кнопками. Если ЛС заблокирована — постит карточку в общий чат с тегами и кнопками, работающими только для нужных людей.
- Ведёт жизненный цикл задачи, напоминает, эскалирует, собирает еженедельный отчёт.
- Учится на неявных сигналах: кто подхватил задачу → в следующий раз поднимет его в кандидаты.

### Что бот НЕ делает

- Не заменяет PM-систему. Без проектов, спринтов, канбана.
- Не ведёт переписку в чате от имени бота, кроме эволюционирующей карточки поручения.
- Не работает с голосовыми/видео/файлами — только текст (на MVP).
- Не делает auto-close по молчанию — всегда ждём явного действия автора.
- Не назначает задачу по своему усмотрению — при неопределённости всегда спрашивает автора.

---

## 2. Роли и инварианты

### 2.1 Роли

| Роль | Кто это | Где находится | Что может |
|---|---|---|---|
| **Автор (author)** | Отправитель исходного сообщения | ЛС (управляет) + чат (прочитал) | Создаёт поручение (неявно через AI), меняет исполнителя/срок, отменяет, закрывает, утверждает rework и delegation |
| **Исполнитель (assignee)** | Назначен на задачу | ЛС (получает карточку) | Принять / отклонить / уточнить / делегировать / сдать |
| **Наблюдатель (observer)** | Второй участник «общей» задачи | ЛС (read-only уведомление) | Только видит статус |
| **Участник чата (member)** | Любой другой человек в чате | Чат | Может тапнуть «Взять в работу» на карточке в чате, если бот не знает исполнителя |

Роли привязаны к конкретной задаче, не к чату. Один человек может быть автором одной задачи и исполнителем другой.

### 2.2 Статусы задачи

```
NEW              — создана, но ещё не ушла исполнителю (сразу после ingest + detection)
SENT             — уходит исполнителю (DM ушла / карточка в чате опубликована)
ACCEPTED         — исполнитель нажал «Принять»
IN_PROGRESS      — фактически = ACCEPTED; оставляем одно из двух (используем IN_PROGRESS, ACCEPTED не используем)
REWORK           — автор отправил на доработку
AWAITING_ACCEPTANCE — исполнитель нажал «Готово», ждём реакции автора
CLOSED           — terminal: автор принял результат
DECLINED         — terminal: исполнитель отказался
CANCELED         — terminal: автор отменил
```

`ACCEPTED` и `IN_PROGRESS` сливаем в один статус `IN_PROGRESS` — разделение в v2 только путало. Все прочие (DELEGATED, OVERDUE как отдельный статус) убираем: `OVERDUE` — это атрибут «дедлайн в прошлом», а не статус, отображается в UI через флаг.

### 2.3 Инварианты

- Смена статуса = одна транзакция, в которой и обновление `tasks`, и запись события `task_events`, и регистрация/отмена джобов планировщика.
- Единственная точка смены статуса — `TaskStateService`. Нигде больше «голых» UPDATE `tasks.status`.
- У задачи в `CLOSED`/`CANCELED`/`DECLINED` — `completed_at IS NOT NULL`.
- Для каждого `(task_id, reminder_key)` — максимум одна запись в `sent_reminders`. Повторные отправки блокируются UNIQUE-ключом.
- `assignee_user_id IS NOT NULL` для задач в статусах SENT/IN_PROGRESS/REWORK/AWAITING_ACCEPTANCE/CLOSED.
- Наблюдатели хранятся в отдельной таблице `task_observers`, не в JSON-списке.
- `deadline_at` — опционально. Задача без deadline не попадает в deadline-цепочку.
- Идемпотентность ingest: пара `(chat_id, telegram_message_id)` уникальна; повторный update от Telegram не создаёт дубля.

---

## 3. Use-case’ы

Ниже — сквозные пользовательские сценарии. Каждый пронумерован и содержит триггер, основной поток, edge-case’ы.

### UC-1. Приход сообщения в чате → ingest

- **Триггер:** бот получает update с сообщением из tracked-чата.
- **Поток:**
  1. Сохраняем `messages` (upsert по `(chat_id, telegram_message_id)`).
  2. Если это reply — приклеиваем reply-контекст в payload для AI.
  3. Ставим в очередь детекции (MVP — синхронно, внутри хендлера).
- **Edge-case:** сообщение старое (> 12 ч, оффлайн-recovery) → перед созданием задачи спрашиваем автора «это ещё актуально?».

### UC-2. AI-детекция

- **Триггер:** сообщение в ingest-очереди.
- **Поток:**
  1. Собираем prompt: текст сообщения, reply-контекст, список участников чата (username + имя), TZ чата, топ-3 `user_signals` по хешу ключевых токенов сообщения (AI-память, см. §6.5).
  2. Вызываем провайдер детекции (OpenAI-совместимый endpoint).
  3. Pydantic-валидация ответа (см. §6.2). Fallback при провале схемы — «не задача, 0.05 confidence».
  4. Логируем в `ai_decision_logs` с `input_snapshot`, `output_snapshot`, `prompt_version`, `model_name`, `confidence`.
- **Развилки по confidence:**
  - `≥ 0.85` → UC-3 (автосоздание).
  - `0.50..0.85` → UC-2.5 (уточнение у автора).
  - `< 0.50` → игнор, только лог.

### UC-2.5. Ambiguity prompt автору

- **Триггер:** confidence в промежуточной зоне.
- **Поток:**
  1. Бот шлёт автору в ЛС: «Похоже, это поручение, но я не уверен. Создать задачу?» + короткая цитата исходного текста.
  2. Кнопки: «Да, создать», «Нет, пропустить», «Позже напомнить».
  3. При «Позже» — откладываем на 1 ч, потом повторяем вопрос один раз. Если снова нет ответа — забываем.
- **Если ЛС автора заблокирована:** молча логируем AI-решение, в чат ничего не постим (шуметь не будем по мутной гипотезе).

### UC-3. Автосоздание задачи

Вложенные сценарии по тому, удалось ли определить исполнителя.

#### UC-3A. Исполнитель определён однозначно

- **Поток:**
  1. Создаём `Task` (status=NEW), событие `TASK_CREATED`.
  2. Пробуем отправить DM исполнителю (см. UC-4).
  3. Ставим реакцию ✓ на исходное сообщение в чате.
  4. DM автору: «Задача #N назначена @Иван» с кнопками «Открыть», «Сменить исполнителя», «Срок», «Отменить».
  5. Если DM автору не дошла — отдельный auth-flow (§7.2).

#### UC-3B. Исполнитель не определён / не уверен

- **Поток:**
  1. Создаём `Task` (status=NEW, assignee_user_id=NULL), событие `TASK_CREATED`.
  2. DM автору: «Кому назначить?» + список кандидатов (до 8 кнопок) + «Ввести @username» + «Пусть возьмёт сам».
  3. Ставим ✓ на исходное сообщение.
  4. Если автор выбрал → задача получает assignee, далее UC-4. Если «Пусть возьмёт сам» — постим карточку в чат (UC-3C), без тегов.
  5. Если автор НЕ ответил за 15 мин → UC-3C (chat-fallback).
- **Если ЛС автора заблокирована:** сразу UC-3C.

#### UC-3C. Chat-fallback (карточка в чате с кандидатами)

- **Триггер:** автор проигнорировал DM или его ЛС заблокирована.
- **Поток:**
  1. Постим в чат короткую карточку:
     ```
     📎 Поручение #N
     От: @viktor
     «{короткий summary}»

     Кто возьмёт?  → {теги кандидатов @Иван @Петя}
     [Взять в работу]
     ```
  2. Сохраняем `group_claim_message_id` в `task_events`.
  3. Кнопка работает **только** для тегнутых `user_id`. Клик от других — callback.answer(alert=«Эта кнопка для {@Иван, @Петя}»).
  4. Кто нажал → становится `assignee`, задача → SENT, карточка в чате эволюционирует (см. §4.2), в `user_signals` пишем сигнал `claimed_via_chat`.
  5. Если никто не нажал за 24 ч → карточка редактируется в «Никто не взял» + кнопка убирается, автор получает DM «Задача #N не найдена исполнителя».

#### UC-3D. Self-task

- **Триггер:** AI вернул `self_assignment=True` ИЛИ единственный кандидат = автор.
- **Поток:**
  1. Создаём `Task` (status=IN_PROGRESS, assignee = author).
  2. Автору в ЛС одно сообщение: «Задача #N зарегистрирована за вами» + кнопка «Готово» + «Подробности».
  3. Никаких DM «другому» — это та же ЛС, что уже открыта.

### UC-4. Dispatch в ЛС исполнителя

- **Триггер:** появился assignee, задача в NEW, надо отправить.
- **Поток:**
  1. Пытаемся отправить DM c карточкой (см. §4.1).
  2. **Успех:** status → SENT, событие `TASK_SENT`, регистрируем touch-цепочку (§7.1) и deadline-цепочку (если есть). Ставим ✓ на исходное сообщение в чате.
  3. **DM исполнителю заблокирована:** событие `TASK_DISPATCH_FAILED`, постим в чат карточку с кнопкой «Принять в работу» (только для исполнителя, см. UC-3C-подобно), запускаем auth-escalation `role=executor` (§7.2). Статус остаётся NEW до первого клика или явной авторизации.
  4. **DM автору заблокирована** (обнаруживается на попытке уведомить о действиях) → auth-escalation `role=author`.

### UC-5. Карточка задачи у исполнителя (ЛС)

Компактная карточка (см. §4.1 формат). По статусу:

- **SENT:** [Принять] [Отклонить] / [Уточнить] [Делегировать] / [Открыть в чате]
- **IN_PROGRESS:** [Готово] / [Уточнить] [Делегировать]
- **REWORK:** [Готово] / [Уточнить]
- **AWAITING_ACCEPTANCE:** read-only, «Ждём решения автора» + [Открыть в чате]
- **CLOSED / CANCELED / DECLINED:** read-only, итоговая надпись.

### UC-6. Принятие

- **Триггер:** исполнитель жмёт «Принять».
- **Поток:** status NEW/SENT → IN_PROGRESS, событие `TASK_ACCEPTED`. Карточка у исполнителя обновляется (IN_PROGRESS-набор кнопок). Автору DM: «@Иван принял задачу #N». В чате — если там висит карточка — редактируем её (см. §4.2).

### UC-7. Отклонение

- **Триггер:** «Отклонить».
- **Поток:** ForceReply «Напишите причину» → причина сохраняется в `task_events.payload`, status → DECLINED. Автору DM с причиной + кнопки [Назначить другого] [Переотправить тому же] [Отменить].
- Повторная отправка тому же → status возвращается в NEW, следует UC-4.

### UC-8. Уточнение (clarification)

- **Триггер:** «Уточнить».
- **Поток:**
  1. Создаём `clarification_session` (status=open, expires_at=now+48h).
  2. ForceReply у исполнителя → текст вопроса.
  3. Автору DM: «@Иван спрашивает по задаче #N: {вопрос}» + кнопка «Ответить».
  4. ForceReply у автора → текст ответа.
  5. Исполнителю DM с ответом + кнопка «Задать ещё вопрос» / «Вернуться к задаче».
  6. В карточке обеих сторон появляется блок Q/A (expandable blockquote, последние 3 реплики).
  7. Сессия закрывается: вручную (кнопка «Закрыть вопрос»), автоматически через 48 ч без активности, или при переходе задачи в терминальный статус.

### UC-9. Делегирование

- **Триггер:** «Делегировать».
- **Поток:**
  1. Исполнитель выбирает нового исполнителя (кнопки-кандидаты + «Ввести @username»).
  2. ForceReply «Коротко опишите причину».
  3. Автору DM: «@Иван предлагает делегировать задачу #N на @Петю. Причина: …» + [Подтвердить] [Отклонить].
  4. **Подтверждено:** `assignee` меняется на нового, событие `DELEGATION_APPROVED` + `ASSIGNEE_CHANGED`, status → SENT, идём в UC-4 для нового исполнителя. Старому исполнителю DM: «Задача #N передана @Петя».
  5. **Отклонено:** status не меняется, исполнителю DM: «Автор отклонил передачу задачи #N. Причина: …».

### UC-10. Сдача и приёмка

- **Триггер:** исполнитель жмёт «Готово».
- **Поток:**
  1. Опциональный ForceReply «Добавить комментарий?» (кнопка «Пропустить» есть).
  2. status → AWAITING_ACCEPTANCE, событие `TASK_SUBMITTED`.
  3. Автору DM: «@Иван сдал задачу #N {комментарий}» + [Принять] [На доработку] [Открыть в чате].
  4. **Принять:** status → CLOSED. Исполнителю DM: «Задача #N принята ✓».
  5. **На доработку:** ForceReply «Что поправить?» (обязательное поле). Сохраняется в `task_events.payload`, status → REWORK, исполнителю DM: «Автор просит доработать задачу #N. Комментарий: …» + карточка REWORK.
  6. Цикл можно повторять сколько угодно раз.
- **Acceptance-timer:** +4 ч — напоминание автору в ЛС «Не забудьте проверить #N». +24 ч — повторное. Автозакрытия нет.

### UC-11. Редактирование задачи автором

- **Триггер:** автор в ЛС открыл карточку → «Редактировать» / «Срок» / «Сменить исполнителя».
- **Поток:**
  - **Заголовок / описание:** ForceReply с текущим значением.
  - **Срок:** сначала 4 пресета (Завтра 18:00 / +3 дня / +неделя / +2 недели), ниже — «Ввести вручную» → ForceReply, парсим через `dateparser` в TZ чата.
  - **Исполнитель:** список кандидатов + «Ввести @username» + «Снять назначение».
- **Статус-aware поведение:**
  - Задача в NEW/SENT (ещё не принята) → молча обновляем, исполнителю новая карточка (edit_message_text).
  - Задача в IN_PROGRESS/REWORK → исполнителю DM: «Автор изменил задачу #N: {diff}» + [Ок] [Отклонить изменения]. «Отклонить» — возвращаем предыдущие значения, автору уведомление «Исполнитель отклонил изменения».
- При смене assignee на активной задаче — старому DM «Задача #N переназначена», новому — UC-4 с нуля.

### UC-12. Напоминания и эскалации (см. §7)

Общая матрица:

| Триггер | +T | Адресат | Действие |
|---|---|---|---|
| TASK_SENT | 30 мин | исполнитель ЛС | Мягкий напомин |
| TASK_SENT | 2 ч | исполнитель ЛС | Второй напомин |
| TASK_SENT | 24 ч | автор ЛС | «Исполнитель не реагирует на задачу #N» |
| TASK_SUBMITTED | 4 ч | автор ЛС | «Проверьте работу по #N» |
| TASK_SUBMITTED | 24 ч | автор ЛС | Повтор предыдущего |
| DL − 2 ч | исполнитель ЛС | «Через 2 ч дедлайн по #N» |
| DL ± 5 мин | исполнитель + автор ЛС | «Дедлайн по #N сейчас» |
| DL + 30 мин | исполнитель + автор ЛС | Флаг `is_overdue=true`, уведомление |
| DL + 2 ч | автор ЛС | Эскалация автору (усиленный сигнал) |
| dispatch blocked | 0 | исполнитель чат-тег | Карточка в чате (UC-4) |
| dispatch blocked | +2 ч | исполнитель чат-тег | Повтор тега, ограниченный 1 раз |
| dispatch blocked | +24 ч | автор ЛС | «Исполнитель не авторизовался, задача #N стоит» |

### UC-13. Множественные исполнители

- **Триггер:** AI вернул `assignee_candidates` длиной > 1 и не может выделить одного (см. §6.4).
- **Поток:**
  1. DM автору: «Назначить каждому отдельную задачу или одну общую?» + [Отдельные] [Одна общая] [Выбрать одного].
  2. **«Отдельные»** → создаём N задач, каждая идёт через UC-4 (dispatch каждому в ЛС).
  3. **«Одна общая»** → одна задача, основной assignee = первый кандидат (или AI выбирает по сигналам), остальные — записи в `task_observers`. Наблюдатели получают read-only DM «Вы в копии по задаче #N».
  4. **«Выбрать одного»** → возвращаемся к обычному UC-3B.
  5. **Автор не ответил за 15 мин** → постим карточку в чат, тегаем всех кандидатов, кнопка «Взять в работу» работает только для них; первый, кто нажал, становится исполнителем; кнопка убирается из карточки.
- При этом кандидат, который взял задачу из чата → `user_signals` +weight для него по данному `topic_signature`.

### UC-14. Навигация в ЛС

- **Reply-клавиатура (постоянная, после /start):**
  - Ряд 1: «Мои задачи»
  - Ряд 2: «Мои поручения»
  - Ряд 3: «Настройки»
- **«Мои задачи»** → список с фильтрами (Активные / Ожидают решения / Просроченные / Все). Каждая — кнопкой «#N · {title}», по клику — карточка.
- **«Мои поручения»** → то же, но где я автор.
- **«Настройки»** → «Чаты» (список подключённых) → настройки конкретного чата (§5) + «Личные предпочтения» (язык, TZ по умолчанию).

### UC-15. Настройки чата

Три вкладки:

1. **Общее:** режим напоминаний (ЧАТ / ЛС / ГИБРИД), AI-уточнения вкл/выкл, язык карточек, TZ, пресет таймингов напоминаний (быстрые / дефолт / медленные).
2. **Отчёт:** еженедельный отчёт вкл/выкл, день недели, время, формат.
3. **Опасная зона:** отключить бота в чате (is_tracked=false), очистить историю задач.

### UC-16. Еженедельный отчёт

Отправляется в ЛС автору (тому, кто подключил чат) или по требованию через «Настройки → Отчёт → Получить сейчас». Один раз в неделю в заданный день/время.

Разделы:
- Открытые задачи: количество + топ-5 самых старых.
- Выполнено за неделю: количество + разбивка по исполнителям.
- Просрочено: количество + список.
- Нагрузка: кто сколько задач получил / закрыл.
- Accuracy AI (optional): доля `ambiguity_prompts` с «Нет», доля отмен.

### UC-17. Onboarding

- **Триггер:** бот добавлен в чат.
- **Поток:**
  1. Бот находит того, кто добавил (event `my_chat_member` с `from_user`).
  2. В чат одно короткое сообщение: «Я подключён. @{добавивший}, напишите мне в ЛС, настрою».
  3. В ЛС «добавившему» — 3-экранный гайд («Что я умею» → «Настройки» → «Проверка»).

### UC-18. Offline recovery

- **Триггер:** старт бота.
- **Поток:**
  1. Читаем `bot_state.last_online_at`.
  2. Записываем `last_online_at = now()`.
  3. Telegram сам отдаст updates за время оффлайна через getUpdates offset.
  4. При ingest любое сообщение со `created_at < last_online_at - 12h` помечается флагом «старое» — детекция делается, но перед созданием задачи — промпт автору «это ещё актуально?».

---

## 4. UX

### 4.1 Карточка задачи в ЛС исполнителя

Компактный формат (HTML, parse_mode=HTML):

```
<tg-emoji emoji-id="5870528606328852614">📁</tg-emoji> <b>#123 · Подготовить презентацию</b>

<tg-emoji emoji-id="5870994129244131212">👤</tg-emoji> От: @viktor
<tg-emoji emoji-id="5890937706803894250">📅</tg-emoji> Срок: <b>22.04 в 18:00</b>
<tg-emoji emoji-id="5886285355279193209">🏷</tg-emoji> Приоритет: высокий

<blockquote expandable>Полный текст поручения из сообщения…</blockquote>
```

Отсутствие поля — скрываем строку (если нет срока — строки «Срок» нет; если приоритет «none» — строки «Приоритет» нет). Никаких «—» заглушек.

Кнопки по статусу — см. UC-5. Премиум-эмодзи только через `icon_custom_emoji_id`; в тексте кнопок — только слово.

### 4.2 Карточка в чате: матрица эволюции

Карточка в чате = одно сообщение (`chat_id`, `group_claim_message_id`), которое **редактируется** при смене состояния. Постим её только когда:
- исполнитель не определён и автор проигнорировал DM (UC-3C);
- dispatch в ЛС исполнителю не прошёл (UC-4);
- множественные исполнители и автор проигнорировал (UC-13).

Иначе в чате — только реакция ✓ на исходное сообщение.

#### Фаза A: «Кто возьмёт?» (assignee=NULL)

```
<b>#123 · Подготовить презентацию</b>

<tg-emoji>👤</tg-emoji> От: @viktor
<tg-emoji>📎</tg-emoji> Ждёт исполнителя

Кто берёт? → @Иван @Петя
```
Кнопка: `[Взять в работу]` (icon PERSON_OK). Работает только для тегнутых user_id (или для всех, если автор выбрал «Пусть возьмёт сам»). Чужой клик → alert «Эта кнопка для {@Иван, @Петя}».

#### Фаза B: «Ждёт принятия» (assignee определён, dispatch заблокирован)

```
<b>#123 · Подготовить презентацию</b>

<tg-emoji>👤</tg-emoji> От: @viktor · Исполнитель: @Иван
<tg-emoji>🔔</tg-emoji> Жду принятия (DM недоступен)

Чтобы принять — @Иван, нажмите ниже.
```
Кнопки: `[Принять в работу]` (только для @Иван) · `[Открыть у меня]` (deep-link в ЛС бота).

#### Фаза C: «В работе»

```
<b>#123 · Подготовить презентацию</b>

<tg-emoji>👤</tg-emoji> От: @viktor · Исполнитель: @Иван
<tg-emoji>✍</tg-emoji> В работе
```
Кнопки: `[Готово]` (только для @Иван).

#### Фаза D: «На приёмке»

```
<b>#123 · Подготовить презентацию</b>

<tg-emoji>👤</tg-emoji> От: @viktor · Исполнитель: @Иван
<tg-emoji>🎁</tg-emoji> Сдано, ждём проверки
```
Кнопки: `[Принять работу]` (только для @viktor) · `[На доработку]` (только для @viktor).

#### Фаза E: «Закрыто»

```
<b>#123 · Подготовить презентацию</b>

<tg-emoji>👤</tg-emoji> От: @viktor · Исполнитель: @Иван
<tg-emoji>✅</tg-emoji> Выполнено · 22.04 в 15:42
```
Кнопок нет (reply_markup=None).

#### Фаза F: «Отменено / Отклонено»

```
<b>#123 · Подготовить презентацию</b>

<tg-emoji>❌</tg-emoji> Отменено автором
```
Кнопок нет.

#### Фаза G: «Никто не взял»

```
<b>#123 · Подготовить презентацию</b>

<tg-emoji>⏰</tg-emoji> Никто не взял за 24 часа
```
Кнопок нет.

### 4.3 Правила кнопок в чате

- У каждой кнопки есть `allowed_user_ids: list[int]`. Сохраняется в `task_events.payload` на момент публикации.
- Перед любым действием в хендлере проверяем `callback.from_user.id in allowed_user_ids`. Если нет — `callback.answer("Эта кнопка для @X", show_alert=True)`.
- `allowed_user_ids` обновляется при смене статуса (фаза A → B → C…).

### 4.4 Главное меню в ЛС

- Reply-клавиатура (после `/start`, persistent):
  - «Мои задачи»
  - «Мои поручения»
  - «Настройки»
- При клике на любую reply-кнопку бот отвечает сообщением с inline-меню соответствующего раздела.
- Inline-меню всегда имеет заголовок в `<b>` и breadcrumb (например, `Настройки → Чат «Команда ABC» → Общее`).
- Кнопка «Назад» (◁) в inline-меню — icon ARROW_DOWN.

### 4.5 Premium-эмодзи

Реестр расширяется относительно v2:

| Name | ID | Где применяем |
|---|---|---|
| SETTINGS | 5870982283724328568 | Настройки |
| PROFILE | 5870994129244131212 | От кого / исполнитель |
| PEOPLE | 5870772616305839506 | Делегировать, выбор кандидатов |
| PERSON_OK | 5891207662678317861 | Взять в работу, Самоназначение |
| PERSON_X | 5893192487324880883 | Снять назначение |
| FILE | 5870528606328852614 | Заголовок задачи |
| SMILE | 5870764288364252592 | Onboarding |
| CHART_UP | 5870930636742595124 | Отчёт |
| CHART_BAR | 5870921681735781843 | Статистика |
| HOME | 5873147866364514353 | Главное меню |
| LOCK | 6037249452824072506 | Опасная зона |
| UNLOCK | 6037496202990194718 | Разблокировать |
| MEGAPHONE | 6039422865189638057 | Режим «ЧАТ» |
| CHECK | 5870633910337015697 | Принять / Готово / ✓ |
| CROSS | 5870657884844462243 | Отклонить / Отменить |
| PENCIL | 5870676941614354370 | На доработку / Редактировать |
| TRASH | 5870875489362513438 | Удалить чат |
| ARROW_DOWN | 5893057118545646106 | Назад / Свернуть |
| PAPERCLIP | 6039451237743595514 | Задача-карточка |
| LINK | 5769289093221454192 | Открыть в чате |
| INFO | 6028435952299413210 | Ambiguity prompt |
| BOT | 6030400221232501136 | Первое приветствие |
| EYE | 6037397706505195857 | Наблюдатель |
| EYE_HIDDEN | 6037243349675544634 | AI-уточнения выкл |
| SEND_UP | 5963103826075456248 | Уведомление автору |
| BELL | 6039486778597970865 | Напоминание / Режим «ЛС» |
| PARTY | 6041731551845159060 | Готово / Сдано |
| WRITE | 5870753782874246579 | Уточнить / Ввести вручную |
| PIN | 6042011682497106307 | Задача-item в списке |
| BOX | 5884479287171485878 | Архив |
| CALENDAR | 5890937706803894250 | Срок / Дедлайн |
| TAG | 5886285355279193209 | Приоритет |
| TIME_PASSED | 5775896410780079073 | Просрочено |
| APPS | 5778672437122045013 | Мои задачи (список) |
| CLOCK | 5983150113483134607 | Часы / таймер |
| LOADING | 5345906554510012647 | В процессе (редко) |
| CRYPTOBOT | 5260752406890711732 | (резерв) |
| ADD_TEXT | 5771851822897566479 | Добавить текст / описание |
| RATIO | 5778479949572738874 | (резерв) |

Обычные Unicode-эмодзи в inline-кнопках **запрещены**. В тексте сообщений — только через `pe(EID.X)`. Fallback в `pe()` показывает обычный Unicode пользователям без Premium.

### 4.6 Язык и тональность

Русский, «вы»-форма, короткие фразы, без воды. Примеры-ориентиры:

- Ambiguity: «Похоже, это задача. Создать её?»
- Accept → author: «@Иван принял задачу #123.»
- Submit → author: «@Иван сдал #123. Проверьте.»
- Rework → executor: «Автор просит поправить #123. Комментарий: {…}»
- Close → executor: «#123 принята. Спасибо.»
- Overdue: «#123 просрочена.»
- Clarification → author: «@Иван спрашивает по #123: {…}»

### 4.7 Стиль форматирования

- Весь текст в `parse_mode=HTML`.
- `<b>` для заголовков, `<blockquote expandable>` для длинного описания (сворачивается по умолчанию).
- Премиум-эмодзи в начале строки-раздела, не разбрасываем по всему тексту.
- В рядах inline-кнопок максимум 2 кнопки, в карточке — максимум 5 строк кнопок.

---

## 5. Архитектура

### 5.1 Принципы (после дискуссии)

- **Windows-first.** Один EXE, всё рядом. SQLite + aiosqlite. FSM в ту же базу. APScheduler с SQLAlchemy jobstore.
- **Слоистость.** `bot / application / domain / infrastructure`. Границы проверяются импортами (domain ни от кого не зависит, bot не ходит в infrastructure напрямую).
- **DI без магии.** Ручной контейнер (не нужен Dishka для 1 процесса) + фабрики сервисов. Переключение на Postgres/Redis — смена реализации в контейнере, не rewrite.
- **Никаких глобалок.** `Bot`, `Dispatcher`, `Engine`, `Scheduler` создаются в `bootstrap()` и передаются в контейнер.

### 5.2 Структура пакета

```
app/
├── bot/                          # Telegram слой
│   ├── handlers/
│   │   ├── start.py              # /start, приветствие, reply-меню
│   │   ├── menu.py               # reply-кнопки + inline-меню
│   │   ├── task_card.py          # callback task:*
│   │   ├── group_claim.py        # кнопки в чате
│   │   ├── ambiguity.py          # UC-2.5
│   │   ├── assignee.py           # UC-3B
│   │   ├── clarification.py      # UC-8 FSM
│   │   ├── delegation.py         # UC-9 FSM
│   │   ├── completion.py         # UC-10 FSM
│   │   ├── rework.py             # UC-10 rework FSM
│   │   ├── edit.py               # UC-11 FSM
│   │   ├── settings.py           # UC-15
│   │   └── group_ingest.py       # UC-1 (F.chat.type in {group,supergroup})
│   ├── keyboards/
│   │   ├── task_card.py
│   │   ├── group_card.py
│   │   ├── main_menu.py          # reply + inline
│   │   ├── ambiguity.py
│   │   ├── assignee.py
│   │   ├── deadline.py           # пресеты + ввод
│   │   ├── settings.py
│   │   └── common.py             # кнопка «Назад», пагинация
│   ├── texts/
│   │   ├── tasks.py
│   │   ├── reminders.py
│   │   ├── settings.py
│   │   └── onboarding.py
│   ├── fsm/
│   │   ├── groups.py             # StatesGroup на каждый сценарий
│   │   └── storage.py            # SQLAlchemyStorage на базе проекта
│   ├── middleware/
│   │   ├── session.py            # открывает UoW, биндит в data
│   │   ├── actor.py              # upsert пользователя, биндит actor
│   │   ├── logging.py            # structlog contextvars
│   │   └── errors.py             # перехват Telegram-ошибок
│   ├── callback_data.py          # версионированные CallbackData factory
│   └── bootstrap.py              # сборка Dispatcher
│
├── application/                  # use-case’ы
│   ├── ingest/
│   │   ├── message_store.py
│   │   └── detection.py
│   ├── tasks/
│   │   ├── create.py             # UC-3
│   │   ├── dispatch.py           # UC-4
│   │   ├── accept.py             # UC-6
│   │   ├── decline.py            # UC-7
│   │   ├── clarify.py            # UC-8
│   │   ├── delegate.py           # UC-9
│   │   ├── submit.py             # UC-10 (готово)
│   │   ├── review.py             # UC-10 (принять / rework)
│   │   ├── edit.py               # UC-11
│   │   └── state_service.py      # единственный модифицирующий сервис
│   ├── reminders/
│   │   ├── planner.py            # регистрация джобов
│   │   ├── service.py            # отправка reminder
│   │   └── escalation.py         # auth-эскалации
│   ├── reports/
│   │   └── weekly.py
│   ├── settings/
│   │   └── chat.py
│   └── uow.py                    # unit-of-work абстракция
│
├── domain/                       # pure модели
│   ├── task.py                   # TaskStatus, TransitionRules
│   ├── policies.py               # TouchPolicy, ConfidenceThresholds, OverloadPolicy
│   └── events.py                 # TaskEventType
│
├── infrastructure/               # IO
│   ├── db/
│   │   ├── engine.py             # create_async_engine(f"sqlite+aiosqlite:///{data_dir}/bot.db")
│   │   ├── models.py             # SQLAlchemy declarative
│   │   ├── migrations/           # alembic
│   │   └── repositories/         # async repo на сессии
│   ├── ai/
│   │   ├── client.py             # OpenAI-совместимый
│   │   ├── stub.py               # для тестов / offline
│   │   ├── prompts/
│   │   │   └── detect_task_v1.txt
│   │   └── parser.py             # Pydantic-модели ответа + dateparser
│   ├── scheduler/
│   │   ├── engine.py             # AsyncIOScheduler + SQLAlchemyJobStore
│   │   └── jobs.py               # функции, вызываемые джобом
│   ├── telegram/
│   │   └── notifier.py           # обёртка над Bot (send_dm, edit_chat_card, etc.)
│   └── tray/                     # Windows tray icon
│       └── app.py                # pystray + PIL + поток
│
├── ui_setup/                     # Первый запуск на Windows
│   └── wizard.py                 # мини-UI на tkinter для ввода BOT_TOKEN и ключей
│
├── config.py                     # pydantic-settings, читает data/config.ini
├── logging.py                    # structlog
└── main.py                       # точка входа EXE
```

### 5.3 Слои

- `bot/` импортирует `application/` (use-case’ы) и `domain/` (типы). НЕ импортирует `infrastructure/`.
- `application/` импортирует `domain/` и декларирует интерфейсы (Protocol), реализуемые `infrastructure/`.
- `infrastructure/` импортирует `domain/` для типов.
- `domain/` — pure, без импортов из aiogram/SQLAlchemy/aiosqlite.

### 5.4 DI / контейнер

`app/container.py`:

```python
class Container:
    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    bot: Bot
    scheduler: AsyncIOScheduler
    notifier: TelegramNotifier
    detector: TaskDetector
    # фабрики use-case’ов принимают сессию и зовут репозитории
    def task_create(self, session): ...
    def task_dispatch(self, session): ...
```

Middleware `session` открывает сессию, передаёт в handler’а как `data["uow"]`. Хендлер получает use-case через `container.task_create(uow.session)`.

### 5.5 FSM-storage

`aiogram.fsm.storage.base.BaseStorage` на SQLAlchemy: таблица `fsm_state(user_id, chat_id, state, data, updated_at)`. При рестарте FSM переживает. Никакого Redis в MVP.

### 5.6 Планировщик

APScheduler с `SQLAlchemyJobStore(url=..., tablename='apscheduler_jobs')` на той же базе `data/bot.db`.

Каждое событие жизненного цикла регистрирует нужные джобы:

- `TASK_SENT`: планируем `send_touch_1(+30m)`, `send_touch_2(+2h)`, `escalate_to_author(+24h)`.
- `TASK_SUBMITTED`: `send_acceptance_reminder_1(+4h)`, `_2(+24h)`.
- `TASK_DEADLINE_SET`: `deadline_warn(DL-2h)`, `deadline_at(DL)`, `overdue(DL+30m)`, `deadline_author_escalation(DL+2h)`.
- При переходе в terminal статус все джобы задачи отменяются одним запросом.
- Job id = `"task:{id}:{reminder_key}"` — идемпотентно.

### 5.7 Ошибки и конкурентность

- SQLite WAL: `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`. При первом запуске.
- Один воркер → нет многопроцессной гонки. Внутри процесса — `asyncio.Lock` на task_id при критичных транзакциях.
- `ErrorMiddleware` перехватывает `TelegramForbiddenError`/`TelegramBadRequest`, пробрасывает дальше в use-case через типизированные исключения (`DmBlocked`, `MessageToEditGone`).
- `aiogram.errors` для `expired callback` → алерт «Эта кнопка устарела, откройте меню снова».

### 5.8 Shutdown

- `SIGINT`/`SIGTERM` / клик «Выход» в tray:
  1. Остановить polling.
  2. Дождаться in-flight handler’ов (с timeout 10 сек).
  3. Остановить scheduler (wait=True).
  4. `bot_state.last_online_at = now()`.
  5. Закрыть engine.

### 5.9 Логирование

- `structlog` + JSON renderer, ротация по размеру (20 МБ, 5 файлов) в `data/logs/bot.log`.
- В tray-иконке пункт «Открыть логи» → открывает `data/logs/` в Проводнике.

---

## 6. AI-слой

### 6.1 Провайдеры

- `OpenAITaskDetector` — вызывает OpenAI-совместимый endpoint (можно подменить base_url/модель в `config.ini`).
- `StubTaskDetector` — детерминированный, для офлайн-тестов и если в `config.ini` выставлен `ai.provider=stub`.
- Интерфейс: `async def detect(self, request: DetectionRequest) -> DetectionResult`.

### 6.2 Схемы (Pydantic)

```python
class UserCandidate(BaseModel):
    username: str | None
    full_name: str | None

class DetectionRequest(BaseModel):
    chat_id: int
    message_id: int
    author_username: str | None
    author_full_name: str | None
    text: str
    reply_text: str | None
    known_participants: list[UserCandidate]
    soft_signals: list[CandidateHint]   # топ-3 из user_signals для данного topic_signature
    chat_timezone: str
    now_in_chat_tz: datetime

class DetectionResult(BaseModel):
    is_task: bool
    confidence: float = Field(ge=0, le=1)
    creator_candidate: UserCandidate | None
    assignee_candidates: list[UserCandidate] = []
    self_assignment: bool = False
    task_summary: str | None = Field(default=None, max_length=80)
    task_description: str | None = None
    deadline_text: str | None = None
    deadline_at: datetime | None = None    # уже в TZ чата
    priority: Literal["high", "medium", "low", "none"] = "none"
    topic_signature: str | None = None     # hash ключевых токенов
    rationale_short: str | None = None
```

### 6.3 Порог и развилка

- `confidence >= 0.85` → auto-create (UC-3).
- `0.50 <= confidence < 0.85` → ambiguity prompt автору (UC-2.5).
- `< 0.50` → skip, только лог.
- Порог настраивается в `config.ini`, дефолт 0.85 / 0.50.

### 6.4 Резолвер исполнителя (после AI)

1. Берём `assignee_candidates` из DetectionResult.
2. Матчим на известных пользователях чата (exact @username, потом partial full_name, потом по `soft_signals`).
3. Считаем итоговый «score» кандидата: `base (mention=1.0, full_name_partial=0.7) + 0.1 × soft_signal_weight`.
4. Если top-1 уверенно выигрывает у top-2 (разница ≥ 0.3) — `single`, это исполнитель.
5. Если top-1 ≈ top-2 — `ambiguous`, идём в UC-13 (multi-executor prompt).
6. Если 0 совпадений — идём в UC-3B (спрашиваем автора).
7. Если `self_assignment=True` и среди кандидатов есть автор — UC-3D.

### 6.5 AI-память (soft-preference)

Таблица `user_signals(chat_id, user_id, topic_signature, weight, updated_at)`:

- `topic_signature` = первые 3–5 значимых токенов из `task_summary` (без стоп-слов), прогнанные через `sha1[:16]`. Считается на стороне приложения, не в AI.
- На события «взял в чате» или «сдал задачу успешно» → `weight += 1`.
- На `TASK_DECLINED` → `weight -= 0.5`.
- Decay: раз в сутки `weight *= 0.98`; записи с `weight < 0.1` удаляются (cron-джоб).
- При детекции новой задачи подсчитывается `topic_signature` для `task_summary` из первой черновой версии → достаём топ-3 `user_signals` → подмешиваем в prompt («пользователи, кто в прошлом брал похожие задачи: @Иван (5), @Петя (3)»).

### 6.6 Логирование AI

Таблица `ai_decision_logs` пишется на каждый вызов: `input_snapshot` (DetectionRequest), `output_snapshot` (DetectionResult), `prompt_version`, `model_name`, `confidence`, `decision_type`. Используется для аналитики и для отладки ложных срабатываний.

### 6.7 Deadline parsing

`deadline_at` возвращает сам AI (prompt инструктирует вернуть ISO в TZ чата). На клиенте дополнительная валидация через `dateparser.parse(deadline_text, settings={"TIMEZONE": chat_tz})`; если AI не вернул `deadline_at`, но вернул `deadline_text`, парсим локально. Если оба `None` — дедлайна у задачи нет.

---

## 7. Напоминания, эскалации, auth

### 7.1 Touch-политика (дефолт)

| Триггер | +T | Куда | `reminder_key` |
|---|---|---|---|
| TASK_SENT | 30 мин | ЛС исполнителя | `touch_1` |
| TASK_SENT | 2 ч | ЛС исполнителя | `touch_2` |
| TASK_SENT | 24 ч | ЛС автора | `touch_author` |
| TASK_SUBMITTED | 4 ч | ЛС автора | `acceptance_warn` |
| TASK_SUBMITTED | 24 ч | ЛС автора | `acceptance_warn_2` |

Каждое напоминание идемпотентно через `sent_reminders(task_id, reminder_key UNIQUE)`.
Пресеты («быстрые» / «дефолт» / «медленные») настраиваются на уровне чата.

### 7.2 Auth-эскалация (DM заблокирована)

- При `TelegramForbiddenError` на попытке DM создаём/обновляем `auth_escalation(task_id, user_telegram_id, role, retry_count, next_retry_at)`.
- Cron-джоб `auth_escalation_tick` раз в 5 минут проверяет `auth_escalation` с `next_retry_at <= now, resolved_at IS NULL`:
  - `retry_count == 0`: публикуем/обновляем карточку в чате (фаза B для исполнителя; для автора — «Ждём автора для подтверждения»), ставим `next_retry_at = now + 2h`, `retry_count = 1`.
  - `retry_count == 1`: редактируем ту же карточку (не плодим сообщения), `next_retry_at = now + 22h`, `retry_count = 2`.
  - `retry_count == 2`: DM автору «Не удалось связаться с @Иван по #N»; `resolved_at = now`.
- Как только пользователь делает `/start` боту → event-handler `my_chat_member` / `/start` ищет активные `auth_escalation` по его `telegram_user_id` и резолвит их, попутно выполняя отложенный dispatch/notification.

### 7.3 Deadline-цепочка

| Триггер | +T | Куда | `reminder_key` |
|---|---|---|---|
| deadline_at − 2 ч | ЛС исполнителя | `deadline_warn` |
| deadline_at ± 5 мин | ЛС исполнителя + автора | `deadline_at` |
| deadline_at + 30 мин | ЛС обоих | `deadline_overdue` (+ флаг `is_overdue=true`) |
| deadline_at + 2 ч | ЛС автора | `deadline_author_escalation` |

### 7.4 Сборка данных отчёта

`WeeklyReportService` собирает из БД (оконные запросы на `task_events`). Нет агрегированного кеша — на масштабе SQLite-пилота не нужен.

---

## 8. Схема БД (SQLite + WAL)

```sql
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_user_id INTEGER NOT NULL UNIQUE,
    username TEXT,
    full_name TEXT,
    is_bot_blocked INTEGER NOT NULL DEFAULT 0,
    first_seen_at TEXT NOT NULL DEFAULT (datetime('now')),
    last_seen_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE chats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_chat_id INTEGER NOT NULL UNIQUE,
    title TEXT,
    is_tracked INTEGER NOT NULL DEFAULT 1,
    timezone TEXT NOT NULL DEFAULT 'Europe/Moscow',
    added_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE chat_memberships (
    chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    joined_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (chat_id, user_id)
);

CREATE TABLE chat_settings (
    chat_id INTEGER PRIMARY KEY REFERENCES chats(id) ON DELETE CASCADE,
    reminder_mode TEXT NOT NULL DEFAULT 'hybrid',             -- chat_only / dm_only / hybrid
    ambiguity_prompts_enabled INTEGER NOT NULL DEFAULT 1,
    weekly_report_enabled INTEGER NOT NULL DEFAULT 1,
    weekly_report_day INTEGER,                                -- 0..6
    weekly_report_time TEXT,                                  -- "HH:MM"
    language TEXT NOT NULL DEFAULT 'ru',
    touch_preset TEXT NOT NULL DEFAULT 'default',             -- fast / default / slow / custom
    touch_custom_json TEXT,                                   -- если preset=custom
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    telegram_message_id INTEGER NOT NULL,
    sender_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    reply_to_message_id INTEGER,
    text TEXT,
    raw_payload TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (chat_id, telegram_message_id)
);
CREATE INDEX ix_messages_created_at ON messages(created_at);

CREATE TABLE tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    source_message_id INTEGER REFERENCES messages(id) ON DELETE SET NULL,
    author_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    assignee_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    priority TEXT NOT NULL DEFAULT 'none',
    deadline_at TEXT,
    is_overdue INTEGER NOT NULL DEFAULT 0,
    detection_confidence REAL,
    created_via TEXT NOT NULL DEFAULT 'ai_auto',
    topic_signature TEXT,
    completed_at TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX ix_tasks_chat_status ON tasks(chat_id, status);
CREATE INDEX ix_tasks_assignee_status ON tasks(assignee_user_id, status);
CREATE INDEX ix_tasks_deadline ON tasks(deadline_at) WHERE deadline_at IS NOT NULL;

CREATE TABLE task_observers (
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    added_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (task_id, user_id)
);

CREATE TABLE task_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    payload TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX ix_task_events_task_type ON task_events(task_id, event_type);
CREATE INDEX ix_task_events_created_at ON task_events(created_at);

CREATE TABLE ai_decision_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER REFERENCES chats(id) ON DELETE CASCADE,
    message_id INTEGER REFERENCES messages(id) ON DELETE SET NULL,
    related_task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    decision_type TEXT NOT NULL,
    confidence REAL,
    prompt_version TEXT,
    model_name TEXT,
    input_snapshot TEXT,
    output_snapshot TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE auth_escalations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    user_telegram_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    retry_count INTEGER NOT NULL DEFAULT 0,
    next_retry_at TEXT NOT NULL,
    resolved_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (task_id, user_telegram_id, role)
);
CREATE INDEX ix_auth_escalations_due ON auth_escalations(next_retry_at) WHERE resolved_at IS NULL;

CREATE TABLE clarification_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    executor_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    author_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'open',
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE sent_reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    reminder_key TEXT NOT NULL,
    sent_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (task_id, reminder_key)
);

CREATE TABLE user_signals (
    chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    topic_signature TEXT NOT NULL,
    weight REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (chat_id, user_id, topic_signature)
);

CREATE TABLE bot_state (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    last_online_at TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- FSM storage (под aiogram SQLAlchemyStorage)
CREATE TABLE fsm_state (
    key TEXT PRIMARY KEY,  -- user_id:chat_id:destiny
    state TEXT,
    data TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
```

Отдельная БД для APScheduler (`data/apscheduler.db`) через `SQLAlchemyJobStore` — чтобы не мешать alembic-миграциям основной базы.

---

## 9. Конфигурация и первый запуск (Windows)

### 9.1 Файловая структура рядом с EXE

```
ForSmarty/
├── run.exe
├── data/
│   ├── config.ini            # BOT_TOKEN, OPENAI_API_KEY, thresholds
│   ├── bot.db                # основная SQLite-база
│   ├── apscheduler.db        # планировщик
│   ├── logs/
│   │   └── bot.log
│   └── backups/              # автобэкапы bot.db раз в сутки
```

### 9.2 config.ini

```ini
[app]
language = ru
timezone = Europe/Moscow

[telegram]
bot_token = ...

[ai]
provider = openai
openai_api_key = sk-...
openai_base_url = https://api.openai.com/v1
openai_model = gpt-4.1-mini
confidence_auto = 0.85
confidence_ask = 0.50

[reminders]
preset = default          ; fast / default / slow / custom
; при custom дополнительно touch_1_minutes, touch_2_minutes, touch_author_hours

[logging]
level = INFO
```

Читаем через `pydantic-settings`, валидируем при старте, обязательные поля без дефолтов (bot_token).

### 9.3 Мастер первого запуска

При старте, если `data/config.ini` отсутствует или `bot_token` пуст — запускаем мини-окно (`tkinter`):

1. Поле «Telegram Bot Token» + ссылка «Как получить?» (→ @BotFather).
2. Выбор провайдера AI (OpenAI / Stub).
3. Поле «OpenAI API Key» (если выбран openai).
4. Timezone и язык (дефолты).
5. Кнопка «Сохранить и запустить». Пишем `config.ini`, стартуем основной процесс, сворачиваемся в tray.

Если позже нужно поменять — в tray-иконе пункт «Настройки» открывает тот же мастер.

### 9.4 Tray-поведение

`pystray` + иконка (генерируем PIL из буквы F на цветном фоне, чтобы не тащить ассеты).

Меню:
- **Статус:** Работает / Остановлен / Ошибка · количество чатов · последняя активность.
- **Открыть папку data/**
- **Открыть логи**
- **Настройки** (мастер)
- **Перезапустить**
- **Выход**

При закрытии главного окна — только сворачивание в tray. «Выход» делает graceful shutdown.

### 9.5 Сборка EXE

`PyInstaller` onefile spec:
- Иконка приложения.
- Включаем alembic-миграции как data files.
- Включаем prompts (txt) как data files.
- Исключаем ненужные DLL (numpy, pandas, если попадут как транзитивные).
- Версия артефакта — `run-{version}.exe`, кладём в `dist/`.
- Скрипт `scripts/build.bat` — одна команда для пересборки.

Обновление: пользователь скачивает новую `run.exe`, заменяет старый файл, `data/` остаётся. При старте alembic `upgrade head` накатывает новые миграции.

### 9.6 Автобэкап

Раз в сутки (cron-джоб в scheduler): копируем `data/bot.db` → `data/backups/bot-YYYYMMDD.db`, храним 14 дней. Полезно, если пользователь что-то сломает в настройках.

---

## 10. Тестирование

- `pytest` + `pytest-asyncio`.
- Фикстуры:
  - `db_session`: SQLite in-memory + миграции.
  - `bot_mock`: aiogram моки методов отправки/редактирования (`send_message`, `edit_message_text`, `set_message_reaction`). Собирает вызовы в list.
  - `actor_factory`: создаёт пользователей с ролями author/executor/observer.
  - `chat_factory`, `task_factory(status=…)`.
  - `clock` (freezegun) — детерминированное время для deadline-тестов.
  - `stub_detector` — настраиваемые DetectionResult’ы.
- Сквозные сценарные тесты:
  - UC-1 → UC-3A happy path.
  - UC-3B: автор выбрал исполнителя в ЛС.
  - UC-3B → UC-3C: автор проигнорировал, чат-fallback.
  - UC-3C: чужой клик → alert, правильный клик → claim.
  - UC-3D: self-task.
  - UC-4: DM заблокирована → auth-escalation.
  - UC-5 → UC-6 → UC-10 (принять).
  - UC-10 rework цикл.
  - UC-8 clarification round-trip.
  - UC-9 delegation approve/reject.
  - UC-11 reassign активной задачи.
  - UC-12 touch_1/touch_2/touch_author.
  - Deadline-цепочка.
  - UC-13 multi-executor: split / shared / chat-fallback.
  - UC-16 weekly report.
- Property-based тест state-machine (hypothesis): любая последовательность событий не создаёт запрещённых переходов.
- Тесты AI-памяти: начисление weight, decay, подмешивание в prompt.

Coverage gate: ≥ 80% на `application/` и `domain/`. Для `bot/` и `infrastructure/` — smoke-тесты.

---

## 11. Roadmap

**Sprint 0 — каркас (3–5 дней)**
- Структура пакета, pyproject, зависимости, ruff/mypy.
- SQLite+WAL, alembic, первые миграции (все таблицы из §8).
- Bootstrap (`Dispatcher` + middleware + container).
- Tray-приложение (`pystray`), wizard первого запуска.
- PyInstaller spec, `scripts/build.bat`.
- CI (GitHub Actions): lint, mypy, pytest, build EXE в artifact.

**Sprint 1 — MVP-ядро (2 недели)**
- Reply-меню + inline-заглушки.
- UC-1 ingest.
- UC-2 детекция (stub-detector).
- UC-3A / UC-3D / UC-4 (без auth-escalation).
- UC-5, UC-6, UC-10 (happy path до CLOSED).
- `TaskStateService` + базовые property-тесты.

**Sprint 2 — полный lifecycle (2 недели)**
- UC-7 decline, UC-11 edit/reassign, UC-10 rework.
- UC-12 touch-цепочка, deadline-цепочка.
- UC-17 onboarding, UC-18 offline recovery.
- Reply-клавиатура и inline-меню: дизайн экранов из SCREENS.md.

**Sprint 3 — UX-глубина + AI (1.5 недели)**
- OpenAI detector + deadline-парсинг.
- UC-2.5 ambiguity prompt.
- UC-3B (DM автору «кому назначить?»).
- UC-3C (chat-fallback с кандидатами и кнопкой для тегнутых).
- Auth-эскалации (§7.2).

**Sprint 4 — расширенное (1.5 недели)**
- UC-8 clarification, UC-9 delegation, UC-13 multi-executor.
- UC-15 настройки чата, UC-16 weekly report.
- AI-память `user_signals`.
- Автобэкап.

**Sprint 5 — polish (1 неделя)**
- UX-шлифовка по SCREENS.md.
- Логи, метрики (опционально prometheus_client на http://127.0.0.1:9090/metrics если включено).
- Интеграционное ручное тестирование на Windows.
- Миграционный скрипт (опциональный) из v2 SQLite.
- Версия 1.0.0 → релиз артефакта.

Итого ~9 недель.

---

## 12. Definition of Done (v3.0)

- Все UC-1…UC-18 покрыты сценарными тестами и проходят на CI.
- 0 «голых» `session.commit()` в хендлерах. Все коммиты — в сервисах use-case’ов.
- 0 Unicode-эмодзи в inline-кнопках. Все иконки — через `icon_custom_emoji_id`.
- FSM переживает рестарт (храним в SQLite).
- При рестарте все запланированные reminder-джобы продолжают работать (job store в SQLite).
- Weekly-report отправляется в заданное время в TZ чата.
- Мастер первого запуска корректно создаёт `data/`, валидирует BOT_TOKEN вызовом `getMe()`, пишет config.ini.
- Tray icon показывает живой статус, «Выход» делает graceful shutdown.
- PyInstaller один раз собирает работающий EXE на Windows, размер < 60 МБ.
- Автобэкап работает, логи ротируются.
- README на русском с инструкцией установки.

---

## 13. Параметры, оставленные открытыми

Моменты, которые мы не стали жёстко закреплять — возвращаемся к ним во время Sprint’ов:

1. **Точная формула `topic_signature`**: сейчас «топ-5 значимых токенов, sha1». Возможно, понадобится TF-IDF или эмбеддинги на будущее.
2. **Список стоп-слов для `topic_signature`** — уточняем на реальных данных в Sprint 3.
3. **Дизайн иконки в трее** — пока генерируем из буквы F; если хотите — поменяем на пользовательский PNG.
4. **Формат еженедельного отчёта** — пока текстовый HTML-блок. Если позже захотим — можно присылать `.xlsx` или PDF.
5. **Multi-chat dashboard в ЛС** — если у одного пользователя много чатов, нужно думать о скролле и пагинации. Сейчас в SCREENS.md предусматриваем пагинацию 10 чатов/страницу.

---

*Конец SPEC 3.1. Любое изменение — через правку этого файла и отметку в `docs/CHANGELOG.md` нового репозитория.*
