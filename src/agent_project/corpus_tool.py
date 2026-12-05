"""ask_corpus: the evidence graph from `rag/` as an agent tool."""

from functools import cache
from pathlib import Path

from agent_project.consts import (
    CORPUS_UNAVAILABLE_MESSAGE,
    CORPUS_VIRTUAL_ROOT,
    STATUS_NOT_FOUND,
    STATUS_OK,
)
from agent_project.rag.graph import run_evidence
from agent_project.rag.index import (
    EvidenceIndex,
    HashEmbedder,
    build_index,
    default_corpus_dir,
)
from agent_project.results import ToolObservation, observation

_DECISION_ANSWER = "answer"


@cache
def shared_index() -> EvidenceIndex:
    """Build the index once. FastEmbed if it loads, else the offline hash index."""
    try:
        from agent_project.rag.run import load_fast_index

        return load_fast_index()
    except Exception:
        return build_index(default_corpus_dir(), HashEmbedder(), "hash")


def corpus_host(virtual: str) -> Path | None:
    """Host file behind a `/corpus/name.md` citation, or None."""
    prefix = CORPUS_VIRTUAL_ROOT + "/"
    if not virtual.startswith(prefix):
        return None
    root = default_corpus_dir().resolve()
    host = (root / virtual[len(prefix) :]).resolve()
    if not host.is_relative_to(root) or not host.is_file():
        return None
    return host


def ask_corpus(question: str, index: EvidenceIndex | None = None) -> ToolObservation:
    """Answer from retrieved fragments. Sources are cited only when retrieved."""
    try:
        state = run_evidence(question, index or shared_index())
    except Exception:
        return observation(STATUS_NOT_FOUND, CORPUS_UNAVAILABLE_MESSAGE)
    answered = state["decision"] == _DECISION_ANSWER
    return observation(
        STATUS_OK if answered else STATUS_NOT_FOUND,
        state["answer"],
        sources=tuple(state["citations"]) if answered else (),
        decision=state["decision"],
        citations=list(state["citations"]) if answered else [],
    )
