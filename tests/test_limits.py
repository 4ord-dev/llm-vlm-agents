"""The course limits cannot drift: 12 model steps, USD 0.10 per run."""

import inspect
from pathlib import Path

from agent_project import consts
from agent_project.agent import run_agent
from agent_project.consts import (
    MAX_MODEL_STEPS,
    MAX_REPEAT_TOOL_CALLS,
    MAX_RUN_COST_USD,
    SENSITIVITY_SENSITIVE,
    STOP_MAX_STEPS,
    STOP_MESSAGES,
    TOOL_ACTIONS,
    TOOL_SENSITIVITY,
)
from agent_project.llm import MockClient
from agent_project.tools import TOOL_SPECS

COURSE_STEP_LIMIT = 12
COURSE_COST_LIMIT_USD = 0.10
ROOT = Path(__file__).resolve().parent.parent
SCANNED = ("src", "README.md", "eval", "evidence", "tests")
SKIPPED_PARTS = {".venv", "__pycache__", ".cache", ".git"}
SCANNED_SUFFIXES = {".py", ".md", ".json", ".jsonl", ".txt"}
# Built from pieces so this file does not match its own guard.
STALE_LITERALS = (
    "15" + "-step",
    "15" + " steps",
    '"max_steps": ' + "15",
    "MAX_MODEL_STEPS = " + "15",
)


def test_course_limits_are_the_agreed_numbers() -> None:
    assert MAX_MODEL_STEPS == COURSE_STEP_LIMIT
    assert MAX_RUN_COST_USD == COURSE_COST_LIMIT_USD
    assert MAX_REPEAT_TOOL_CALLS == MAX_MODEL_STEPS


def test_stop_message_quotes_the_limit() -> None:
    assert str(MAX_MODEL_STEPS) in STOP_MESSAGES[STOP_MAX_STEPS]


def test_run_agent_default_is_the_constant() -> None:
    default = inspect.signature(run_agent).parameters["max_steps"].default
    assert default == MAX_MODEL_STEPS


def test_no_stale_step_limit_literals() -> None:
    offenders = []
    for name in SCANNED:
        base = ROOT / name
        paths = [base] if base.is_file() else base.rglob("*")
        for path in paths:
            if not path.is_file() or path.suffix not in SCANNED_SUFFIXES:
                continue
            if SKIPPED_PARTS & set(path.parts) or path.name == Path(__file__).name:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            offenders += [
                f"{path.relative_to(ROOT)}: {literal}"
                for literal in STALE_LITERALS
                if literal in text
            ]
    assert offenders == []


def test_a_model_that_never_answers_stops_at_exactly_twelve_calls(store) -> None:
    replies = [
        {
            "text": None,
            "tool_calls": [
                {
                    "id": f"call_{index}",
                    "name": "list_store",
                    "arguments": f'{{"path":"/data","note":"{index}"}}',
                }
            ],
            "usage": {"cost": 0.0},
            "finish_reason": "stop",
        }
        for index in range(MAX_MODEL_STEPS * 2)
    ]
    client = MockClient(replies)

    result = run_agent("List the store", client, store)

    assert result.stop_reason == STOP_MAX_STEPS
    assert len(replies) - len(client.responses) == COURSE_STEP_LIMIT


def test_registry_covers_every_tool_the_model_can_call() -> None:
    names = {spec["function"]["name"] for spec in TOOL_SPECS}
    assert names <= set(TOOL_SENSITIVITY)


def test_sensitive_means_confirmed_and_back() -> None:
    sensitive = {
        name
        for name, level in TOOL_SENSITIVITY.items()
        if level == SENSITIVITY_SENSITIVE
    }
    assert sensitive == set(TOOL_ACTIONS)
    assert consts.SENSITIVE_TOOLS == sensitive
