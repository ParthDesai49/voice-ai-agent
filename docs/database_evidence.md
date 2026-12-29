# Database evidence

Table schema: [`app/db/schema.sql`](../app/db/schema.sql)

## PostgreSQL: tomorrow's schedule by technician

```sql
-- Tomorrow's schedule by technician
SELECT t.name AS technician,
       b.slot,
       c.name AS customer,
       v.appliance,
       v.landmark,
       b.status,
       b.reason
FROM bookings b
JOIN technicians t ON t.id = b.technician_id
JOIN visits v      ON v.id = b.visit_id
JOIN customers c   ON c.id = v.customer_id
WHERE b.visit_date = CURRENT_DATE + 1
  AND b.status <> 'released'
ORDER BY t.name, b.slot;
```

| Technician | Slot | Customer | Appliance | Status |
|---|---|---|---|---|
| Imtiaz | 09-11 | Meena Joshi | refrigerator | tentative |
| Imtiaz | 11-13 | Deepak Chauhan | microwave | confirmed |
| Imtiaz | 14-16 | Sneha Iyer | washing machine | confirmed |
| Imtiaz | 16-18 | Suresh Nair | microwave | confirmed |
| Ramesh | 09-11 | Asha Patel | AC | confirmed |
| Ramesh | 11-13 | Anil Kumar | geyser | confirmed |
| Ramesh | 14-16 | Pooja Trivedi | AC | tentative |
| Ramesh | 16-18 | Neha Verma | refrigerator | tentative |
| Sanjay | 09-11 | Ravi Shah | washing machine | tentative |
| Sanjay | 11-13 | Kavita Mehta | geyser | tentative |
| Sanjay | 14-16 | Harish Rao | washing machine | confirmed |

## MongoDB: one saved document (extracted JSON)

```json
{
  "thread_id": "visit-1-b94372ca",
  "visit_id": 1,
  "reply": "AC thanda nahi kar raha hai",
  "data": {
    "intent": "answer",
    "problem": "AC is not cooling",
    "landmark": null,
    "slot": null,
    "day": null,
    "urgent": false,
    "uncertain": false,
    "language": "hi"
  },
  "created_at": "2026-12-29 05:44:37.046000"
}
```

## MongoDB: cases sent to a human

```js
db.decision_logs.find({ "decision": "human_handoff" }, { "_id": 0 })
```

```json
[
  {
    "thread_id": "visit-2-fb3236cb",
    "visit_id": 2,
    "agent": "decision",
    "decision": "human_handoff",
    "reason": "3 invalid key presses; intent unknown",
    "created_at": "2026-12-29 05:44:53.205000"
  },
  {
    "thread_id": "visit-3-63048b1e",
    "visit_id": 3,
    "agent": "decision",
    "decision": "human_handoff",
    "reason": "No answer after 2 attempts; slot held, not confirmed",
    "created_at": "2026-12-29 05:44:54.011000"
  },
  {
    "thread_id": "visit-5-fca70c34",
    "visit_id": 5,
    "agent": "decision",
    "decision": "human_handoff",
    "reason": "Preferred time still unclear after one clarification",
    "created_at": "2026-12-29 05:45:29.535000"
  },
  {
    "thread_id": "visit-7-1a8ea649",
    "visit_id": 7,
    "agent": "decision",
    "decision": "human_handoff",
    "reason": "URGENT safety risk reported: Burning smell from AC",
    "created_at": "2026-12-29 05:45:56.532000"
  },
  {
    "thread_id": "visit-8-22a28c36",
    "visit_id": 8,
    "agent": "decision",
    "decision": "human_handoff",
    "reason": "Unanswered question: How much will the repair cost?",
    "created_at": "2026-12-29 05:46:31.021000"
  },
  {
    "thread_id": "visit-9-3867e220",
    "visit_id": 9,
    "agent": "decision",
    "decision": "human_handoff",
    "reason": "Customer asked not to be called; check by message whether the visit stands",
    "created_at": "2026-12-29 05:46:31.868000"
  }
]
```
