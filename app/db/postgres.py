"""PostgreSQL: the records that must stay consistent (customers, visits, bookings)."""
from datetime import date
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from .. import config

HERE = Path(__file__).parent


def connect():
    return psycopg.connect(config.DATABASE_URL, row_factory=dict_row)


def run(sql: str, params: tuple = ()) -> list[dict]:
    """Run one statement in its own transaction and return any rows."""
    with connect() as conn:
        cursor = conn.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


def one(sql: str, params: tuple = ()) -> dict | None:
    rows = run(sql, params)
    return rows[0] if rows else None


def init_schema() -> None:
    with connect() as conn:
        conn.execute((HERE / "schema.sql").read_text(encoding="utf-8"))


def get_visit(visit_id: int) -> dict:
    return one("""
        SELECT v.id, v.appliance, v.status, v.priority, c.id AS customer_id, c.name, c.phone,
               c.do_not_call, b.slot, b.visit_date, w.status AS waiting_status
        FROM visits v
        JOIN customers c ON c.id = v.customer_id
        LEFT JOIN bookings b ON b.visit_id = v.id AND b.status <> 'released'
        LEFT JOIN waiting_list w ON w.visit_id = v.id
        WHERE v.id = %s""", (visit_id,))


def visits_to_call() -> list[int]:
    """Tomorrow's unconfirmed bookings, skipping anyone who opted out."""
    return [r["id"] for r in run("""
        SELECT v.id FROM visits v
        JOIN customers c ON c.id = v.customer_id
        JOIN bookings b ON b.visit_id = v.id
        WHERE v.status = 'pending' AND b.status = 'tentative'
          AND b.visit_date = %s AND NOT c.do_not_call
        ORDER BY v.id""", (config.visit_date(),))]


def waiting_visits() -> list[int]:
    return [r["visit_id"] for r in run("""
        SELECT w.visit_id FROM waiting_list w
        JOIN visits v ON v.id = w.visit_id
        JOIN customers c ON c.id = v.customer_id
        WHERE w.status = 'waiting' AND NOT c.do_not_call
        ORDER BY w.position""")]


def free_slots(day: date, visit_id: int = 0) -> list[str]:
    """Slots that still have a free technician (ignoring this visit's own booking)."""
    used = {r["slot"]: r["n"] for r in run("""
        SELECT slot, count(*) AS n FROM bookings
        WHERE visit_date = %s AND status <> 'released' AND visit_id <> %s
        GROUP BY slot""", (day, visit_id))}
    technicians = one("SELECT count(*) AS n FROM technicians")["n"]
    return [s for s in config.SLOTS if used.get(s, 0) < technicians]


def book(visit_id: int, day: date, slot: str, status: str = "confirmed",
         reason: str = "") -> str | None:
    """Book or move a visit. Returns the technician's name, or None if the slot is full.

    Each technician is tried inside a savepoint. If another transaction already holds
    that technician and slot, the unique index raises and we try the next one.
    """
    with connect() as conn:
        technicians = conn.execute("""
            SELECT t.id, t.name FROM technicians t
            LEFT JOIN bookings b ON b.technician_id = t.id AND b.visit_id = %s
            ORDER BY (b.id IS NULL), t.id""", (visit_id,)).fetchall()  # keep same person if possible
        for tech in technicians:
            try:
                with conn.transaction():
                    conn.execute("""
                        INSERT INTO bookings (visit_id, technician_id, visit_date, slot, status, reason)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (visit_id) DO UPDATE SET
                            technician_id = EXCLUDED.technician_id,
                            visit_date = EXCLUDED.visit_date, slot = EXCLUDED.slot,
                            status = EXCLUDED.status, reason = EXCLUDED.reason,
                            updated_at = now()""",
                                 (visit_id, tech["id"], day, slot, status, reason))
                return tech["name"]
            except psycopg.errors.UniqueViolation:
                continue
    return None


def release(visit_id: int, reason: str) -> None:
    run("UPDATE bookings SET status='released', reason=%s, updated_at=now() WHERE visit_id=%s",
        (reason, visit_id))


def note_on_booking(visit_id: int, reason: str) -> None:
    run("UPDATE bookings SET reason=%s, updated_at=now() WHERE visit_id=%s", (reason, visit_id))


def update_visit(visit_id: int, status: str, problem: str | None = None,
                 landmark: str | None = None, priority: str | None = None) -> None:
    run("""UPDATE visits SET status=%s, problem=COALESCE(%s, problem),
               landmark=COALESCE(%s, landmark), priority=COALESCE(%s, priority)
           WHERE id=%s""", (status, problem, landmark, priority, visit_id))


def set_waiting_status(visit_id: int, status: str) -> None:
    run("UPDATE waiting_list SET status=%s WHERE visit_id=%s", (status, visit_id))


def set_do_not_call(customer_id: int) -> None:
    run("UPDATE customers SET do_not_call=TRUE WHERE id=%s", (customer_id,))


def record_response(visit_id: int, thread_id: str, raw_input: str, outcome: str) -> None:
    run("INSERT INTO call_responses (visit_id, thread_id, raw_input, outcome) VALUES (%s,%s,%s,%s)",
        (visit_id, thread_id, raw_input, outcome))


def add_handoff(visit_id: int, thread_id: str, reason: str, blocking: bool) -> None:
    # ON CONFLICT: LangGraph re-runs a node after resume, so this must be safe to repeat.
    run("""INSERT INTO handoffs (visit_id, thread_id, reason, blocking) VALUES (%s,%s,%s,%s)
           ON CONFLICT (thread_id, reason) DO NOTHING""", (visit_id, thread_id, reason, blocking))


def resolve_handoff(thread_id: str, reason: str, resolution: str) -> None:
    run("UPDATE handoffs SET status='resolved', resolution=%s WHERE thread_id=%s AND reason=%s",
        (resolution, thread_id, reason))


def open_handoffs() -> list[dict]:
    return run("""
        SELECT h.id, h.visit_id, c.name, h.reason, h.blocking, h.thread_id
        FROM handoffs h JOIN visits v ON v.id = h.visit_id
        JOIN customers c ON c.id = v.customer_id
        WHERE h.status = 'open' ORDER BY v.priority DESC, h.id""")


def schedule() -> list[dict]:
    query = (HERE / "schedule.sql").read_text(encoding="utf-8").replace("CURRENT_DATE + 1", "%s")
    return run(query, (config.visit_date(),))
