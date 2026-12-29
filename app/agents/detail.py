"""Agent 2: collect problem, landmark and time slot from free text or speech."""
from datetime import timedelta

from langgraph.graph import END, START, StateGraph

from .. import config, llm, messages, rag
from ..db import mongo, postgres
from ..state import NO_ANSWER, CallState, listen, speak

DAY_OFFSET = {None: 0, "tomorrow": 0, "day_after": 1}


def requested_day(details: dict):
    return config.visit_date() + timedelta(days=DAY_OFFSET.get(details.get("day"), 0))


def labels(slots: list[str]) -> str:
    return ", ".join(config.SLOT_LABELS[s] for s in slots)


def next_field(state: CallState) -> str:
    """First detail still missing, or "" when we have everything."""
    if state.get("field") == "change":
        return "change"
    details = state.get("details", {})
    wanted = ["problem", "landmark"] + ([] if state["kind"] == "waitlist" else ["slot"])
    return next((f for f in wanted if not details.get(f)), "")


def question_for(state: CallState, field: str) -> str:
    lang = state.get("lang", "en")
    if field == "slot":
        free = postgres.free_slots(requested_day(state.get("details", {})), state["visit_id"])
        return messages.t("ask_slot", lang, slots=labels(free))
    return messages.t(f"ask_{field}", lang)


def ask(state: CallState) -> dict:
    field = next_field(state)
    text = state.get("prompt") or question_for(state, field)
    return {"field": field, "prompt": "", **speak(state, text)}


def understand(state: CallState) -> dict:
    reply, field = state["reply"], state["field"]
    turns = state.get("turns", 0) + 1
    if reply == NO_ANSWER:
        return {"turns": turns, "handoff_reason": "Call dropped before all details were collected"}

    visit = postgres.get_visit(state["visit_id"])
    asked = next((x["text"] for x in reversed(state["transcript"]) if x["who"] == "agent"), "")
    found = llm.analyze(reply, field, asked, visit["slot"] or state.get("offered_slot"))
    mongo.save_extraction(state["thread_id"], state["visit_id"], reply, found.model_dump())

    lang = found.language
    details = dict(state.get("details", {}))
    retries = dict(state.get("retries", {}))
    update = {"turns": turns, "lang": lang, "details": details, "retries": retries}

    def end(outcome: str = "", handoff: str = "", say: str = "") -> dict:
        if outcome:
            update["outcome"] = outcome
        if handoff:
            update["handoff_reason"] = handoff
        if say:
            update.update(speak(state, say))
        return update

    def ask_again(why: str, prompt: str, key: str = "") -> dict:
        """Allow one retry per kind of problem, then give the case to a person."""
        key = key or field
        retries[key] = retries.get(key, 0) + 1
        if retries[key] > 1:
            return end(handoff=why, say=messages.t("to_human", lang))
        update["prompt"] = prompt
        return update

    # 1. Things that stop the normal flow
    if found.intent == "do_not_call":
        return end("do_not_call", say=messages.t("do_not_call", lang))
    if found.urgent:
        details["problem"] = found.problem or reply
        return end("urgent", say=messages.t("urgent", lang))
    if turns > config.MAX_DETAIL_TURNS:
        return end(handoff="Details not completed after many replies",
                   say=messages.t("to_human", lang))

    # 2. A question goes to RAG, then we ask for the same detail again
    if found.intent == "question":
        for name in ("problem", "landmark"):  # "Drum is noisy, what will it cost?"
            if getattr(found, name) and not details.get(name):
                details[name] = getattr(found, name)
        answer, _ = rag.answer_question(reply, lang)
        if answer is None:
            answer = messages.t("unknown_answer", lang)
            update["followups"] = state.get("followups", []) + [f"Unanswered question: {reply}"]
        update.update(speak(state, answer))
        return update

    # 3. Change of plan
    if found.intent == "cancel":
        outcome = "declined" if state["kind"] == "waitlist" else "cancelled"
        return end(outcome, say=messages.t("ack_cancel" if outcome == "cancelled" else "ack_decline"))
    # A waiting-list offer is only for tomorrow's free slot.
    if state["kind"] == "waitlist" and (found.intent == "reschedule" or found.day in ("day_after", "later")):
        details["day"] = found.day
        return end(handoff="Waiting-list customer wants a different day or time",
                   say=messages.t("to_human", lang))
    if found.intent == "not_available" and field != "change":
        # never book a time taken from "I won't be home at 4"
        if state["kind"] == "waitlist":
            return end("declined", say=messages.t("ack_decline"))
        details.pop("slot", None)
        update.update({"field": "change", "prompt": messages.t("ask_change", lang)})
        return update
    if field == "change":
        # "I won't be home tomorrow" said again is not a new time
        still_away = found.intent == "not_available" and found.day in (None, "tomorrow")
        if not still_away and (found.intent == "reschedule" or found.slot or found.day):
            details.pop("slot", None)
            update.update({"field": "", "outcome": "reschedule"})
            if found.day:
                details["day"] = found.day
            if not found.slot:
                return update
            field = "slot"  # they already named a new time, check it below
        else:
            return ask_again("Customer will not be home; unclear whether to move or cancel",
                             messages.t("repeat", lang, question=messages.t("ask_change", lang)))
    elif found.intent in ("reschedule", "not_available"):
        update["outcome"] = "reschedule"

    # 4. Store what we learned
    # Time words count only when we are talking about time: "leaking since Monday" is a
    # description of the problem, not a request to come on Monday.
    about_time = field == "slot" or found.intent in ("reschedule", "not_available")
    if found.day and about_time:
        details["day"] = found.day
    for name in ("problem", "landmark"):
        value = getattr(found, name)
        if value and (field == name or not details.get(name)):
            details[name] = value

    if details.get("day") == "later":
        return end("reschedule", handoff="Customer wants a later date; a person must fix the date",
                   say=messages.t("to_human", lang))

    day = requested_day(details)
    free = postgres.free_slots(day, state["visit_id"])

    if field == "slot":
        slot = found.slot
        suggested = state.get("suggested_slot")
        if found.intent == "confirm" and suggested and not found.uncertain and not slot:
            slot = suggested
        elif found.uncertain or not slot:
            if not free:
                return end(handoff="No free slot on that day", say=messages.t("to_human", lang))
            guess = slot if slot in free else free[0]
            update["suggested_slot"] = guess
            return ask_again("Preferred time still unclear after one clarification",
                             messages.t("suggest_slot", lang, slot=config.SLOT_LABELS[guess]))
        if slot in free:
            details["slot"] = slot
        else:
            if not free:
                return end(handoff="No free slot on that day", say=messages.t("to_human", lang))
            details.pop("slot", None)
            update.update({"field": "slot", "suggested_slot": ""})
            field = "slot"
            return ask_again("Requested slot is full and no alternative was accepted",
                             messages.t("slot_full", lang, slot=config.SLOT_LABELS[slot],
                                        slots=labels(free)), key="slot_full")
        return update

    if field in ("problem", "landmark") and not details.get(field):
        return ask_again(f"Could not understand the {field}",
                         messages.t("repeat", lang, question=messages.t(f"ask_{field}", lang)))
    return update


def after_understand(state: CallState) -> str:
    finished = state.get("handoff_reason") or state.get("outcome") in (
        "urgent", "do_not_call", "cancelled", "declined")
    if finished or (not state.get("prompt") and not next_field(state)):
        return END
    return "ask"


def build():
    graph = StateGraph(CallState)
    graph.add_node("ask", ask)
    graph.add_node("listen_detail", listen)
    graph.add_node("understand", understand)
    graph.add_edge(START, "ask")
    graph.add_edge("ask", "listen_detail")
    graph.add_edge("listen_detail", "understand")
    graph.add_conditional_edges("understand", after_understand, ["ask", END])
    return graph.compile()
