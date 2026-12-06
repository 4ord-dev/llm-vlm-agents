"""Run one question through the evidence graph in `model` or `rules` mode."""

from typing import Any

from agent_project.consts import RAG_MIN_MODEL_CALLS
from agent_project.llm import ModelClient
from agent_project.rag.graph import EvidenceState, run_evidence
from agent_project.rag.index import EvidenceIndex
from agent_project.rag.model_steps import ModelBudget, make_planner, make_writer


def run_question(
    question: str,
    index: EvidenceIndex,
    *,
    client: ModelClient | None = None,
    max_calls: int = 0,
    thread_id: str = "desk",
) -> tuple[EvidenceState, list[dict[str, Any]]]:
    """Model mode when there is a client and room for a plan plus an answer.

    Returns the final state and the raw result of every model call made, so the
    caller can count tokens, cost and latency. Rules mode makes no model call.
    """
    if client is None or max_calls < RAG_MIN_MODEL_CALLS:
        return run_evidence(question, index, thread_id=thread_id), []
    budget = ModelBudget(client, max_calls)
    state = run_evidence(
        question,
        index,
        thread_id=thread_id,
        compose=make_writer(budget),
        planner=make_planner(budget, index.sources()),
    )
    return state, budget.results
