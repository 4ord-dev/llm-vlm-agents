"""Evidence graph. The next step depends on what retrieval just returned."""

from typing import Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from agent_project.consts import RAG_PLAN_FRAGMENT_CHARS
from agent_project.rag.citations import compose_answer, verify_citations
from agent_project.rag.decision import (
    ACTION_ANSWER,
    ACTION_ASK,
    ACTION_READ_SOURCE,
    ACTION_SEARCH_AGAIN,
)
from agent_project.rag.index import EvidenceIndex
from agent_project.rag.route import (
    ROUTE_ABSTAIN,
    ROUTE_ASK,
    ROUTE_RETRIEVE,
    abstain_text,
    ask_text,
    choose_route,
    is_ambiguous,
    rewritten_query,
)

_DECISION_ANSWER = "answer"
_DECISION_ABSTAIN = "abstain"
_DECISION_ASK = "ask"
_CITE_MISS = "The draft cited a source that was not retrieved."


class EvidenceState(TypedDict):
    """One question moving through retrieve, grade, and a terminal step."""

    question: str
    query: str
    hits: list[dict[str, Any]]
    first_hits: list[dict[str, Any]]
    searches: int
    rewritten: bool
    tool_used: bool
    route: str
    decision: str
    answer: str
    citations: list[str]
    missing: str
    trace: list[str]
    queries: list[str]
    history: list[dict[str, Any]]
    source: str


def initial_state(question: str) -> EvidenceState:
    return {
        "question": question,
        "query": question,
        "hits": [],
        "first_hits": [],
        "searches": 0,
        "rewritten": False,
        "tool_used": False,
        "route": "",
        "decision": "",
        "answer": "",
        "citations": [],
        "missing": "",
        "trace": [],
        "queries": [],
        "history": [],
        "source": "",
    }


def _history_entry(query: str, hits: list[dict[str, Any]]) -> dict[str, Any]:
    """What one search returned, short enough to show the planner."""
    return {
        "query": query,
        "sources": [str(hit["source"]) for hit in hits],
        "fragments": [
            f"[{hit['source']} / {hit['heading']}] "
            f"{' '.join(str(hit['text']).split())[:RAG_PLAN_FRAGMENT_CHARS]}"
            for hit in hits
        ],
    }


_PLAN_ROUTES = {
    ACTION_ANSWER: "draft",
    ACTION_SEARCH_AGAIN: ROUTE_RETRIEVE,
    ACTION_READ_SOURCE: "read_source",
    ACTION_ASK: ROUTE_ASK,
}


def build_graph(index: EvidenceIndex, compose=compose_answer, planner=None):
    """Compile the evidence graph. A checkpointer keeps the run state.

    With `planner` (a function from state to a NextStep) the model picks every
    step after a search; without it the keyword rules in `route.py` do.
    """

    def classify(state: EvidenceState) -> dict[str, Any]:
        if planner is None and is_ambiguous(state["question"]):
            route = ROUTE_ASK
        else:
            route = ROUTE_RETRIEVE
        return {"route": route, "trace": state["trace"] + [f"classify:{route}"]}

    def retrieve(state: EvidenceState) -> dict[str, Any]:
        hits = [hit.as_dict() for hit in index.search(state["query"])]
        update: dict[str, Any] = {
            "hits": hits,
            "searches": state["searches"] + 1,
            "queries": state["queries"] + [state["query"]],
            "history": state["history"] + [_history_entry(state["query"], hits)],
            "trace": state["trace"] + [f"retrieve:{state['query']}"],
        }
        if state["searches"] == 0:
            update["first_hits"] = hits
        return update

    def grade(state: EvidenceState) -> dict[str, Any]:
        if planner is not None:
            return plan(state)
        route = choose_route(state, index.read_source)
        return {"route": route, "trace": state["trace"] + [f"grade:{route}"]}

    def plan(state: EvidenceState) -> dict[str, Any]:
        step = planner(state)
        update: dict[str, Any] = {
            "route": _PLAN_ROUTES.get(step.action, ROUTE_ABSTAIN),
            "missing": step.missing or "",
            "trace": state["trace"] + [f"plan:{step.action}"],
        }
        if step.action == ACTION_SEARCH_AGAIN:
            update["query"] = str(step.query).strip()
        if step.action == ACTION_READ_SOURCE:
            update["source"] = str(step.source)
        return update

    def rewrite(state: EvidenceState) -> dict[str, Any]:
        query = rewritten_query(state["question"])
        return {
            "query": query,
            "rewritten": True,
            "trace": state["trace"] + [f"rewrite:{query}"],
        }

    def read_source(state: EvidenceState) -> dict[str, Any]:
        source = state["source"] or _source_to_read(state, index)
        text = index.read_source(source)
        hit = {
            "source": source,
            "heading": source,
            "text": text,
            "chunk_id": f"{source}#full",
            "score": 0.0,
        }
        return {
            "hits": [hit],
            "history": state["history"] + [_history_entry(f"read {source}", [hit])],
            "tool_used": True,
            "trace": state["trace"] + [f"read_source:{source}"],
        }

    def draft(state: EvidenceState) -> dict[str, Any]:
        answer = compose(state["question"], state["hits"])
        return {"answer": answer, "trace": state["trace"] + ["draft"]}

    def verify(state: EvidenceState) -> dict[str, Any]:
        allowed = {str(hit["source"]) for hit in state["hits"]}
        ok, cited = verify_citations(state["answer"], allowed)
        if ok:
            return {
                "decision": _DECISION_ANSWER,
                "citations": cited,
                "route": _DECISION_ANSWER,
                "trace": state["trace"] + ["verify:ok"],
            }
        return {
            "decision": _DECISION_ABSTAIN,
            "citations": [],
            "missing": _CITE_MISS,
            "route": ROUTE_ABSTAIN,
            "trace": state["trace"] + ["verify:reject"],
        }

    def ask(state: EvidenceState) -> dict[str, Any]:
        return {
            "decision": _DECISION_ASK,
            "answer": state["missing"] or ask_text(),
            "citations": [],
            "trace": state["trace"] + ["ask"],
        }

    def abstain(state: EvidenceState) -> dict[str, Any]:
        if state["missing"]:
            text = state["missing"]
        else:
            text = abstain_text(state["question"], state["hits"])
        return {
            "decision": _DECISION_ABSTAIN,
            "answer": text,
            "citations": [],
            "missing": text,
            "trace": state["trace"] + ["abstain"],
        }

    def after_classify(state: EvidenceState) -> str:
        return state["route"]

    def after_grade(state: EvidenceState) -> str:
        return state["route"]

    def after_verify(state: EvidenceState) -> str:
        if state["decision"] == _DECISION_ANSWER:
            return "end"
        return ROUTE_ABSTAIN

    builder = StateGraph(EvidenceState)
    builder.add_node("classify", classify)
    builder.add_node("retrieve", retrieve)
    builder.add_node("grade", grade)
    builder.add_node("rewrite", rewrite)
    builder.add_node("read_source", read_source)
    builder.add_node("draft", draft)
    builder.add_node("verify", verify)
    builder.add_node("ask", ask)
    builder.add_node("abstain", abstain)
    builder.add_edge(START, "classify")
    builder.add_conditional_edges(
        "classify",
        after_classify,
        {"ask": "ask", "retrieve": "retrieve"},
    )
    builder.add_edge("retrieve", "grade")
    builder.add_conditional_edges(
        "grade",
        after_grade,
        {
            "draft": "draft",
            "rewrite": "rewrite",
            "read_source": "read_source",
            "abstain": "abstain",
            "retrieve": "retrieve",
            "ask": "ask",
        },
    )
    builder.add_edge("rewrite", "retrieve")
    builder.add_edge("read_source", "grade")
    builder.add_edge("draft", "verify")
    builder.add_conditional_edges(
        "verify",
        after_verify,
        {"end": END, "abstain": "abstain"},
    )
    builder.add_edge("ask", END)
    builder.add_edge("abstain", END)
    return builder.compile(checkpointer=InMemorySaver())


def _source_to_read(state: EvidenceState, index: EvidenceIndex) -> str:
    from agent_project.rag.words import content_words, words_covered

    words = content_words(state["question"])
    for hit in state["hits"]:
        source = str(hit["source"])
        full = index.read_source(source)
        if words_covered(words, full) and not words_covered(words, str(hit["text"])):
            return source
    if state["hits"]:
        return str(state["hits"][0]["source"])
    return ""


def run_evidence(
    question: str,
    index: EvidenceIndex,
    *,
    thread_id: str = "desk",
    compose=compose_answer,
    planner=None,
) -> EvidenceState:
    """Run one question. The checkpointer stores the final state on thread_id."""
    graph = build_graph(index, compose, planner)
    return graph.invoke(
        initial_state(question),
        {"configurable": {"thread_id": thread_id}},
    )
