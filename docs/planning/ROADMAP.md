# Roadmap: Telegram AI Task Assistant

## Milestones

- ✅ **v1.0 — Core Engine** — Phases 1–6 (shipped 2026-04-07)
- ✅ **v2.0 — Full Flowchart Coverage** — Phases 7–16 (shipped 2026-04-10)
- 🚧 **v2.1 — Stability & UX** — Phases 17–18 (in progress)
- 📋 **v3.0 — Production Readiness** — (planned)

---

<details>
<summary>✅ v1.0 — Core Engine (Phases 1–6) — SHIPPED 2026-04-07</summary>

- [x] Phase 1: Domain reset + state machine foundation (2/2 plans) — 2026-04-05
- [x] Phase 2: Assignment, authorization + routing (3/3 plans) — 2026-04-06
- [x] Phase 3: Executor inbox, reminders + escalation counters (4/4 plans) — 2026-04-06
- [x] Phase 4: Completion, acceptance, rework, delegation, clarification (5/5 plans) — 2026-04-06
- [x] Phase 5: UI control center + task navigation (4/4 plans) — 2026-04-07
- [x] Phase 6: Offline recovery, edge cases, reports + hardening (4/4 plans) — 2026-04-07

Full archive: `.planning/milestones/v1.0-ROADMAP.md`

</details>

<details>
<summary>✅ v2.0 — Full Flowchart Coverage (Phases 7–16) — SHIPPED 2026-04-10</summary>

- [x] Phase 7: Multi-executor routing (4/4 plans) — 2026-04-08
- [x] Phase 8: Auth escalation system (3/3 plans) — 2026-04-08
- [x] Phase 9: Clarification relay (3/3 plans) — 2026-04-08
- [x] Phase 10: Edit notification chain (2/2 plans) — 2026-04-09
- [x] Phase 11: Offline recovery startup sweep (3/3 plans) — 2026-04-09
- [x] Phase 12: Deadline timer chain completeness (2/2 plans) — 2026-04-09
- [x] Phase 13: /tasks UI with filters + priority (3/3 plans) — 2026-04-09
- [x] Phase 14: Author controls and chat management (3/3 plans) — 2026-04-09
- [x] Phase 15: Zero-command button-driven UX (3/3 plans) — 2026-04-09
- [x] Phase 16: Observer wiring + task card fix (1/1 plan) — 2026-04-10

Full archive: `.planning/milestones/v2.0-ROADMAP.md`

</details>

---

## 🚧 v2.1 — Stability & UX (In Progress)

**Milestone Goal:** Починить все неработающие callback-кнопки и добавить постоянный вход в главное меню.

### Phases

- [ ] **Phase 17: Callback Regression Fix** — Диагностика и исправление всех сломанных callback-обработчиков (DM-навигация, фильтры задач, settings, task card)
- [ ] **Phase 18: Persistent Menu Entry** — Постоянная кнопка входа в главное меню без /start

## Phase Details

### Phase 17: Callback Regression Fix
**Goal**: Все callback-кнопки бота реагируют корректно — пользователь видит нужный экран при нажатии
**Depends on**: Phase 16 (complete)
**Requirements**: BUG-01, BUG-02, BUG-03
**Success Criteria** (what must be TRUE):
  1. Нажатие кнопок DM-навигации (home, features, setup, test) открывает соответствующий экран
  2. Кнопки фильтра задач (автор/исполнитель/статусы) показывают отфильтрованный список задач
  3. Кнопки task card (open/edit/close/assign/deadline) выполняют ожидаемое действие
  4. Кнопки settings и chat picker открывают соответствующие меню
**Plans**: 1 plan

Plans:
- [ ] 17-01-PLAN.md — Diagnose root cause, add error logging, HTML-escape user content, fix edit_text failures

### Phase 18: Persistent Menu Entry
**Goal**: Пользователь может открыть главное меню в любой момент без прокрутки к старому /start
**Depends on**: Phase 17
**Requirements**: UX-01
**Success Criteria** (what must be TRUE):
  1. В интерфейсе Telegram видна постоянная кнопка или команда для входа в главное меню
  2. Нажатие этой кнопки/команды всегда открывает главное меню независимо от позиции в истории чата
  3. Функция доступна как в личном чате с ботом, так и в группах
**Plans**: TBD

---

## 📋 v3.0 — Production Readiness (Planned)

> Next milestone to be defined with `/gsd:new-milestone`

Potential scope: Postgres migration, Dockerfile + CI/CD, rate limiting, monitoring/alerting.

---

## Progress

| Phase | Milestone | Plans | Status | Completed |
|-------|-----------|-------|--------|-----------|
| 1–6 | v1.0 | 22/22 | ✅ Complete | 2026-04-07 |
| 7. Multi-executor routing | v2.0 | 4/4 | ✅ Complete | 2026-04-08 |
| 8. Auth escalation system | v2.0 | 3/3 | ✅ Complete | 2026-04-08 |
| 9. Clarification relay | v2.0 | 3/3 | ✅ Complete | 2026-04-08 |
| 10. Edit notification chain | v2.0 | 2/2 | ✅ Complete | 2026-04-09 |
| 11. Offline recovery sweep | v2.0 | 3/3 | ✅ Complete | 2026-04-09 |
| 12. Deadline timer chain | v2.0 | 2/2 | ✅ Complete | 2026-04-09 |
| 13. /tasks UI + priority | v2.0 | 3/3 | ✅ Complete | 2026-04-09 |
| 14. Author controls + chat mgmt | v2.0 | 3/3 | ✅ Complete | 2026-04-09 |
| 15. Button-driven UX | v2.0 | 3/3 | ✅ Complete | 2026-04-09 |
| 16. Observer wiring + UX fix | v2.0 | 1/1 | ✅ Complete | 2026-04-10 |
| 17. Callback Regression Fix | v2.1 | 0/1 | Not started | - |
| 18. Persistent Menu Entry | v2.1 | 0/? | Not started | - |
