"""Every line the agent speaks, in English and Hindi. Fixed text, never LLM-written."""

MENU = ("Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule.\n"
        "कल की विज़िट कन्फर्म करने के लिए 1, कैंसल के लिए 2, समय बदलने के लिए 3 दबाएँ।")
WAITLIST_MENU = ("A technician is free tomorrow, {slot}. Press 1 to take this slot, 2 to decline.\n"
                 "कल {slot} का समय खाली है। लेने के लिए 1, मना करने के लिए 2 दबाएँ।")

TEXT = {
    "greeting": {"en": "Hello {name}, this is the repair service calling about your {appliance}."},
    "invalid_key": {"en": "Sorry, that is not a valid option. / यह विकल्प सही नहीं है।"},
    "ack_confirm": {"en": "Thank you. I need a few quick details. / धन्यवाद, कुछ छोटी जानकारी चाहिए।"},
    "ack_cancel": {"en": "Your visit for tomorrow is cancelled. / आपकी कल की विज़िट कैंसल कर दी गई है।"},
    "ack_reschedule": {"en": "Sure, let us find another time. / ठीक है, नया समय तय करते हैं।"},
    "ack_decline": {"en": "No problem, thank you. / कोई बात नहीं, धन्यवाद।"},
    "ask_problem": {"en": "What problem are you facing with the appliance?",
                    "hi": "आपके उपकरण में क्या समस्या है?"},
    "ask_landmark": {"en": "Please tell me a landmark near your address.",
                     "hi": "अपने पते के पास की कोई पहचान (लैंडमार्क) बताइए।"},
    "ask_slot": {"en": "Which time suits you? Free slots: {slots}.",
                 "hi": "आपको कौन सा समय ठीक रहेगा? खाली समय: {slots}."},
    "ask_change": {"en": "No problem. Should I move the visit to another time, or cancel it?",
                   "hi": "कोई बात नहीं। विज़िट का समय बदलें या कैंसल करें?"},
    "slot_full": {"en": "Sorry, {slot} is already full. Free slots: {slots}. Which one should I book?",
                  "hi": "माफ़ कीजिए, {slot} पहले से भरा है। खाली समय: {slots}. कौन सा बुक करूँ?"},
    "suggest_slot": {"en": "Shall I book {slot}? Say yes, or tell me another time.",
                     "hi": "क्या मैं {slot} बुक कर दूँ? हाँ कहें या दूसरा समय बताएँ।"},
    "repeat": {"en": "Sorry, I did not get that. {question}",
               "hi": "माफ़ कीजिए, मैं समझ नहीं पाया। {question}"},
    "unknown_answer": {"en": "I do not have that information. I will ask our team to call you about it.",
                       "hi": "मेरे पास यह जानकारी नहीं है। हमारी टीम आपको इसके बारे में फोन करेगी।"},
    "urgent": {"en": "Please switch the appliance off, unplug it and do not use it. "
                     "A person from our team will call you right away.",
               "hi": "कृपया उपकरण बंद करें, प्लग निकालें और इस्तेमाल न करें। हमारी टीम तुरंत फोन करेगी।"},
    "do_not_call": {"en": "Understood. We will not call you again.",
                    "hi": "ठीक है, हम आपको दोबारा कॉल नहीं करेंगे।"},
    "to_human": {"en": "Our team member will get in touch with you.",
                 "hi": "हमारी टीम का सदस्य आपसे संपर्क करेगा।"},
    "booked": {"en": "Done. Your visit is booked on {date}, {slot}, with technician {technician}.",
               "hi": "आपकी विज़िट {date}, {slot} पर बुक हो गई है। टेक्नीशियन: {technician}."},
}


def t(key: str, lang: str = "en", **values) -> str:
    template = TEXT[key].get(lang) or TEXT[key]["en"]
    return template.format(**values)
