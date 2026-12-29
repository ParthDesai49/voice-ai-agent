"""Agent 3: decide what happens to the booking and give a one-line reason.

These are plain rules, not an LLM: scheduling must be predictable and auditable.
"""
from langgraph.types import interrupt

from .. import config, messages
from ..db import mongo, postgres
from ..state import CallState, speak
from .detail import requested_day

PRESSED = {"confirmed": "confirmed the visit", "reschedule": "asked to reschedule"}


def decide(state: CallState) -> dict:
    visit_id, thread_id = state["visit_id"], state["thread_id"]
    visit = postgres.get_visit(visit_id)
    outcome = state.get("outcome", "")
    details = state.get("details", {})
    lang = state.get("lang", "en")
    waitlist = state["kind"] == "waitlist"
    handoff = state.get("handoff_reason", "")
    say = ""
    status, priority = "needs_human", None

    if outcome == "do_not_call":
        postgres.set_do_not_call(visit["customer_id"])
        status = "do_not_call"
        handoff = "Customer asked not to be called; check by message whether the visit stands"
    elif outcome == "urgent":
        priority = "urgent"
        handoff = f"URGENT safety risk reported: {details.get('problem', '')}"
    elif outcome == "no_answer" and not waitlist:
        status = "no_answer"
        handoff = f"No answer after {config.MAX_NO_ANSWER} attempts; slot held, not confirmed"
    elif outcome == "invalid_input":
        handoff = f"{config.MAX_WRONG_KEY} invalid key presses; intent unknown"

    if handoff and details.get("day") == "day_after":
        handoff += " (customer asked for the day after tomorrow)"

    if handoff:
        decision, reason = "human_handoff", handoff
        postgres.update_visit(visit_id, status, details.get("problem"),
                              details.get("landmark"), priority)
        postgres.note_on_booking(visit_id, reason)
        if waitlist:
            postgres.set_waiting_status(visit_id, "needs_human")
    elif outcome == "cancelled":
        decision, reason = "release_slot", "Customer cancelled; slot freed for the waiting list"
        postgres.release(visit_id, reason)
        postgres.update_visit(visit_id, "cancelled")
    elif outcome in ("declined", "no_answer"):  # waitlist offers only
        decision = "offer_next"
        reason = f"Waiting customer {'declined' if outcome == 'declined' else 'did not answer'}; try the next one"
        postgres.set_waiting_status(visit_id, "declined" if outcome == "declined" else "unreachable")
    else:  # confirmed or rescheduled, with all details
        slot = state.get("offered_slot") if waitlist else details.get("slot")
        day = requested_day(details)
        source = "accepted a freed slot from the waiting list" if waitlist else PRESSED[outcome]
        reason = f"Customer {source} and a technician was free at {slot}"
        technician = postgres.book(visit_id, day, slot, "confirmed", reason) if slot else None
        if technician is None:
            decision, reason = "human_handoff", f"Slot {slot} was taken before booking could finish"
            handoff = reason
            postgres.update_visit(visit_id, "needs_human")
            if waitlist:
                postgres.set_waiting_status(visit_id, "needs_human")
        else:
            decision = "book"
            status = "rescheduled" if outcome == "reschedule" else "confirmed"
            postgres.update_visit(visit_id, status, details.get("problem"), details.get("landmark"))
            if waitlist:
                postgres.set_waiting_status(visit_id, "booked")
            say = messages.t("booked", lang, date=day.strftime("%d %b"),
                             slot=config.SLOT_LABELS[slot], technician=technician)

    for note in state.get("followups", []):
        postgres.add_handoff(visit_id, thread_id, note, blocking=False)
        mongo.log_decision(thread_id, visit_id, "decision", "human_handoff", note)
    mongo.log_decision(thread_id, visit_id, "decision", decision, reason)

    update = {"decision": decision, "reason": reason, "handoff_reason": handoff}
    spoken = speak(state, say) if say else {}
    mongo.save_transcript(thread_id, visit_id, spoken.get("transcript", state["transcript"]),
                          outcome or "incomplete")
    return {**update, **spoken}


def human_handoff(state: CallState) -> dict:
    """Pause until a person answers, e.g. {"action": "book", "slot": "14-16"}."""
    visit_id, thread_id, reason = state["visit_id"], state["thread_id"], state["handoff_reason"]
    postgres.add_handoff(visit_id, thread_id, reason, blocking=True)
    if state.get("decision") == "human_retry":
        reason_shown = f"{reason} ({state['reason']})"
    else:
        reason_shown = reason
    answer = interrupt({"to": "human", "visit_id": visit_id, "reason": reason_shown,
                        "say": state.get("say", [])})

    action = answer.get("action", "keep")
    if action == "book":
        day = requested_day(state.get("details", {}))
        technician = postgres.book(visit_id, day, answer["slot"], "confirmed",
                                   "Booked by a human after review")
        if technician:
            postgres.update_visit(visit_id, "confirmed")
            if state["kind"] == "waitlist":
                postgres.set_waiting_status(visit_id, "booked")
            result = f"booked {day:%d %b} {answer['slot']} with {technician}"
        else:
            result = f"{answer['slot']} is full, nothing changed"
    elif action == "release":
        postgres.release(visit_id, "Released by a human after review")
        postgres.update_visit(visit_id, "cancelled")
        result = "slot released"
    else:
        result = "kept as it is"

    mongo.log_decision(thread_id, visit_id, "human", action, result)
    if "is full" in result:  # pause again so the person can pick another slot
        return {"decision": "human_retry", "reason": result}
    postgres.resolve_handoff(thread_id, reason, result)
    return {"say": [], "decision": f"human_{action}", "reason": result}
