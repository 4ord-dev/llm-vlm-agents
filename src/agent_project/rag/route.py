"""Pick the next graph step from the evidence already in hand."""

from agent_project.consts import RAG_MAX_SEARCHES, RAG_MIN_CONTENT_WORDS
from agent_project.rag.words import content_words, missing_words, words_covered

ROUTE_ASK = "ask"
ROUTE_RETRIEVE = "retrieve"
ROUTE_DRAFT = "draft"
ROUTE_REWRITE = "rewrite"
ROUTE_READ_SOURCE = "read_source"
ROUTE_ABSTAIN = "abstain"

_ASK_TEXT = "Which device or limit should I check?"


def is_ambiguous(question: str) -> bool:
    """A short or pronoun-only question does not name the evidence to fetch."""
    return len(content_words(question)) < RAG_MIN_CONTENT_WORDS


def ask_text() -> str:
    return _ASK_TEXT


def rewritten_query(question: str) -> str:
    return " ".join(content_words(question))


def choose_route(state: dict, read_source) -> str:
    """Route from retrieved text. This is not a fixed retrieve-then-answer edge."""
    words = content_words(state["question"])
    retrieved = "\n".join(str(hit["text"]) for hit in state["hits"])
    if words_covered(words, retrieved):
        return ROUTE_DRAFT
    compact = rewritten_query(state["question"])
    can_rewrite = (
        state["searches"] < RAG_MAX_SEARCHES
        and not state["rewritten"]
        and compact.casefold() != str(state["query"]).casefold()
    )
    if can_rewrite:
        return ROUTE_REWRITE
    if not state["tool_used"] and _fuller_source(state, words, read_source):
        return ROUTE_READ_SOURCE
    return ROUTE_ABSTAIN


def _fuller_source(state: dict, words: list[str], read_source) -> bool:
    retrieved = "\n".join(str(hit["text"]) for hit in state["hits"])
    if words_covered(words, retrieved):
        return False
    for hit in state["hits"]:
        source = str(hit["source"])
        full = read_source(source)
        if (
            full
            and words_covered(words, full)
            and not words_covered(words, str(hit["text"]))
        ):
            return True
    return False


def abstain_text(question: str, hits: list[dict]) -> str:
    """Name the question words that never appeared in a retrieved fragment."""
    retrieved = "\n".join(str(hit["text"]) for hit in hits)
    missing = missing_words(content_words(question), retrieved)
    if not missing:
        return "I do not have evidence that answers this. The corpus does not say."
    listed = ", ".join(missing)
    return f"I do not have evidence for this. Missing from the corpus: {listed}."
