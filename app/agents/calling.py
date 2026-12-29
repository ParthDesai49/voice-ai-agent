"""Agent 1: greet, play the key menu, record every response."""
from langgraph.graph import END, START, StateGraph

from .. import config, messages, rag, rules
from ..db import postgres
from ..state import NO_ANSWER, CallState, listen, speak


def menu(state: CallState) -> str:
    if state["kind"] == "waitlist":
        return messages.WAITLIST_MENU.format(slot=config.SLOT_LABELS[state["offered_slot"]])
    return messages.MENU


def greet(state: CallState) -> dict:
    visit = postgres.get_visit(state["visit_id"])
    greeting = messages.t("greeting", name=visit["name"], appliance=visit["appliance"])
    return speak(state, greeting, menu(state))


def handle_key(state: CallState) -> dict:
    reply, lang = state["reply"], state.get("lang", "en")
    update: dict = {}

    if reply == NO_ANSWER:
        attempts = state.get("no_answer_count", 0) + 1
        update["no_answer_count"] = attempts
        label = "no_answer"
        if attempts >= config.MAX_NO_ANSWER:
            update["outcome"] = "no_answer"
        else:
            update.update(speak(state, menu(state)))  # redial
    elif reply == "1":
        label = "confirmed"
        update = {"outcome": "confirmed", **speak(state, messages.t("ack_confirm"))}
    elif reply == "2":
        label = "declined" if state["kind"] == "waitlist" else "cancelled"
        key = "ack_decline" if state["kind"] == "waitlist" else "ack_cancel"
        update = {"outcome": label, **speak(state, messages.t(key))}
    elif reply == "3" and state["kind"] == "reminder":
        label = "reschedule"
        update = {"outcome": "reschedule", **speak(state, messages.t("ack_reschedule"))}
    elif rules.is_do_not_call(reply):
        label = "do_not_call"
        update = {"outcome": "do_not_call", "lang": rules.language_of(reply),
                  **speak(state, messages.t("do_not_call", rules.language_of(reply)))}
    elif rules.is_urgent(reply):
        label = "urgent"
        lang = rules.language_of(reply)
        update = {"outcome": "urgent", "lang": lang, "details": {"problem": reply},
                  **speak(state, messages.t("urgent", lang))}
    elif rules.is_question(reply) and not rules.find_slot(reply):
        label = "question"
        lang = rules.language_of(reply)
        answer, _ = rag.answer_question(reply, lang)
        if answer is None:
            answer = messages.t("unknown_answer", lang)
            update["followups"] = state.get("followups", []) + [f"Unanswered question: {reply}"]
        update.update(speak(state, answer, menu(state)))
    else:
        attempts = state.get("wrong_key_count", 0) + 1
        update["wrong_key_count"] = attempts
        label = "wrong_key"
        if attempts >= config.MAX_WRONG_KEY:
            update.update({"outcome": "invalid_input",
                           **speak(state, messages.t("to_human", lang))})
        else:
            update.update(speak(state, messages.t("invalid_key"), menu(state)))

    postgres.record_response(state["visit_id"], state["thread_id"], reply, label)
    return update


def build():
    graph = StateGraph(CallState)
    graph.add_node("greet", greet)
    graph.add_node("listen_key", listen)
    graph.add_node("handle_key", handle_key)
    graph.add_edge(START, "greet")
    graph.add_edge("greet", "listen_key")
    graph.add_edge("listen_key", "handle_key")
    graph.add_conditional_edges("handle_key",
                                lambda s: END if s.get("outcome") else "listen_key",
                                ["listen_key", END])
    return graph.compile()
