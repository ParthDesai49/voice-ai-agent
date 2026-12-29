"""RAG over the FAQ: retrieve the best entries, then answer only from them.

If the answer is not in the FAQ we return None and the caller hands off to a human.
"""
import logging
import re
from functools import lru_cache

from langchain_core.prompts import ChatPromptTemplate
from rank_bm25 import BM25Okapi

from . import config, llm
from .models import FaqAnswer

log = logging.getLogger(__name__)

PROMPT = ChatPromptTemplate.from_messages([
    ("system", "You answer a repair customer's question using ONLY the FAQ entries below.\n"
               "Set found=true only if an entry directly answers what was asked. A visit charge or "
               "a general service price does NOT answer what a repair will cost.\n"
               "If not found, set found=false and leave answer empty. Never guess a price.\n"
               "Answer in one or two short sentences, in the customer's language ({language}).\n\n"
               "{context}"),
    ("human", "{question}"),
])


@lru_cache(maxsize=1)
def load_faq() -> list[dict]:
    text = (config.ROOT / "data" / "faq.md").read_text(encoding="utf-8")
    entries = []
    for block in text.split("\n## ")[1:]:
        header, *lines = block.strip().split("\n")
        entry_id, title = [part.strip() for part in header.split("|")]
        triggers = [t.strip().lower() for line in lines if line.startswith("Ask:")
                    for t in line[4:].split(",")]
        answer = " ".join(line for line in lines if not line.startswith("Ask:")).strip()
        entries.append({"id": entry_id, "title": title, "answer": answer, "triggers": triggers})
    return entries


def tokens(text: str) -> list[str]:
    return re.findall(r"[\w\u0900-\u097F]+", text.lower())


def document(entry: dict) -> str:
    return f"{entry['title']}. {entry['answer']} {' '.join(entry['triggers'])}"


@lru_cache(maxsize=1)
def bm25_index():
    return BM25Okapi([tokens(document(entry)) for entry in load_faq()])


@lru_cache(maxsize=1)
def vector_store():
    from langchain_core.vectorstores import InMemoryVectorStore
    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    store = InMemoryVectorStore(GoogleGenerativeAIEmbeddings(model=config.EMBEDDING_MODEL))
    store.add_texts([document(e) for e in load_faq()],
                    metadatas=[{"id": e["id"]} for e in load_faq()])
    return store


def retrieve(question: str, k: int = 3) -> list[dict]:
    entries = load_faq()
    if config.RETRIEVER == "embeddings":
        try:
            found = [d.metadata["id"] for d in vector_store().similarity_search(question, k=k)]
            return [e for i in found for e in entries if e["id"] == i]
        except Exception as error:
            log.warning("Embedding search failed, using BM25: %s", error)
    scores = bm25_index().get_scores(tokens(question))
    ranked = sorted(zip(scores, range(len(entries))), reverse=True)[:k]
    return [entries[i] for score, i in ranked if score > 0]


def grounded(result: FaqAnswer, docs: list[dict]) -> bool:
    """Reject answers that cite unknown entries or mention numbers not in the FAQ."""
    used = [d for d in docs if d["id"] in result.source_ids]
    if not result.found or not result.answer or not used:
        return False
    allowed = set(re.findall(r"\d+", " ".join(d["answer"] for d in used).replace(",", "")))
    return set(re.findall(r"\d+", result.answer.replace(",", ""))) <= allowed


def answer_question(question: str, language: str = "en") -> tuple[str | None, list[str]]:
    """Return (answer, source ids). answer is None when we do not know."""
    docs = retrieve(question)
    if not docs:
        return None, []

    model = llm.get_model()
    if model is not None:
        context = "\n".join(f"[{d['id']}] {d['title']}: {d['answer']}" for d in docs)
        try:
            result = (PROMPT | model.with_structured_output(FaqAnswer)).invoke(
                {"context": context, "question": question, "language": language},
                config={"run_name": "faq_answer"})
            if result is not None and grounded(result, docs):
                return result.answer, result.source_ids
            return None, []
        except Exception as error:
            if not config.LLM_FALLBACK:
                raise
            log.warning("LLM call failed, using keyword match: %s", error)

    for doc in docs:  # offline: answer only on an explicit trigger phrase
        if any(trigger in question.lower() for trigger in doc["triggers"]):
            return doc["answer"], [doc["id"]]
    return None, []
