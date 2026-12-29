"""The state shared by all nodes of one phone call, plus the two helpers every agent uses."""
from typing import TypedDict

from langgraph.types import interrupt

NO_ANSWER = "no_answer"  # what a channel sends when the phone is not picked up


class CallState(TypedDict, total=False):
    visit_id: int
    thread_id: str
    kind: str              # "reminder" (already booked) or "waitlist" (offering a freed slot)
    offered_slot: str      # waitlist calls only
    lang: str              # "en" or "hi", follows the customer
    say: list[str]         # agent lines not yet delivered to the caller
    transcript: list[dict]
    reply: str             # latest input from the customer
    outcome: str           # empty while the call is still going
    no_answer_count: int
    wrong_key_count: int
    field: str             # detail being asked: problem | landmark | slot | change
    prompt: str            # a specific question to ask next (clarification, full slot...)
    suggested_slot: str
    retries: dict          # per-field clarification counter
    turns: int
    details: dict          # problem, landmark, slot, day
    handoff_reason: str    # set when a person must decide
    followups: list[str]   # things a person should follow up, without blocking the booking
    decision: str
    reason: str


def speak(state: CallState, *lines: str) -> dict:
    """Queue lines for the customer and add them to the transcript."""
    return {
        "say": state.get("say", []) + list(lines),
        "transcript": state.get("transcript", []) + [{"who": "agent", "text": x} for x in lines],
    }


def listen(state: CallState) -> dict:
    """Pause the graph until the channel (CLI, web page, phone) sends the customer's input.

    This node has no side effects on purpose: after a resume LangGraph runs it again
    from the top, so database writes live in the node that follows it.
    """
    reply = interrupt({"to": "customer", "say": state.get("say", [])})
    reply = str(reply).strip() or NO_ANSWER
    return {"say": [], "reply": reply,
            "transcript": state.get("transcript", []) + [{"who": "customer", "text": reply}]}
