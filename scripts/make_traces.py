"""Create one successful and one failed LangSmith trace and print public links.

Needs in .env: LANGSMITH_TRACING=true, LANGSMITH_API_KEY, and a real LLM_PROVIDER with its key.
    python -m scripts.make_traces          (resets the database)
"""
import os
import sys

from langsmith import Client, uuid7

from app import config, llm, runner
from app.db import seed
from app.scenarios import TEST_CASES
from app.state import NO_ANSWER

client = Client()


def traced_call(case_number: int, label: str) -> str:
    case = TEST_CASES[case_number]
    queue = list(case["replies"])
    run_id = uuid7()
    try:
        runner.run_call(case["visit_id"], lambda: queue.pop(0) if queue else NO_ANSWER,
                        langsmith_extra={"run_id": run_id, "client": client, "tags": [label],
                                         "name": f"repair_call ({label})"})
        print(f"{label}: call finished")
    except Exception as error:
        print(f"{label}: call failed as expected: {type(error).__name__}")
    client.flush()
    return client.share_run(run_id)


def main() -> None:
    if config.LLM_PROVIDER == "offline" or not os.getenv("LANGSMITH_API_KEY"):
        sys.exit("Set LLM_PROVIDER (google_genai or groq), its API key and LANGSMITH_API_KEY in .env")
    os.environ["LANGSMITH_TRACING"] = "true"
    config.LLM_FALLBACK = False  # a trace must show the real model result, not the backup rules

    seed.reset()
    success = traced_call(7, "success")

    seed.reset()
    config.LLM_MODEL = "model-that-does-not-exist"  # deliberate fault
    llm.get_model.cache_clear()
    failure = traced_call(7, "failure")

    print(f"\nSuccessful trace: {success}\nFailed trace:     {failure}")


if __name__ == "__main__":
    main()
