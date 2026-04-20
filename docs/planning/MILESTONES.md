# Milestones

## v2.0 — Full Flowchart Coverage (Shipped: 2026-04-10)

**Phases:** 7–16 (10 phases, 28 plans) · **Timeline:** 2026-04-07 → 2026-04-10 (3 days)
**LOC:** ~20 400 Python · **Commits:** 96 · **Tests:** 249 passing

**Key accomplishments:**
- Multi-executor routing: split/shared tasks, observer_user_ids (UC-3.5)
- Auth escalation retry chain: tag→+30m→+2h→admin, /start resumes pending task (UC-2.2, 4.2, 4.3)
- Clarification relay: executor↔author DM relay sessions (UC-8)
- Edit notification chain: OK/Отклонить при изменении задачи, reassignment flow (UC-11.2, 11.3)
- Offline recovery startup sweep: stale tasks >12h get actuality check (UC-1.1)
- Deadline timer chain complete: DL-0 author notify, DL+2h admin, acceptance auto-close (UC-6, 10.3)
- /tasks UI with role/status/deadline filters, priority field, pagination (UC-12)
- Author controls: /closetask, /deletetask, flexible /deadline, /chats, /removechat
- Button-driven UX: FSM+ForceReply inline editing, full task card buttons, settings redesign
- Gap closure: MULTI-02 observer wiring fixed, terminal task button UX corrected

**Archive:** `.planning/milestones/v2.0-ROADMAP.md`

---

## v1.0 — Core Engine (Shipped: 2026-04-07)

**Phases:** 1–6 (6 phases, 22 plans) · **Timeline:** 2026-04-05 → 2026-04-07 (2 days)

**Key accomplishments:**
- Domain state machine: task lifecycle NEW→SENT→IN_PROGRESS→CLOSED with event log
- Assignment + authorization + routing: AI extraction, dispatch pipeline, DM delivery
- Executor inbox: reminders, escalation counters, task card with actions
- Completion flow: acceptance, rework, delegation, clarification
- UI control center: /tasks, /report, settings, group chat management
- Offline recovery, edge cases, hardening: dedup, overload guards, reports

**Archive:** `.planning/milestones/v1.0-ROADMAP.md`

---
