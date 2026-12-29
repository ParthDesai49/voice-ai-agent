"""Voice simulation in the browser: uvicorn app.web:api --reload

The browser does text-to-speech and speech recognition; the server only sees text,
exactly what a telephony provider's webhook would deliver.
"""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from . import config, runner
from .db import postgres, seed
from .models import Slot
from .state import NO_ANSWER

api = FastAPI(title="Repair visit voice agent")
PAGE = Path(__file__).parent / "static" / "index.html"


class Call(BaseModel):
    visit_id: int | None = None  # None means: offer a freed slot to the next waiting customer


class Reply(BaseModel):
    thread_id: str
    text: str


class Human(BaseModel):
    thread_id: str
    action: str
    slot: Slot | None = None


@api.exception_handler(runner.NotWaiting)
def not_waiting(_, error):
    return JSONResponse({"detail": str(error)}, status_code=409)


@api.get("/")
def page():
    return FileResponse(PAGE)


@api.get("/api/overview")
def overview():
    visits = postgres.run("""
        SELECT v.id, c.name, v.appliance, v.status, w.status AS waiting_status
        FROM visits v JOIN customers c ON c.id = v.customer_id
        LEFT JOIN waiting_list w ON w.visit_id = v.id ORDER BY v.id""")
    return {"date": f"{config.visit_date():%d %b %Y}", "slots": config.SLOTS, "visits": visits,
            "technicians": [r["name"] for r in postgres.run("SELECT name FROM technicians ORDER BY id")],
            "schedule": postgres.schedule(), "handoffs": postgres.open_handoffs(),
            "mode": f"{config.LLM_PROVIDER} {config.LLM_MODEL}".strip()}


@api.post("/api/reset")
def reset():
    seed.reset()
    return {"ok": True}


@api.post("/api/call")
def call(body: Call):
    if body.visit_id is None:
        offer = runner.next_free_offer()
        if offer is None:
            raise HTTPException(409, "No waiting customer or no free slot")
        return runner.start_call(offer[0], "waitlist", offer[1])
    visit = postgres.get_visit(body.visit_id)
    if visit is None or visit["status"] != "pending" or visit["waiting_status"]:
        raise HTTPException(409, "This visit has already been called. Reset to start again.")
    return runner.start_call(body.visit_id)


@api.post("/api/reply")
def reply(body: Reply):
    return runner.reply(body.thread_id, body.text.strip() or NO_ANSWER)


@api.post("/api/human")
def human(body: Human):
    if body.thread_id not in {h["thread_id"] for h in postgres.open_handoffs() if h["blocking"]}:
        raise HTTPException(409, "This case is not waiting for a person")
    if body.action not in ("book", "release", "keep") or (body.action == "book" and not body.slot):
        raise HTTPException(422, "Use keep, release, or book with a slot")
    return runner.human(body.thread_id, body.action, body.slot or "")
