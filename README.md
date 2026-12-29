# Voice AI Agent: repair visit confirmation

Calls customers to confirm tomorrow's repair visits, collects details in Hindi or English, and builds
the technician schedule. Built with LangGraph, LangChain, RAG, LangSmith, PostgreSQL and MongoDB.
All data is mock data. The call is simulated (terminal or browser voice); no real number is dialled.

## Deliverables

| Item | Where |
|---|---|
| Flow diagram | [docs/flow_diagram.md](docs/flow_diagram.md) |
| Integration design (one page) | [docs/integration_design.pdf](docs/integration_design.pdf) |
| Results for the 8 test cases | [docs/test_results.md](docs/test_results.md) |
| Schema, SQL query, MongoDB document and query | [docs/database_evidence.md](docs/database_evidence.md) |
| 10 JSONL training samples | [data/training_samples.jsonl](data/training_samples.jsonl) |

## Demo video and LangSmith traces

- Demo video (3 minutes): https://drive.google.com/file/d/138fGGREpDpq87jM6h6kV6BjLeiKIa3St/view?usp=sharing
- Successful trace: ADD LINK
- Failed trace (deliberately wrong model name): ADD LINK

## Setup

Needs Python 3.11+ and Docker (or your own PostgreSQL and MongoDB).

```bash
docker compose up -d
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
python -m app.main seed
```

Without Docker, create a PostgreSQL user `app` (password `app`) with databases `repairdb` and
`repairtest`, or put your own connection string in `.env`.

## Run

```bash
uvicorn app.web:api                # browser voice demo at http://127.0.0.1:8000
python -m app.main day             # scripted run of the whole day in the terminal
python -m app.main seed            # reset
python -m app.main call 1          # type one customer's replies yourself
python -m app.main handoffs        # cases waiting for a person
python -m app.main resolve <thread_id> book 14-16
python -m app.main queries         # SQL schedule query and MongoDB queries
pytest -q                          # 8 cases plus edge cases
python -m scripts.run_test_cases   # regenerate the results documents
python -m scripts.make_traces      # one successful and one failed LangSmith trace
```

Speech recognition in the browser demo needs Chrome or Edge.

**Model modes.** `LLM_PROVIDER=offline` (default) uses keyword rules so anyone can run and test the
project without a key. Set `google_genai` or `groq` with its API key to use a real model.

## How it works

One LangGraph graph is one phone call. State is checkpointed in PostgreSQL.

| Part | What it does | Code |
|---|---|---|
| Calling agent | Plays the menu, handles 1/2/3, wrong key and no answer, saves every response | `app/agents/calling.py` |
| Detail agent | Asks problem, landmark and slot; turns each reply into structured JSON; clarifies once | `app/agents/detail.py` |
| Decision agent | Books, releases or hands off, with a one-line reason | `app/agents/decision.py` |
| Human handoff | `interrupt()` pauses the graph until a person answers | `app/agents/decision.py` |
| RAG | Retrieves FAQ entries, answers only from them, otherwise passes to a person | `app/rag.py`, `data/faq.md` |
| Graph | Connects the above with conditional routing | `app/graph.py` |

After all booked customers are called, freed slots are offered to the waiting list, one call each.

### Design choices

- **The LLM reads language; code makes decisions.** The model only converts a reply into JSON and
  words FAQ answers. Booking rules are plain code, so they are predictable and testable.
- **Safety does not depend on the model.** Common English, Hindi and Hinglish phrases for burning, smoke,
  shock and "do not call" are also matched by rules, and either the rules or the model can trigger.
- **Fixed spoken lines.** The agent's questions are templates, so it cannot invent promises.
- **Failures degrade safely.** If the model call fails, the keyword rules take over; anything still
  unclear goes to a person.

### Why two databases

| Data | Database | Reason |
|---|---|---|
| Customers, visits, technicians, waiting list, call responses, bookings (final schedule), handoffs | PostgreSQL | Related records that need joins, transactions and constraints |
| Call transcripts, extracted JSON, decision logs | MongoDB | Documents of varying length and shape, mostly appended and read back whole |

### No double booking

`bookings` has a partial unique index on `(technician_id, visit_date, slot)` for every live booking.
`postgres.book()` tries each technician inside a savepoint; a clash raises and the next one is tried.
The database enforces this even if two calls finish at the same moment. A test starts 20 concurrent
bookings for one remaining place and checks that exactly one succeeds.

## Assumptions

- Four slots (9-11, 11-1, 2-4, 4-6) and three technicians: 12 places for 10 visits.
- A visit that is not confirmed keeps its slot as `tentative` until a person decides. It is not given away.
- Two dial attempts for no answer; three tries for a wrong key; one clarification per detail.
- A question the FAQ cannot answer does not block the booking; it creates a follow-up for a person.

## Limitations

- Telephony is simulated. A Twilio or Exotel webhook would call the same `runner.reply()`.
- The offline rules cover common phrases only; real speech needs the LLM mode.
- Retrieval uses BM25 by default, which suits a ten-entry FAQ. Embeddings are an option (`RETRIEVER=embeddings`).
- MongoDB writes are not part of the PostgreSQL transaction. Production would send them through an outbox.
- "Later date" requests go to a person, since no calendar beyond the next two days is modelled.
- The web demo has no login and is meant to run locally. It does not lock a visit while its call is
  in progress, so call one customer at a time. Production would use the `call_jobs` table.
- Follow-up items (unanswered questions) are listed but have no "close" action yet.
