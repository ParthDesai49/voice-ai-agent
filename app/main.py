"""Command line: python -m app.main <seed|day|call|handoffs|resolve|schedule|queries>"""
import argparse
import logging
import sys

from . import config, runner
from .db import mongo, postgres, seed
from .scenarios import DAY_SCRIPT, WAITLIST_REPLIES
from .state import NO_ANSWER


def show(line: str) -> None:
    print(f"  AGENT    | {line}".replace("\n", "\n           | "))


def scripted(replies: list[str]):
    queue = list(replies)

    def next_reply() -> str:
        text = queue.pop(0) if queue else NO_ANSWER
        print(f"  CUSTOMER | {text}")
        return text

    return next_reply


def typed() -> str:
    return input("  YOU      | (key or words, Enter = no answer) ").strip() or NO_ANSWER


def finish(result: dict) -> None:
    if result["waiting_for"] == "human":
        print(f"  HANDOFF  | {result['reason']}\n             thread: {result['thread_id']}")
    else:
        print(f"  DECISION | {result['decision']}: {result['reason']}")


def call(visit_id: int, get_reply, kind: str = "reminder", slot: str = "") -> None:
    visit = postgres.get_visit(visit_id)
    print(f"\n=== Calling {visit['name']} (visit {visit_id}, {kind}) ===")
    finish(runner.run_call(visit_id, get_reply, kind, slot, show=show))


def run_day(interactive: bool = False) -> None:
    """Call every unconfirmed booking, then offer freed slots to the waiting list."""
    for visit_id in postgres.visits_to_call():
        call(visit_id, typed if interactive else scripted(DAY_SCRIPT.get(visit_id, [])))
    while offer := runner.next_free_offer():
        visit_id, slot = offer
        call(visit_id, typed if interactive else scripted(WAITLIST_REPLIES.get(visit_id, [])),
             "waitlist", slot)
    print_schedule()


def print_schedule() -> None:
    print(f"\n=== Schedule for {config.visit_date():%d %b %Y} ===")
    for row in postgres.schedule():
        print(f"{row['technician']:<7} {row['slot']}  {row['customer']:<15} "
              f"{row['status']:<10} {row['reason']}")
    print("\n=== Waiting for a person ===")
    for item in postgres.open_handoffs():
        kind = "paused" if item["blocking"] else "follow-up"
        print(f"[{kind}] visit {item['visit_id']} {item['name']}: {item['reason']}")


def print_queries() -> None:
    print("-- SQL (app/db/schedule.sql)")
    for row in postgres.schedule():
        print(dict(row))
    print('\n// MongoDB: db.decision_logs.find({"decision": "human_handoff"})')
    for doc in mongo.cases_sent_to_human():
        print(doc)
    print("\n// MongoDB: one saved document, db.transcripts.findOne()")
    print(mongo.db().transcripts.find_one({}, {"_id": 0}))


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Repair visit confirmation agent")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed", help="reset and load mock data")
    day = commands.add_parser("day", help="run all calls for tomorrow")
    day.add_argument("--interactive", action="store_true", help="you type the customer's replies")
    one = commands.add_parser("call", help="call one visit and type the replies yourself")
    one.add_argument("visit_id", type=int)
    commands.add_parser("handoffs", help="list cases waiting for a person")
    resolve = commands.add_parser("resolve", help="answer a paused case")
    resolve.add_argument("thread_id")
    resolve.add_argument("action", choices=["book", "release", "keep"])
    resolve.add_argument("slot", nargs="?", default="", choices=["", *config.SLOTS])
    commands.add_parser("schedule", help="show tomorrow's schedule")
    commands.add_parser("queries", help="show the SQL and MongoDB queries")
    args = parser.parse_args()

    if args.command == "seed":
        seed.reset()
        print("Mock data loaded.")
    elif args.command == "day":
        run_day(args.interactive)
    elif args.command == "call":
        call(args.visit_id, typed)
    elif args.command == "handoffs":
        for item in postgres.open_handoffs():
            print(item)
    elif args.command == "resolve":
        waiting = {h["thread_id"] for h in postgres.open_handoffs() if h["blocking"]}
        if args.thread_id not in waiting:
            sys.exit("No paused case with that thread id.")
        if args.action == "book" and not args.slot:
            sys.exit("Give a slot, e.g. resolve <thread_id> book 14-16")
        print(runner.human(args.thread_id, args.action, args.slot)["reason"])
    elif args.command == "schedule":
        print_schedule()
    else:
        print_queries()


if __name__ == "__main__":
    main()
