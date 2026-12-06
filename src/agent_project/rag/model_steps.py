"""Model calls of the evidence graph: the planner picks the step, the writer answers."""

from typing import Any

import openai

from agent_project.consts import (
    RAG_MAX_SEARCHES,
    RAG_PLAN_BUDGET_SPENT,
    RAG_PLAN_NO_VALID_STEP,
    RAG_REPAIR_RETRIES,
)
from agent_project.llm import ModelClient
from agent_project.rag.citations import cited_sources, verify_citations
from agent_project.rag.decision import (
    ACTION_ABSTAIN,
    TOOL_NAME,
    NextStep,
    guard_error,
    parse_next_step,
)
from agent_project.rag.words import content_words, covered_count

PLANNER_PROMPT = (
    "You steer a small evidence search over a fixed set of reference files. "
    "You see the question, the searches done so far with the fragments they "
    "returned, and how many searches are left. Choose exactly one next step by "
    f"calling the function {TOOL_NAME}. Use answer only when the fragments "
    "already state the facts the question needs. Use search_again with a query "
    "worded the way a reference document would say it (not a copy of the "
    "question). Use read_source when a fragment looks cut off. Use ask when it "
    "is unclear what the question refers to (a vague pronoun, no named thing). "
    "Use abstain only when the question is clear and the corpus does not contain "
    "the answer, and only after you have used the search that is left: if the "
    "fragments do not answer a clear question and a search is left, call "
    "search_again first, worded the way a technical manual would say it, with "
    "other words for the same thing. Never invent facts."
)
WRITER_PROMPT = (
    "Answer the question using ONLY the fragments below. Write one to three "
    "sentences that state the conclusion the question asks for. After every fact "
    "put the file it came from in square brackets with nothing else inside, "
    "for example [equipment.md]. "
    "Cite only the listed files. If the fragments do not answer the question, "
    "say that plainly."
)


class BudgetSpent(Exception):
    """No model calls are left for this question."""


class ModelBudget:
    """Counts the model calls of one question and keeps each raw result."""

    def __init__(self, client: ModelClient, max_calls: int) -> None:
        self._client = client
        self.calls_left = max_calls
        self.results: list[dict[str, Any]] = []

    def complete(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None
    ) -> dict[str, Any]:
        if self.calls_left <= 0:
            raise BudgetSpent
        self.calls_left -= 1
        result = self._client.complete(messages, tools)
        self.results.append(result)
        return result


PLANNER_TOOLS = [
    openai.pydantic_function_tool(
        NextStep, name=TOOL_NAME, description=NextStep.__doc__
    )
]


def _fragment(hit: dict[str, Any]) -> str:
    text = " ".join(str(hit["text"]).split())
    return f"{hit['source']} (section: {hit['heading']}): {text}"


def planner_context(state: dict[str, Any], sources: list[str]) -> str:
    """What the planner sees: files, searches so far, fragments, coverage advice."""
    lines = [
        f"Question: {state['question']}",
        f"Files in the corpus: {', '.join(sources)}",
        "",
    ]
    for number, entry in enumerate(state["history"], start=1):
        lines.append(f"Search {number}: {entry['query']}")
        lines.extend(f"  {fragment}" for fragment in entry["fragments"])
    words = content_words(state["question"])
    retrieved = " ".join(str(hit["text"]) for hit in state["hits"])
    lines.append("")
    lines.append(
        f"Advice (not a decision): {covered_count(words, retrieved)}/{len(words)} "
        "question words appear in the latest fragments."
    )
    lines.append(f"Searches left: {max(RAG_MAX_SEARCHES - state['searches'], 0)}")
    return "\n".join(lines)


def make_planner(budget: ModelBudget, sources: list[str]):
    """A planner for the graph: model proposes, Python guards, one repair retry."""

    def plan(state: dict[str, Any]) -> NextStep:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": PLANNER_PROMPT},
            {"role": "user", "content": planner_context(state, sources)},
        ]
        for _attempt in range(RAG_REPAIR_RETRIES + 1):
            try:
                result = budget.complete(messages, PLANNER_TOOLS)
            except BudgetSpent:
                return _abstain(RAG_PLAN_BUDGET_SPENT)
            step: NextStep | None = None
            try:
                step = parse_next_step(result)
                problem = guard_error(step, state)
            except ValueError as error:
                problem = str(error)
            if problem is None and step is not None:
                return step
            messages.append(
                {
                    "role": "user",
                    "content": f"Rejected: {problem} Call {TOOL_NAME} again.",
                }
            )
        return _abstain(RAG_PLAN_NO_VALID_STEP)

    return plan


def _abstain(reason: str) -> NextStep:
    return NextStep(action=ACTION_ABSTAIN, reason=reason, missing=reason)


def make_writer(budget: ModelBudget):
    """A writer for the graph: the model writes, Python checks every citation."""

    def write(question: str, hits: list[dict[str, Any]]) -> str:
        allowed = sorted({str(hit["source"]) for hit in hits})
        fragments = "\n".join(_fragment(hit) for hit in hits)
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": WRITER_PROMPT},
            {
                "role": "user",
                "content": f"Question: {question}\n\nFragments:\n{fragments}",
            },
        ]
        text = ""
        for _attempt in range(RAG_REPAIR_RETRIES + 1):
            try:
                result = budget.complete(messages, None)
            except BudgetSpent:
                return text
            text = (result.get("text") or "").strip()
            ok, _cited = verify_citations(text, set(allowed))
            if ok:
                return text
            bad = [name for name in cited_sources(text) if name not in allowed]
            hint = (
                f"Cite with the bare file name in brackets, for example "
                f"[{allowed[0]}], and only from: {', '.join(allowed)}."
            )
            if bad:
                hint = f"{', '.join(bad)} is not a valid mark. {hint}"
            messages.append({"role": "assistant", "content": text})
            messages.append({"role": "user", "content": f"{hint} Rewrite the answer."})
        return text

    return write
