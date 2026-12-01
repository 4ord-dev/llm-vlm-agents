"""Retrieval, citations, and graph routes. Answer text is not the retriever."""

from agent_project.rag.citations import cited_sources, verify_citations
from agent_project.rag.graph import build_graph, run_evidence
from agent_project.rag.index import HashEmbedder, Hit, build_index, default_corpus_dir
from agent_project.rag.route import ROUTE_ABSTAIN, ROUTE_READ_SOURCE, ROUTE_REWRITE

_MANUAL = "The printer manual is on the shelf in the studio."


class ScriptedIndex:
    """Fixed search rounds so a route can be tested without a model."""

    def __init__(self, rounds: list[list[Hit]], sources: dict[str, str]) -> None:
        self._rounds = list(rounds)
        self._sources = sources

    def search(self, query: str, limit: int = 3) -> list[Hit]:
        del query, limit
        return self._rounds.pop(0)

    def read_source(self, source: str) -> str:
        return self._sources.get(source, "")


def _hit(source: str, text: str) -> Hit:
    return Hit(source, source, text, f"{source}#0", 1.0)


def test_hash_index_retrieves_northglass_source() -> None:
    index = build_index(default_corpus_dir(), HashEmbedder(), "hash")
    hits = index.search("Northglass camera operating temperature")
    assert hits
    assert hits[0].source == "equipment.md"


def test_citations_reject_a_source_that_was_not_retrieved() -> None:
    assert cited_sources("See [equipment.md] and [limits.md].") == [
        "equipment.md",
        "limits.md",
    ]
    ok, cited = verify_citations("Cold limit.\n\n[equipment.md]", {"equipment.md"})
    assert ok
    assert cited == ["equipment.md"]
    rejected, names = verify_citations("Price.\n\n[secret.md]", {"equipment.md"})
    assert not rejected
    assert names == ["secret.md"]
    empty, _none = verify_citations("No mark here.", {"equipment.md"})
    assert not empty


def test_graph_answers_only_with_a_retrieved_citation() -> None:
    index = ScriptedIndex(
        [[_hit("manual.md", _MANUAL)]],
        {"manual.md": _MANUAL},
    )
    result = run_evidence("Where is the printer manual?", index)
    assert result["decision"] == "answer"
    assert result["citations"] == ["manual.md"]
    assert "printer manual" in result["answer"]
    assert "retrieve" in " ".join(result["trace"])


def test_graph_searches_again_when_the_first_hit_misses() -> None:
    index = ScriptedIndex(
        [
            [_hit("other.md", "The lamp schedule is unrelated.")],
            [_hit("manual.md", _MANUAL)],
        ],
        {"other.md": "The lamp schedule is unrelated.", "manual.md": _MANUAL},
    )
    result = run_evidence("Where is the printer manual?", index)
    assert result["decision"] == "answer"
    assert ROUTE_REWRITE in " ".join(result["trace"])
    assert result["searches"] == 2


def test_graph_reads_the_rest_of_a_source_before_answering() -> None:
    fragment = "Printer"
    full = "Printer\nThe printer manual is on the shelf."
    index = ScriptedIndex(
        [[_hit("manual.md", fragment)]],
        {"manual.md": full},
    )
    result = run_evidence("printer manual shelf", index)
    trace = " ".join(result["trace"])
    assert ROUTE_READ_SOURCE in trace
    assert result["decision"] == "answer"
    assert "shelf" in result["answer"]


def test_graph_asks_when_the_question_does_not_name_a_topic() -> None:
    index = ScriptedIndex([], {})
    result = run_evidence("Is it safe?", index)
    assert result["decision"] == "ask"
    assert result["searches"] == 0
    assert "retrieve" not in " ".join(result["trace"])


def test_graph_abstains_when_the_corpus_lacks_the_fact() -> None:
    miss = _hit("other.md", "The lamp schedule is unrelated.")
    index = ScriptedIndex(
        [[miss], [miss]],
        {"other.md": "The lamp schedule is unrelated."},
    )
    result = run_evidence("What is the wifi password for the desk?", index)
    assert result["decision"] == "abstain"
    assert result["citations"] == []
    assert "wifi" in result["answer"]
    assert ROUTE_ABSTAIN in " ".join(result["trace"])


def test_graph_abstains_when_the_draft_cites_an_outside_source() -> None:
    index = ScriptedIndex(
        [[_hit("manual.md", _MANUAL)]],
        {"manual.md": _MANUAL},
    )

    def bad_compose(question: str, hits: list) -> str:
        del question, hits
        return "The price is hidden.\n\n[secret.md]"

    graph = build_graph(index, bad_compose)
    result = graph.invoke(
        {
            "question": "Where is the printer manual?",
            "query": "Where is the printer manual?",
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
        },
        {"configurable": {"thread_id": "bad-cite"}},
    )
    assert result["decision"] == "abstain"
    assert "secret.md" not in result["citations"]
    saved = graph.get_state({"configurable": {"thread_id": "bad-cite"}})
    assert saved.values["decision"] == "abstain"


def test_eval_rows_keep_retrieval_separate_from_the_answer() -> None:
    from agent_project.rag.eval import evaluate, load_questions

    index = build_index(default_corpus_dir(), HashEmbedder(), "hash")
    rows = evaluate(index, load_questions())
    assert len(rows) >= 10
    unanswerable = [row for row in rows if row["expect"] == "abstain"]
    assert len(unanswerable) >= 3
    assert all(row["decision"] == "abstain" for row in unanswerable)
    ask = next(row for row in rows if row["id"] == "ambiguous-safe")
    assert ask["decision"] == "ask"
    northglass = next(row for row in rows if row["id"] == "northglass-operate")
    assert northglass["retrieval_ok"]
    assert northglass["answer_ok"]
    assert "equipment.md" in northglass["citations"]
    both = next(row for row in rows if row["id"] == "both-cold")
    assert both["retrieval_ok"]
    assert not both["answer_ok"]
