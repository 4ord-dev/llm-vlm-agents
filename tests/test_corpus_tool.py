"""ask_corpus tool and ranked search_store."""

import json

import pytest

from agent_project import corpus_tool
from agent_project.agent import run_agent
from agent_project.consts import STATUS_NOT_FOUND, STATUS_OK, TOOL_ASK_CORPUS
from agent_project.llm import MockClient
from agent_project.rag.index import HashEmbedder, build_index, default_corpus_dir
from agent_project.store_tools import search_store
from agent_project.tools import execute_tool

QUESTION = "What is the lowest temperature the Northglass camera may operate at?"


@pytest.fixture
def hash_index(monkeypatch):
    index = build_index(default_corpus_dir(), HashEmbedder(), "hash")
    monkeypatch.setattr(corpus_tool, "shared_index", lambda: index)
    return index


def test_ask_corpus_answers_with_retrieved_citation(hash_index, store) -> None:
    result = execute_tool(store, TOOL_ASK_CORPUS, {"question": QUESTION})
    payload = json.loads(result.text)
    assert result.status == STATUS_OK
    assert payload["citations"]
    assert result.sources == tuple(payload["citations"])
    assert "-5" in payload["message"]


def test_ask_corpus_abstains_without_citations(hash_index, store) -> None:
    result = execute_tool(
        store, TOOL_ASK_CORPUS, {"question": "What is the wifi password?"}
    )
    assert result.status == STATUS_NOT_FOUND
    assert result.sources == ()
    assert json.loads(result.text)["citations"] == []


def test_ask_corpus_failure_is_a_clean_status(monkeypatch, store) -> None:
    def broken():
        raise RuntimeError("no index")

    monkeypatch.setattr(corpus_tool, "shared_index", broken)
    result = execute_tool(store, TOOL_ASK_CORPUS, {"question": QUESTION})
    assert result.status == STATUS_NOT_FOUND


def test_agent_cites_corpus_source_only_when_retrieved(hash_index, store) -> None:
    reply = {"usage": {"cost": 0.0}, "finish_reason": "stop"}
    call = {
        "id": "c1",
        "name": TOOL_ASK_CORPUS,
        "arguments": json.dumps({"question": QUESTION}),
    }
    plan = {
        "id": "p1",
        "name": "next_step",
        "arguments": json.dumps({"action": "answer", "reason": "facts are there"}),
    }
    client = MockClient(
        [
            {**reply, "text": None, "tool_calls": [call]},
            {**reply, "text": None, "tool_calls": [plan]},
            {**reply, "text": "It is -5°C. [equipment.md]", "tool_calls": []},
            {**reply, "text": "-5 C. [equipment.md]", "tool_calls": []},
        ]
    )
    result = run_agent("Camera limit?", client, store)
    assert any(path.startswith("/corpus/") for path in result.cited_paths)
    # The agent step, the planner, the writer and the final answer all count.
    assert result.steps == 4


def test_corpus_host_resolves_only_inside_corpus() -> None:
    assert corpus_tool.corpus_host("/corpus/equipment.md") is not None
    assert corpus_tool.corpus_host("/corpus/../pyproject.toml") is None
    assert corpus_tool.corpus_host("/data/inbox.md") is None


def test_search_ranks_name_hit_before_text_hit(store) -> None:
    data = store.resolve("/data")[1]
    (data / "aaa.txt").write_text("the invoice is mentioned here", encoding="utf-8")
    (data / "invoice.txt").write_text("totals", encoding="utf-8")
    hits = json.loads(search_store(store, "invoice").text)["hits"]
    assert hits[:2] == ["/data/invoice.txt", "/data/aaa.txt"]


def test_search_phrase_beats_scattered_words(store) -> None:
    data = store.resolve("/data")[1]
    (data / "a.txt").write_text("printer ... manual", encoding="utf-8")
    (data / "b.txt").write_text("the printer manual is here", encoding="utf-8")
    hits = json.loads(search_store(store, "printer manual").text)["hits"]
    assert hits[0] == "/data/b.txt"


def test_search_no_match_keeps_status(store) -> None:
    assert search_store(store, "zzzqqq").status == STATUS_NOT_FOUND
