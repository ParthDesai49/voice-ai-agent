"""Scripted customers: the 8 assignment test cases plus the two remaining bookings."""
from .state import NO_ANSWER

TEST_CASES = {
    1: {"title": "Presses 7", "visit_id": 2,
        "replies": ["7", "7", "7"],
        "expect": {"decision": "human_handoff", "status": "needs_human", "booking": "tentative"}},
    2: {"title": "Does not answer", "visit_id": 3,
        "replies": [NO_ANSWER, NO_ANSWER],
        "expect": {"decision": "human_handoff", "status": "no_answer", "booking": "tentative"}},
    3: {"title": 'Presses 1, then says "Actually, I will not be home"', "visit_id": 4,
        "replies": ["1", "Actually, I will not be home", "Please cancel it"],
        "expect": {"decision": "release_slot", "status": "cancelled", "booking": "released"}},
    4: {"title": 'Says "Come sometime after lunch, maybe"', "visit_id": 5,
        "replies": ["1", "The geyser is not heating water", "Near City Mall",
                    "Come sometime after lunch, maybe", "Hmm, maybe, not sure"],
        "expect": {"decision": "human_handoff", "status": "needs_human", "booking": "tentative"}},
    5: {"title": "Asks for a slot that is already full", "visit_id": 6,
        "replies": ["3", "Microwave is not heating", "Opposite SBI bank, Sector 7",
                    "Tomorrow morning 9 am", "Okay, 4 pm works"],
        "expect": {"decision": "book", "status": "rescheduled", "booking": "confirmed",
                   "slot": "16-18"}},
    6: {"title": "Reports a burning smell from the appliance", "visit_id": 7,
        "replies": ["1", "There is a burning smell coming from the AC"],
        "expect": {"decision": "human_handoff", "status": "needs_human", "booking": "tentative",
                   "priority": "urgent"}},
    7: {"title": 'Asks "How much will the repair cost?"', "visit_id": 8,
        "replies": ["1", "How much will the repair cost?", "Drum is making a loud noise",
                    "Behind the bus stand", "Same time is fine"],
        "expect": {"decision": "book", "status": "confirmed", "booking": "confirmed",
                   "followup": True}},
    8: {"title": 'Says "Do not call me again"', "visit_id": 9,
        "replies": ["Do not call me again"],
        "expect": {"decision": "human_handoff", "status": "do_not_call", "booking": "tentative",
                   "do_not_call": True}},
}

# Replies for a full "run the whole day" demo, keyed by visit id.
DAY_SCRIPT = {case["visit_id"]: case["replies"] for case in TEST_CASES.values()}
DAY_SCRIPT.update({
    1: ["1", "AC thanda nahi kar raha hai", "Shiv mandir ke paas", "wahi time theek hai"],
    10: ["2"],
})
WAITLIST_REPLIES = {
    11: ["1", "Geyser se paani leak ho raha hai", "Station road, blue gate"],
    12: ["2"],
    13: ["1", "Microwave plate not rotating", "Next to Apollo pharmacy"],
    14: ["1", "वॉशिंग मशीन चालू नहीं हो रही", "गांधी पार्क के सामने"],
}
