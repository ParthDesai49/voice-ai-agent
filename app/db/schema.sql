DROP TABLE IF EXISTS handoffs, call_responses, waiting_list, bookings, visits, technicians, customers CASCADE;

CREATE TABLE customers (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL UNIQUE,
    do_not_call BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE technicians (
    id   SERIAL PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE visits (
    id          SERIAL PRIMARY KEY,
    customer_id INT  NOT NULL REFERENCES customers(id),
    appliance   TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN
                ('pending','confirmed','rescheduled','cancelled','no_answer','needs_human','do_not_call')),
    priority    TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('normal','urgent')),
    problem     TEXT,
    landmark    TEXT
);

-- One row per visit. 'tentative' = slot held but not yet confirmed by the customer.
CREATE TABLE bookings (
    id            SERIAL PRIMARY KEY,
    visit_id      INT  NOT NULL UNIQUE REFERENCES visits(id),
    technician_id INT  NOT NULL REFERENCES technicians(id),
    visit_date    DATE NOT NULL,
    slot          TEXT NOT NULL CHECK (slot IN ('09-11','11-13','14-16','16-18')),
    status        TEXT NOT NULL CHECK (status IN ('tentative','confirmed','released')),
    reason        TEXT,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- The double-booking guard: a technician can hold only one live job per date and slot.
CREATE UNIQUE INDEX one_job_per_technician_slot
    ON bookings (technician_id, visit_date, slot)
    WHERE status <> 'released';

CREATE TABLE waiting_list (
    id       SERIAL PRIMARY KEY,
    visit_id INT  NOT NULL UNIQUE REFERENCES visits(id),
    position INT  NOT NULL,
    status   TEXT NOT NULL DEFAULT 'waiting'
             CHECK (status IN ('waiting','booked','declined','unreachable','needs_human'))
);

CREATE TABLE call_responses (
    id         SERIAL PRIMARY KEY,
    visit_id   INT  NOT NULL REFERENCES visits(id),
    thread_id  TEXT NOT NULL,
    raw_input  TEXT NOT NULL,
    outcome    TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE handoffs (
    id         SERIAL PRIMARY KEY,
    visit_id   INT     NOT NULL REFERENCES visits(id),
    thread_id  TEXT    NOT NULL,
    reason     TEXT    NOT NULL,
    blocking   BOOLEAN NOT NULL,          -- TRUE: the graph is paused waiting for a person
    status     TEXT    NOT NULL DEFAULT 'open' CHECK (status IN ('open','resolved')),
    resolution TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (thread_id, reason)
);
