"""Model-driven evidence graph: the model picks steps and writes; Python guards."""

import json

import pytest

from agent_project.consts import (
    RAG_PLAN_BUDGET_SPENT,
    RAG_PLAN_NO_VALID_STEP,
)
from agent_project.llm import MockClient
from agent_project.rag.eval import (
    evaluate,
    load_questions,
    rag_summary,
    render_report,
    score_question,
)
from agent_project.rag.index import HashEmbedder, build_index, default_corpus_dir
from agent_project.rag.workflow import run_question

MAX_CALLS = 8
CAMERA_QUESTION = "What is the lowest temperature the Northglass camera may operate at?"
SECOND_SEARCH_QUESTION = (
    "How long should the camera sit before I use it again after it froze up?"
)
SECOND_QUERY = "thermal cut-off warm-up time"
THERMAL_HEADING = "Thermal cut-off"
UNANSWERABLE = [
    "What is the owner shoe size?",
    "What is the wifi password for the desk?",
    "What purchase price was paid for the cold-check imager?",
]


@pytest.fixture(scope="module")
def index():
    return build_index(default_corpus_dir(), HashEmbedder(), "hash")


def _plan(action: str, **fields) -> dict:
    arguments = {"action": action, "reason": "because", **fields}
    return {
        "text": None,
        "tool_calls": [
            {"id": "p", "name": "next_step", "arguments": json.dumps(arguments)}
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 2, "cost": 0.0},
        "finish_reason": "stop",
    }


def _text(text: str) -> dict:
    return {
        "text": text,
        "tool_calls": [],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0},
        "finish_reason": "stop",
    }


def _run(index, question, replies, max_calls=MAX_CALLS):
    client = MockClient(replies)
    state, calls = run_question(
        question, index, client=client, max_calls=max_calls, thread_id="t"
    )
    return state, calls, client


def test_model_answers_from_grounded_fragments(index) -> None:
    state, calls, _client = _run(
        index,
        CAMERA_QUESTION,
        [_plan("answer"), _text("The camera operates down to -5°C. [equipment.md]")],
    )

    assert state["decision"] == "answer"
    assert state["citations"] == ["equipment.md"]
    assert "plan:answer" in state["trace"]
    assert len(calls) == 2


def test_only_the_second_search_finds_the_fact(index) -> None:
    state, _calls, _client = _run(
        index,
        SECOND_SEARCH_QUESTION,
        [
            _plan("search_again", query=SECOND_QUERY),
            _plan("answer"),
            _text("Warm it for 10 minutes. [maintenance.md]"),
        ],
    )

    first_headings = {hit["heading"] for hit in state["first_hits"]}
    final_headings = {hit["heading"] for hit in state["hits"]}
    assert THERMAL_HEADING not in first_headings
    assert THERMAL_HEADING in final_headings
    assert state["searches"] == 2
    assert state["decision"] == "answer"
    assert "10 minutes" in state["answer"]
    assert state["trace"].count("plan:search_again") == 1


def test_hash_index_needs_two_searches_for_the_warmup_fact(index) -> None:
    first = {hit.heading for hit in index.search(SECOND_SEARCH_QUESTION)}
    second = {hit.heading for hit in index.search(SECOND_QUERY)}
    assert THERMAL_HEADING not in first
    assert THERMAL_HEADING in second


@pytest.mark.parametrize("question", UNANSWERABLE)
def test_model_abstains_on_unanswerable_questions(index, question) -> None:
    state, _calls, _client = _run(
        index, question, [_plan("abstain", missing="Not in the corpus.")]
    )

    assert state["decision"] == "abstain"
    assert state["citations"] == []
    assert state["answer"] == "Not in the corpus."


def test_model_asks_when_the_question_is_vague(index) -> None:
    state, _calls, _client = _run(
        index, "Is it ok?", [_plan("ask", missing="Which device do you mean?")]
    )

    assert state["decision"] == "ask"
    assert state["answer"] == "Which device do you mean?"


def test_an_invalid_action_is_rejected_then_the_run_abstains(index) -> None:
    state, _calls, _client = _run(
        index,
        CAMERA_QUESTION,
        [_plan("delete_everything"), _plan("format_disk")],
    )

    assert state["decision"] == "abstain"
    assert state["answer"] == RAG_PLAN_NO_VALID_STEP


def test_garbage_from_the_planner_twice_means_abstain(index) -> None:
    state, _calls, _client = _run(
        index, CAMERA_QUESTION, [_text("I think it is fine."), _text("Really.")]
    )

    assert state["decision"] == "abstain"
    assert state["answer"] == RAG_PLAN_NO_VALID_STEP


def test_a_source_that_was_never_retrieved_cannot_be_read(index) -> None:
    state, _calls, _client = _run(
        index,
        CAMERA_QUESTION,
        [
            _plan("read_source", source="secret.md"),
            _plan("read_source", source="x.md"),
        ],
    )

    assert state["decision"] == "abstain"
    assert not state["tool_used"]


def test_a_repeated_query_is_refused_and_the_model_may_repair(index) -> None:
    state, _calls, _client = _run(
        index,
        CAMERA_QUESTION,
        [
            _plan("search_again", query=CAMERA_QUESTION),
            _plan("answer"),
            _text("-5°C. [equipment.md]"),
        ],
    )

    assert state["searches"] == 1
    assert state["decision"] == "answer"


def test_a_fabricated_citation_is_rejected(index) -> None:
    state, _calls, _client = _run(
        index,
        CAMERA_QUESTION,
        [_plan("answer"), _text("It is -5. [secret.md]"), _text("Still. [secret.md]")],
    )

    assert state["decision"] == "abstain"
    assert state["citations"] == []


def test_the_writer_may_repair_a_citation(index) -> None:
    state, _calls, _client = _run(
        index,
        CAMERA_QUESTION,
        [
            _plan("answer"),
            _text("It is -5. [secret.md]"),
            _text("-5°C. [equipment.md]"),
        ],
    )

    assert state["decision"] == "answer"
    assert state["citations"] == ["equipment.md"]


def test_the_model_call_budget_is_a_hard_limit(index) -> None:
    state, calls, client = _run(
        index,
        CAMERA_QUESTION,
        [_plan("search_again", query=SECOND_QUERY), _plan("answer"), _text("x")],
        max_calls=2,
    )

    assert len(calls) == 2
    assert len(client.responses) == 1
    assert state["decision"] == "abstain"


def test_budget_spent_before_planning_means_abstain(index) -> None:
    state, calls, _client = _run(
        index,
        CAMERA_QUESTION,
        [_plan("search_again", query=SECOND_QUERY), _plan("search_again", query="x")],
        max_calls=2,
    )
    assert len(calls) == 2
    assert state["answer"] == RAG_PLAN_BUDGET_SPENT


def test_without_room_for_two_calls_the_rules_run(index) -> None:
    client = MockClient([])
    state, calls = run_question(
        CAMERA_QUESTION, index, client=client, max_calls=1, thread_id="t"
    )

    assert calls == []
    assert state["decision"] == "answer"
    assert not any(step.startswith("plan:") for step in state["trace"])


def _warmup_question() -> dict:
    return next(
        item for item in load_questions() if item["id"] == "second-search-warmup"
    )


def test_eval_scores_the_second_search_case_in_model_mode(index) -> None:
    client = MockClient(
        [
            _plan("search_again", query=SECOND_QUERY),
            _plan("answer"),
            _text("Warm it for 10 minutes. [maintenance.md]"),
        ]
    )

    row = score_question(_warmup_question(), index, client)

    assert not row["retrieval_ok"]
    assert row["searches"] == row["expect_searches"] == 2
    assert row["answer_ok"]
    assert row["model_calls"] == 3
    assert row["prompt_tokens"] == 30


def test_the_rules_baseline_misses_the_second_search_case(index) -> None:
    row = score_question(_warmup_question(), index)

    assert row["model_calls"] == 0
    assert not row["answer_ok"]


def test_report_has_both_modes_and_separate_retrieval(index) -> None:
    questions = [_warmup_question()]
    rules = evaluate(index, questions)
    client = MockClient(
        [
            _plan("search_again", query=SECOND_QUERY),
            _plan("answer"),
            _text("Warm it for 10 minutes. [maintenance.md]"),
        ]
    )
    model = [evaluate(index, questions, client)]

    report = render_report(rules, model, "hash", "test / mock")

    assert "Retrieval: 0/1" in report
    assert "Answers, rules: 0/1" in report
    assert "Answers, model: average 1.0/1, worst 1/1 over 1 runs" in report
    assert "second-search-warmup" in report


def test_rag_summary_reports_average_model_latency() -> None:
    row = {
        "expect": "answer",
        "retrieval_ok": True,
        "answer_ok": True,
        "expect_searches": None,
        "prompt_tokens": 1,
        "completion_tokens": 1,
        "cost_usd": 0.0,
        "latency_ms": 2000,
    }
    slower = {**row, "latency_ms": 2600}
    summary = rag_summary([row], [[row, slower]], "test / mock")
    assert summary["avg_latency_ms"] == pytest.approx(2300)
    assert rag_summary([row], [], "test / mock")["avg_latency_ms"] is None
