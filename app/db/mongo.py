"""MongoDB: documents whose shape varies (transcripts, extracted JSON, decision logs)."""
from datetime import datetime, timezone
from functools import lru_cache

from pymongo import MongoClient

from .. import config


@lru_cache(maxsize=1)
def db():
    return MongoClient(config.MONGO_URL, serverSelectionTimeoutMS=3000)[config.MONGO_DB]


def clear() -> None:
    for name in ("transcripts", "extractions", "decision_logs"):
        db()[name].delete_many({})


def now():
    return datetime.now(timezone.utc)


def save_transcript(thread_id: str, visit_id: int, turns: list[dict], outcome: str) -> None:
    # upsert: the same call is updated, never duplicated
    db().transcripts.update_one(
        {"thread_id": thread_id},
        {"$set": {"visit_id": visit_id, "outcome": outcome, "turns": turns, "updated_at": now()}},
        upsert=True)


def save_extraction(thread_id: str, visit_id: int, reply: str, data: dict) -> None:
    db().extractions.insert_one({"thread_id": thread_id, "visit_id": visit_id, "reply": reply,
                                 "data": data, "created_at": now()})


def log_decision(thread_id: str, visit_id: int, agent: str, decision: str, reason: str) -> None:
    db().decision_logs.insert_one({"thread_id": thread_id, "visit_id": visit_id, "agent": agent,
                                   "decision": decision, "reason": reason, "created_at": now()})


def cases_sent_to_human() -> list[dict]:
    """db.decision_logs.find({"decision": "human_handoff"})"""
    return list(db().decision_logs.find({"decision": "human_handoff"}, {"_id": 0}).sort("created_at", 1))
