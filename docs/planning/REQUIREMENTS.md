# Requirements: Telegram AI Task Assistant

**Defined:** 2026-04-10
**Core Value:** Тихий Telegram-бот для управления lifecycle задач без ручного ввода в PM-систему.

## v2.1 Requirements — Stability & UX

Все UC-1…UC-12 реализованы в v2.0. v2.1 = стабилизация: починить callback-регрессию, улучшить UX входа в меню.

### Bug Fixes

- [ ] **BUG-01**: Все кнопки DM-навигации (home/features/setup/test страницы) реагируют корректно — пользователь видит нужный экран при нажатии
- [ ] **BUG-02**: Кнопки фильтра задач (tasks_filter: автор/исполнитель/статусы) реагируют корректно — показывают список задач
- [ ] **BUG-03**: Кнопки settings, chat picker, task card (open/edit/close/assign/deadline) реагируют корректно

### UX

- [ ] **UX-01**: Пользователь может открыть главное меню в любой момент без прокрутки к старому /start — постоянная кнопка "Меню" или persistent keyboard button

## v3 Requirements (deferred)

### Production Readiness

- **PROD-01**: Postgres вместо SQLite (WAL, concurrent writes)
- **PROD-02**: Dockerfile + docker-compose для деплоя
- **PROD-03**: CI/CD (GitHub Actions: lint, test, deploy)
- **PROD-04**: Rate limiting на Telegram-вызовы
- **PROD-05**: Мониторинг/алертинг (Prometheus + Grafana или аналог)
- **PROD-06**: Производительность: startup sweep < 5 сек на 100 сообщений

## Out of Scope

| Feature | Reason |
|---------|--------|
| Новые UC (новые use cases) | Бот функционально завершён в v2.0; v2.1 = только стабилизация |
| Рефакторинг архитектуры | Не нарушает работу; откладывается до v3+ |
| Мобильное приложение | Вне scope проекта |

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| BUG-01 | Phase 17 | Pending |
| BUG-02 | Phase 17 | Pending |
| BUG-03 | Phase 17 | Pending |
| UX-01 | Phase 18 | Pending |

**Coverage:**
- v2.1 requirements: 4 total
- Mapped to phases: 4
- Unmapped: 0 ✓

---
*Requirements defined: 2026-04-10*
*Last updated: 2026-04-10 — traceability confirmed for v2.1 roadmap*
