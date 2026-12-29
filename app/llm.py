"""All model calls go through LangChain: prompt | model.with_structured_output(schema)."""
import json
import logging
from functools import lru_cache

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.rate_limiters import InMemoryRateLimiter

from . import config, rules
from .models import TurnAnalysis

log = logging.getLogger(__name__)

SYSTEM = """You read one reply from a phone call with a home-appliance repair customer.
The reply can be English, Hindi (Devanagari) or Hinglish. Fill the JSON fields.
- Time slots: 09-11, 11-13, 14-16, 16-18. "after lunch" or "dopahar" means 14-16, "shaam" means 16-18.
- "same time" means the currently booked slot.
- "kal" means tomorrow and "parso" means day_after.
- Set slot only if the customer referred to a time. Never invent a value.
- A request for a time ("Can you come at 4 pm?") is intent=answer with slot, not a question.
- Use intent=reschedule when the customer asks for the visit on another day.
- Use intent=cancel only when they want this visit cancelled, not when they ask about charges.
- Set uncertain=true for vague or hesitant replies such as "maybe" or "shayad".
- Write `problem` in simple English. Keep `landmark` as the customer said it.

Examples:
{examples}"""


@lru_cache(maxsize=1)
def get_model():
    """Return the chat model, or None in offline mode."""
    if config.LLM_PROVIDER == "offline":
        return None
    from langchain.chat_models import init_chat_model

    options = {"max_retries": 2, "timeout": 30,
               "rate_limiter": InMemoryRateLimiter(requests_per_second=config.LLM_RPM / 60,
                                                   max_bucket_size=5)}
    if config.LLM_PROVIDER == "groq":
        options["temperature"] = 0
    return init_chat_model(config.LLM_MODEL, model_provider=config.LLM_PROVIDER, **options)


@lru_cache(maxsize=1)
def few_shot_examples() -> str:
    """Reuse the fine-tuning samples as few-shot examples in the prompt."""
    lines = []
    with open(config.ROOT / "data" / "training_samples.jsonl", encoding="utf-8") as handle:
        for line in handle:
            _, user, assistant = json.loads(line)["messages"]
            lines.append(f"Reply: {user['content']}\nJSON: {assistant['content']}")
    return "\n".join(lines)


def analyze(text: str, field: str, question: str, current_slot: str | None) -> TurnAnalysis:
    """Turn one customer reply into structured data."""
    model = get_model()
    if model is None:
        result = rules.parse(text, field, current_slot)
    else:
        prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM),
            ("human", "Currently booked slot: {current_slot}\nWe asked: {question}\n"
                      "Customer replied: {text}"),
        ])
        chain = prompt | model.with_structured_output(TurnAnalysis)
        try:
            result = chain.invoke({"examples": few_shot_examples(), "current_slot": current_slot,
                                   "question": question, "text": text},
                                  config={"run_name": "understand_reply"})
            if result is None:
                raise ValueError("model returned no structured output")
        except Exception as error:
            if not config.LLM_FALLBACK:
                raise
            log.warning("LLM call failed, using keyword rules: %s", error)
            result = rules.parse(text, field, current_slot)

    # Safety rules always win over the model.
    if rules.is_urgent(text):
        result.urgent = True
    if rules.is_do_not_call(text):
        result.intent = "do_not_call"
    return result
