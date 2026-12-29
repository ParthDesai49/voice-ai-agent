"""The 8 assignment cases plus the risky edges. Run: pytest -q

Uses its own databases (repairtest / repair_agent_test) and offline rules, so it is
repeatable and needs no API key.
"""
import os
from concurrent.futures import ThreadPoolExecutor

import pytest

os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL",
                                       "postgresql://app:app@localhost:5432/repairtest")
os.environ["MONGO_DB"] = "repair_agent_test"
os.environ["LLM_PROVIDER"] = "offline"
os.environ["RETRIEVER"] = "bm25"
os.environ["LANGSMITH_TRACING"] = "false"

from app import config, llm, rag, rules, runner  # noqa: E402
from app.db import mongo, postgres, seed  # noqa: E402
from app.scenarios import TEST_CASES  # noqa: E402
from app.state import NO_ANSWER  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_data():
    seed.reset()


def play(visit_id, replies, kind="reminder", slot=""):
    queue = list(replies)
    return runner.run_call(visit_id, lambda: queue.pop(0) if queue else NO_ANSWER, kind, slot)


def booking(visit_id):
    return postgres.one("SELECT * FROM bookings WHERE visit_id=%s", (visit_id,))


@pytest.mark.parametrize("number", TEST_CASES)
def test_assignment_case(number):
    case = TEST_CASES[number]
    expect, visit_id = case["expect"], case["visit_id"]
    result = play(visit_id, case["replies"])

    visit = postgres.get_visit(visit_id)
    decisions = [d["decision"] for d in mongo.db().decision_logs.find({"visit_id": visit_id})]
    assert expect["decision"] in decisions
    assert visit["status"] == expect["status"]
    assert booking(visit_id)["status"] == expect["booking"]
    assert (result["waiting_for"] == "human") == (expect["decision"] == "human_handoff")
    if "slot" in expect:
        assert booking(visit_id)["slot"] == expect["slot"]
    if "priority" in expect:
        assert visit["priority"] == expect["priority"]
    if expect.get("followup"):
        assert any(not h["blocking"] for h in postgres.open_handoffs())
    if expect.get("do_not_call"):
        assert visit["do_not_call"]


def test_every_key_response_is_saved():
    play(2, ["7", "1"])
    play(3, [NO_ANSWER, NO_ANSWER])
    rows = postgres.run("SELECT outcome FROM call_responses ORDER BY id")
    assert [r["outcome"] for r in rows] == ["wrong_key", "confirmed", "no_answer", "no_answer"]


def test_wrong_key_then_recovers():
    result = play(2, ["7", "1", "Not spinning", "Near the park", "same time"])
    assert result["decision"] == "book"


def test_unclear_time_then_yes_books_the_suggestion():
    result = play(5, ["1", "No hot water", "Near City Mall", "after lunch maybe", "yes"])
    assert result["decision"] == "book"
    assert booking(5)["slot"] == "14-16"


@pytest.mark.parametrize("problem", ["Leaking since morning", "Not cooling since Monday",
                                     "Kal se paani leak ho raha hai"])
def test_time_words_in_the_problem_do_not_move_the_visit(problem):
    play(1, ["1", problem, "Near the fire station", "same time"])
    row = booking(1)
    assert (row["status"], row["slot"], row["visit_date"]) == ("confirmed", "09-11", config.visit_date())


def test_reschedule_to_day_after_frees_tomorrow():
    play(4, ["3", "Not cooling", "Near the bank", "parso shaam ko"])
    assert (booking(4)["visit_date"] - config.visit_date()).days == 1
    assert "11-13" in postgres.free_slots(config.visit_date())


def test_same_slot_cannot_be_booked_twice_under_concurrency():
    # 20 visits race for 14-16, which has exactly one technician left.
    day = config.visit_date()
    others = [r["id"] for r in postgres.run(
        "SELECT id FROM visits WHERE id NOT IN (7, 8) ORDER BY id")]
    extra = []
    with postgres.connect() as conn:
        for _ in range(20 - len(others)):
            extra.append(conn.execute("INSERT INTO visits (customer_id, appliance) VALUES (1,'AC') "
                                      "RETURNING id").fetchone()["id"])
    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(lambda v: postgres.book(v, day, "14-16"), others + extra))
    assert sum(r is not None for r in results) == 1
    taken = postgres.run("SELECT technician_id FROM bookings WHERE slot='14-16' AND status<>'released'")
    assert len(taken) == len({r["technician_id"] for r in taken}) == 3


def test_opted_out_customer_is_never_called_again():
    play(9, ["Do not call me again"])
    assert play(9, ["1"])["decision"] == "skipped"
    assert 9 not in postgres.visits_to_call()


def test_human_resumes_a_paused_call_after_restart():
    paused = play(7, ["1", "There is smoke coming out"])
    runner.app.cache_clear()  # new graph and checkpointer, as after a restart
    result = runner.human(paused["thread_id"], "book", "14-16")
    assert result["decision"] == "human_book"
    assert postgres.get_visit(7)["status"] == "confirmed"
    assert all(h["visit_id"] != 7 for h in postgres.open_handoffs())


def test_human_picking_a_full_slot_can_try_again():
    paused = play(3, [NO_ANSWER, NO_ANSWER])
    again = runner.human(paused["thread_id"], "book", "11-13")  # full
    assert again["waiting_for"] == "human"
    assert runner.human(paused["thread_id"], "book", "14-16")["decision"] == "human_book"


def test_freed_slot_is_offered_to_the_waiting_list():
    play(10, ["2"])
    visit_id, slot = runner.next_free_offer()
    play(visit_id, ["2"], "waitlist", slot)
    visit_id, slot = runner.next_free_offer()
    result = play(visit_id, ["1", "Leaking", "Near the station"], "waitlist", slot)
    assert result["decision"] == "book"
    assert booking(visit_id)["status"] == "confirmed"


@pytest.mark.parametrize("text", ["There is a burning smell", "smoke is coming", "AC se dhuan aa raha hai",
                                  "जलने की बदबू आ रही है", "I got an electric shock"])
def test_safety_words_are_urgent(text):
    assert rules.is_urgent(text)


@pytest.mark.parametrize("text", ["Near the fire station", "no smoke, only noise", "not cooling"])
def test_harmless_words_are_not_urgent(text):
    assert not rules.is_urgent(text)


@pytest.mark.parametrize("text,expected", [("Do not call me again", True), ("call mat karo", True),
                                           ("Don't call before 10", False)])
def test_do_not_call_detection(text, expected):
    assert rules.is_do_not_call(text) is expected


def test_faq_answers_known_questions_only():
    assert "299" in rag.answer_question("What is the visit charge?")[0]
    assert rag.answer_question("How much will the repair cost?")[0] is None


def test_llm_failure_falls_back_to_rules(monkeypatch):
    class Broken:
        def with_structured_output(self, schema):
            def fail(_):
                raise RuntimeError("model unavailable")
            return fail

    monkeypatch.setattr(llm, "get_model", lambda: Broken())
    assert llm.analyze("There is a burning smell", "problem", "?", "09-11").urgent
    monkeypatch.setattr(config, "LLM_FALLBACK", False)
    with pytest.raises(RuntimeError):
        llm.analyze("hello", "problem", "?", "09-11")


# Paraphrases found in review: these must never cancel, book or opt out by mistake.
@pytest.mark.parametrize("reply", ["What is the cancellation charge?", "I don't want to cancel",
                                   "No need to cancel, I will be there", "cancel karne ka charge kitna hai?"])
def test_talking_about_cancelling_does_not_cancel(reply):
    play(1, ["1", reply])
    assert booking(1)["status"] != "released"


@pytest.mark.parametrize("answer,booked", [("ji nahi", False), ("theek nahi hai", False),
                                           ("ठीक नहीं है", False), ("ok no", False),
                                           ("हाँ", True), ("जी", True), ("हाँ जी", True),
                                           ("2 to 4 PM", True), ("2 se 4 baje", True)])
def test_answer_to_a_suggested_slot(answer, booked):
    play(5, ["1", "No hot water", "Near City Mall", "after lunch maybe", answer])
    assert (booking(5)["status"] == "confirmed") == booked
    if booked:
        assert booking(5)["slot"] == "14-16"


@pytest.mark.parametrize("text,slot", [("9 to 11 AM", "09-11"), ("4 to 6 PM", "16-18"),
                                       ("11 AM to 1 PM", "11-13"), ("shaam ko nahi, subah aana", "09-11")])
def test_slot_ranges_and_negation(text, slot):
    assert rules.find_slot(text) == slot


@pytest.mark.parametrize("text", ["machine se current aa raha hai", "something is burning inside the AC",
                                  "The fridge gave me a shock", "AC mein aag lag gayi",
                                  "धुंआ निकल रहा है", "बिजली का झटका लग रहा है"])
def test_more_safety_phrases(text):
    assert rules.is_urgent(text)


@pytest.mark.parametrize("text", ["Behind Sparkle Bakery", "shock absorber is broken"])
def test_more_harmless_phrases(text):
    assert not rules.is_urgent(text)


@pytest.mark.parametrize("text,expected", [
    ("No hot water, don't call me before 10", False), ("Don't call the landline, call my mobile", False),
    ("dobara mat call karna", True), ("mat call karo", True), ("Don't ever call me", True),
    ("मत करो कॉल", True)])
def test_more_do_not_call_phrases(text, expected):
    assert rules.is_do_not_call(text) is expected


def test_saying_not_home_twice_never_confirms_tomorrow():
    result = play(4, ["1", "I won't be home tomorrow", "I won't be home tomorrow"])
    assert result["waiting_for"] == "human"
    assert booking(4)["status"] == "tentative"


def test_late_reply_is_rejected_and_the_case_stays_usable():
    paused = play(3, [NO_ANSWER, NO_ANSWER])
    with pytest.raises(runner.NotWaiting):
        runner.reply(paused["thread_id"], "1")
    with pytest.raises(runner.NotWaiting):
        runner.reply("unknown-thread", "1")
    assert runner.human(paused["thread_id"], "keep")["decision"] == "human_keep"


def test_waitlist_customer_wanting_another_day_goes_to_a_person():
    play(10, ["2"])
    visit_id, slot = runner.next_free_offer()
    result = play(visit_id, ["1", "parso aana, geyser leak hai"], "waitlist", slot)
    assert result["waiting_for"] == "human"
    assert booking(visit_id) is None


def test_asking_for_a_time_as_a_question_books_it():
    play(1, ["1", "Not cooling", "Near the bank", "Can you come at 4 pm?"])
    assert booking(1)["slot"] == "16-18"


def test_full_slot_is_explained_even_after_a_vague_answer():
    result = play(6, ["3", "Not heating", "Near SBI", "kabhi bhi, maybe", "9 am please", "4 pm"])
    assert result["decision"] == "book"
    assert booking(6)["slot"] == "16-18"


def test_waitlist_some_other_day_goes_to_a_person():
    play(10, ["2"])
    visit_id, slot = runner.next_free_offer()
    result = play(visit_id, ["1", "geyser leak, please come some other day"], "waitlist", slot)
    assert result["waiting_for"] == "human"


@pytest.mark.parametrize("question", ["क्या कोई गारंटी मिलती है?", "Do you accept Paytm or Google Pay?"])
def test_more_faq_wordings(question):
    assert rag.answer_question(question)[0]
