"""Keyword rules.

Two jobs:
1. Safety net: burning smell and "do not call" are checked here even when an LLM
   is used, so a model mistake can never hide them.
2. Offline parser: lets the whole system run and be tested without an API key.
"""
import re

from .models import TurnAnalysis

URGENT = re.compile(
    r"\bburn(ing|t)\b|smell(s|ing)?\s+(of\s+)?burn|smoke|\bspark(s|ing|ed)?\b|"
    r"\bfire\b(?!\s+(station|brigade))|\bshock(ed|s)?\b(?!\s*absorb)|short\s*circuit|gas\s+leak|"
    r"current\s+(aa|lag|maar|mar)|aag\s+lag|kuch\s+jal|jal(ne|a)\s+(ki\s+|jaisi\s+)?(smell|badbu|badboo|boo|mehak)|"
    r"dhuan|dhua\b|chingari|जलने|कुछ जल|धु[ँं]?आ|चिंगारी|करंट|झटका|आग लग",
    re.I)
NEGATED_URGENT = re.compile(
    r"\b(no|not any|without)\s+(burning\s+smell|burning|smoke|sparks?|sparking|fire|shock)\b", re.I)
DO_NOT_CALL = re.compile(
    r"(do\s*not|don'?t|stop|never)\s+(ever\s+)?(call|phone)(ing)?"
    r"(?!(\s+(me|us))?\s+(before|after|till|until)|\s+(the|my)\s+(landline|office|other))|"
    r"remove my number|(call|phone|fone)\s+(mat|na)\s+(karo|karna|kariye|kijiye|karein)|"
    r"\bmat\s+(call|phone|fone)\b|(कॉल|फोन|फ़ोन)\s+(मत|ना)|मत\s+(करो\s+|करना\s+)?(कॉल|फोन|फ़ोन)", re.I)

QUESTION = re.compile(
    r"\?|^\s*(how (much|long|many|do|can)|what (is|are|will|time|about)|when (will|can|is|do|are)|"
    r"where (is|are|can)|which|why|do you|can you|can i|is there|are you|will you)\b|"
    r"\b(kitna|kitne|kitni|kya hai|kab)\b|कितना|कितने|कब", re.I)
NOT_AVAILABLE = re.compile(
    r"(not|won'?t|will not)\s+(be\s+)?(at\s+)?(home|available|there)|ghar\s+(pe|par)\s+(nahi|nhi)|"
    r"bahar\s+(hoon|rahunga|rahungi|ja)|घर (पर|पे) नहीं", re.I)
CANCEL = re.compile(r"cancel|\bradd\b|nahi chahiye|mat aana|do not (come|visit)|कैंसल|रद्द|नहीं चाहिए", re.I)
NEGATED_CANCEL = re.compile(
    r"(don'?t|do not|not|no need to|mat|nahi)\s+(\w+\s+){0,2}cancel|cancel\s+(\w+\s+)?(mat|nahi)\b|"
    r"(कैंसल|रद्द)\s+(मत|नहीं)", re.I)
PRICE = re.compile(r"charge|cost|price|\bfees?\b|\brate\b|how much|kitn[aie]|paisa|कितन|चार्ज", re.I)
TIME_REQUEST = re.compile(
    r"can you (come|visit)|can (i|we) (get|have)|is .{0,25}\b(ok|okay|fine|possible|free)\b|"
    r"aa sakt|chalega|ho sakta|possible", re.I)
NO = re.compile(r"\b(no|not|nahi|nahin|nhi)\b|नहीं|मत", re.I)
RESCHEDULE = re.compile(r"reschedul|(another|some other) (day|time|date)|change the (time|day)|dusre din|"
                        r"baad (mein|me) (aana|aao)|रीशेड्यूल|दूसरे दिन|"
                        r"(parso|next week|परसों)\s+(ko\s+)?(aana|aao|aaiye|aa\s?j|आना|आइए)|"
                        r"come (on\s+)?(day after|next week)", re.I)
UNCERTAIN = re.compile(r"maybe|not sure|perhaps|i think|sometime|whenever|any ?time|shayad|"
                       r"pata nahi|dekhte|kabhi bhi|शायद|पता नहीं", re.I)
# (?!...) instead of \b: \b does not work after Hindi vowel signs
YES = re.compile(r"^\s*(yes|yeah|ok(ay)?|sure|haan?|ha ji|ji|theek|thik|done|book|हाँ|हां|जी|ठीक)"
                 r"(?![\w\u0900-\u097F])|works|that'?s fine", re.I)
SAME_SLOT = re.compile(r"\bsame\b|\bwahi\b|as booked|as planned|वही", re.I)
HINDI = re.compile(r"[\u0900-\u097F]|\b(haan|nahi|nhi|kal|parso|mein|hai|ghar|karo|karna|baje|"
                   r"subah|shaam|dopahar|ke paas|kitna|shayad|chahiye)\b", re.I)

SLOT_WORDS = [  # order matters: more specific phrases first
    ("11-13", r"late morning|before lunch|lunch se pehle|dopahar se pehle"),
    ("14-16", r"after\s*lunch|afternoon|lunch ke baad|dopahar|दोपहर"),
    ("16-18", r"evening|shaam|शाम"),
    ("09-11", r"morning|subah|सुबह"),
]
HOUR_TO_SLOT = {9: "09-11", 10: "09-11", 11: "11-13", 12: "11-13", 1: "14-16", 2: "14-16",
                3: "14-16", 4: "16-18", 5: "16-18", 13: "14-16", 14: "14-16", 15: "14-16",
                16: "16-18", 17: "16-18"}


def is_urgent(text: str) -> bool:
    return bool(URGENT.search(NEGATED_URGENT.sub(" ", text)))


def is_do_not_call(text: str) -> bool:
    return bool(DO_NOT_CALL.search(text))


def is_question(text: str) -> bool:
    return bool(QUESTION.search(text))


def language_of(text: str) -> str:
    return "hi" if HINDI.search(text) else "en"


def is_yes(text: str) -> bool:
    text = re.sub(r"no problem|koi (baat|problem) nahi", " ", text, flags=re.I)
    return bool(YES.search(text)) and not NO.search(text)


def find_slot(text: str) -> str | None:
    # Ignore the part the customer is ruling out: "shaam ko nahi, subah aana"
    text = ",".join(part for part in re.split(r"[,;.]|\bbut\b|\blekin\b|लेकिन", text)
                    if not NO.search(part))
    # A range such as "2 to 4 PM" or "2 se 4 baje" is named by its start
    match = re.search(r"\b(\d{1,2})(?::\d\d)?\s*(?:am|pm|baje)?\s*(?:to|se|-|–)\s*\d{1,2}\b", text, re.I)
    match = match or re.search(r"\b(\d{1,2})(?::\d\d)?\s*(?:am\b|a\.m|pm\b|p\.m|baje|बजे|o'?clock)",
                               text, re.I)
    if match and int(match.group(1)) in HOUR_TO_SLOT:
        return HOUR_TO_SLOT[int(match.group(1))]
    for slot, pattern in SLOT_WORDS:
        if re.search(pattern, text, re.I):
            return slot
    return None


def find_day(text: str) -> str | None:
    if re.search(r"day after tomorrow|parso|परसों", text, re.I):
        return "day_after"
    if re.search(r"next week|monday|tuesday|wednesday|thursday|friday|saturday|sunday|agle hafte", text, re.I):
        return "later"
    if re.search(r"tomorrow|\bkal\b|कल", text, re.I):
        return "tomorrow"
    return None


def parse(text: str, field: str, current_slot: str | None = None) -> TurnAnalysis:
    """Offline stand-in for the LLM. `field` is what we just asked for."""
    result = TurnAnalysis(intent="answer", language=language_of(text), urgent=is_urgent(text),
                          slot=find_slot(text), day=find_day(text),
                          uncertain=bool(UNCERTAIN.search(text)))
    if is_do_not_call(text):
        result.intent = "do_not_call"
    elif NOT_AVAILABLE.search(text):
        result.intent = "not_available"
    elif CANCEL.search(text) and not NEGATED_CANCEL.search(text) and not PRICE.search(text):
        result.intent = "cancel"
    elif is_question(text) and not (result.slot and TIME_REQUEST.search(text) and not PRICE.search(text)):
        result.intent = "question"
    elif RESCHEDULE.search(text):
        result.intent = "reschedule"
    elif SAME_SLOT.search(text) and current_slot:
        result.slot = current_slot
    elif field == "slot" and is_yes(text):
        result.intent = "confirm"
    elif field == "slot" and not result.slot and not result.uncertain:
        result.intent = "unclear"

    if result.intent in ("answer", "reschedule"):
        if len(text.strip()) < 3:
            result.intent = "unclear"
        elif field == "problem":
            result.problem = text.strip()
        elif field == "landmark":
            result.landmark = text.strip()
    return result
