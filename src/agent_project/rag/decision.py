"""The model's typed next step and the deterministic checks Python puts on it."""

import json
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from agent_project.consts import (
    RAG_MAX_QUERY_CHARS,
    RAG_MAX_REASON_CHARS,
    RAG_MAX_SEARCHES,
)

ACTION_ANSWER = "answer"
ACTION_SEARCH_AGAIN = "search_again"
ACTION_READ_SOURCE = "read_source"
ACTION_ASK = "ask"
ACTION_ABSTAIN = "abstain"
TOOL_NAME = "next_step"


class NextStep(BaseModel):
    """Choose the next step of the evidence search. Call this function once."""

    action: Literal["answer", "search_again", "read_source", "ask", "abstain"] = Field(
        description=(
            "answer: the fragments already state the facts. "
            "search_again: search once more with a better query. "
            "read_source: read one whole retrieved file. "
            "ask: the question is too vague to search. "
            "abstain: the corpus does not contain the answer."
        )
    )
    query: str | None = Field(
        default=None,
        max_length=RAG_MAX_QUERY_CHARS,
        description="Only for search_again: a new query in the document's wording.",
    )
    source: str | None = Field(
        default=None,
        description="Only for read_source: a file name already retrieved.",
    )
    reason: str = Field(
        max_length=RAG_MAX_REASON_CHARS,
        description="One short sentence: why this step.",
    )
    missing: str | None = Field(
        default=None,
        description=(
            "For abstain: what the corpus lacks. "
            "For ask: the clarifying question for the owner."
        ),
    )


def parse_next_step(result: dict[str, Any]) -> NextStep:
    """Validate the model's function call. Raises ValueError with a repair hint."""
    calls = result.get("tool_calls") or []
    if not calls:
        raise ValueError(f"Call the function {TOOL_NAME} with your decision.")
    call = calls[0]
    if call.get("name") != TOOL_NAME:
        raise ValueError(f"Only the function {TOOL_NAME} is available.")
    try:
        return NextStep.model_validate_json(call.get("arguments") or "{}")
    except (ValidationError, json.JSONDecodeError) as error:
        raise ValueError(f"Invalid {TOOL_NAME} arguments: {error}") from error


def guard_error(step: NextStep, state: dict[str, Any]) -> str | None:
    """Why Python refuses this step, or None. The model cannot override it."""
    if step.action == ACTION_SEARCH_AGAIN:
        if state["searches"] >= RAG_MAX_SEARCHES:
            return "No searches are left; answer, ask or abstain."
        query = (step.query or "").strip()
        if not query:
            return "search_again needs a query."
        if query.casefold() in {item.casefold() for item in state["queries"]}:
            return "That query was already used; write a different one."
    if step.action == ACTION_READ_SOURCE:
        retrieved = {
            str(name) for entry in state["history"] for name in entry["sources"]
        }
        if step.source not in retrieved:
            return "read_source needs a file name that a search returned."
        if state["tool_used"]:
            return "A source was already read; answer, ask or abstain."
    if step.action == ACTION_ANSWER and not state["hits"]:
        return "There are no fragments to answer from."
    return None
