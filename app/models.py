"""The JSON formats the LLM must return (LangChain structured output)."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Slot = Literal["09-11", "11-13", "14-16", "16-18"]


class TurnAnalysis(BaseModel):
    """What one customer reply (Hindi, English or mixed) means."""

    intent: Literal["answer", "confirm", "cancel", "reschedule", "not_available",
                    "question", "do_not_call", "unclear"] = Field(
        description="Main purpose of the reply")
    problem: Optional[str] = Field(None, description="Appliance problem, short, in English")
    landmark: Optional[str] = Field(None, description="Address landmark")
    slot: Optional[Slot] = Field(None, description="Preferred time slot, only if a time was mentioned")
    day: Optional[Literal["tomorrow", "day_after", "later"]] = None
    urgent: bool = Field(False, description="Safety risk: burning smell, smoke, sparks, shock, gas leak")
    uncertain: bool = Field(False, description="Customer is hesitant or vague about the time")
    language: Literal["en", "hi"] = "en"


class FaqAnswer(BaseModel):
    """A RAG answer that must come from the retrieved FAQ entries."""

    found: bool = Field(description="True only if the context directly answers the question")
    answer: str = Field("", description="Short spoken answer, empty if not found")
    source_ids: list[str] = Field(default_factory=list, description="Ids of the entries used")
