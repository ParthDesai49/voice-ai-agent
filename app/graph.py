"""The LangGraph graph for one phone call.

    calling agent -> detail agent -> decision agent -> (human handoff) -> end

State is checkpointed in PostgreSQL, so a call paused for a human survives a restart.
"""
import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from psycopg.rows import dict_row

from . import config
from .agents import calling, decision, detail
from .state import CallState


def after_calling(state: CallState) -> str:
    return "detail_agent" if state.get("outcome") in ("confirmed", "reschedule") else "decision_agent"


def after_decision(state: CallState) -> str:
    return "human_handoff" if state.get("handoff_reason") else END


def build(checkpointer):
    graph = StateGraph(CallState)
    graph.add_node("calling_agent", calling.build())
    graph.add_node("detail_agent", detail.build())
    graph.add_node("decision_agent", decision.decide)
    graph.add_node("human_handoff", decision.human_handoff)
    graph.add_edge(START, "calling_agent")
    graph.add_conditional_edges("calling_agent", after_calling, ["detail_agent", "decision_agent"])
    graph.add_edge("detail_agent", "decision_agent")
    graph.add_conditional_edges("decision_agent", after_decision, ["human_handoff", END])
    graph.add_conditional_edges(
        "human_handoff", lambda s: "human_handoff" if s.get("decision") == "human_retry" else END,
        ["human_handoff", END])
    return graph.compile(checkpointer=checkpointer)


def postgres_checkpointer() -> PostgresSaver:
    conn = psycopg.connect(config.DATABASE_URL, autocommit=True, row_factory=dict_row,
                           prepare_threshold=0)
    saver = PostgresSaver(conn)
    saver.setup()
    return saver
