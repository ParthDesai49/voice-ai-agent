"""Drive calls through the graph. CLI, web page and tests all use these functions."""
import uuid
from functools import lru_cache

from langgraph.types import Command
from langsmith import traceable

from . import config
from .db import postgres
from .graph import build, postgres_checkpointer


@lru_cache(maxsize=1)
def app():
    return build(postgres_checkpointer())


def settings(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "run_name": "repair_call_step",
            "metadata": {"thread_id": thread_id, "llm_provider": config.LLM_PROVIDER}}


def step(thread_id: str, payload) -> dict:
    """Run until the graph pauses or ends, and describe what it is waiting for."""
    result = app().invoke(payload, settings(thread_id))
    if result.get("__interrupt__"):
        waiting = result["__interrupt__"][0].value
        return {"thread_id": thread_id, "waiting_for": waiting["to"], "say": waiting["say"],
                "reason": waiting.get("reason", "")}
    return {"thread_id": thread_id, "waiting_for": None, "say": result.get("say", []),
            "decision": result.get("decision"), "reason": result.get("reason", "")}


class NotWaiting(Exception):
    """A late, duplicate or unknown event: the call is not waiting for this input."""


def require(thread_id: str, who: str) -> None:
    pending = app().get_state(settings(thread_id)).interrupts
    if not pending or pending[0].value["to"] != who:
        raise NotWaiting(f"This call is not waiting for the {who}")


def start_call(visit_id: int, kind: str = "reminder", offered_slot: str = "") -> dict:
    visit = postgres.get_visit(visit_id)
    if visit["do_not_call"]:
        return {"thread_id": None, "waiting_for": None, "say": [],
                "decision": "skipped", "reason": "Customer opted out of calls"}
    thread_id = f"visit-{visit_id}-{uuid.uuid4().hex[:8]}"
    return step(thread_id, {"visit_id": visit_id, "thread_id": thread_id, "kind": kind,
                            "offered_slot": offered_slot, "say": [], "transcript": []})


def reply(thread_id: str, text: str) -> dict:
    require(thread_id, "customer")
    return step(thread_id, Command(resume=text))


def human(thread_id: str, action: str, slot: str = "") -> dict:
    require(thread_id, "human")
    return step(thread_id, Command(resume={"action": action, "slot": slot}))


@traceable(name="repair_call", run_type="chain")
def run_call(visit_id: int, get_reply, kind: str = "reminder", offered_slot: str = "",
             show=lambda line: None) -> dict:
    """Run one whole call. `get_reply()` returns the next thing the customer says.

    @traceable groups every pause and resume of the call into a single LangSmith trace.
    """
    result = start_call(visit_id, kind, offered_slot)
    while True:
        for line in result["say"]:
            show(line)
        if result["waiting_for"] != "customer":
            return result
        result = reply(result["thread_id"], get_reply())


def next_free_offer() -> tuple[int, str] | None:
    """The next waiting customer and the freed slot to offer them."""
    waiting, free = postgres.waiting_visits(), postgres.free_slots(config.visit_date())
    return (waiting[0], free[0]) if waiting and free else None
