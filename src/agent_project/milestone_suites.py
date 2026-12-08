"""The runs the milestone panel can start, as data."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from agent_project.consts import (
    LIVE_EVAL_RUNS,
    MILESTONE_AGENT_LOOP_TESTS,
    MILESTONE_LIVE_RESULTS_NAME,
    MILESTONE_RESULT_KIND_LIVE,
    MILESTONE_RESULT_KIND_NONE,
    MILESTONE_RESULT_KIND_RAG,
    MILESTONE_RESULT_KIND_VISION,
    MILESTONE_SUITE_AGENT_LOOP,
    MILESTONE_SUITE_LABELS,
    MILESTONE_SUITE_LIVE,
    MILESTONE_SUITE_RAG_MODEL,
    MILESTONE_SUITE_RAG_RULES,
    MILESTONE_SUITE_TRACES,
    MILESTONE_SUITE_VISION,
    RAG_EVIDENCE_DIR_NAME,
    RAG_MODE_MODEL,
    RAG_MODE_RULES,
    RAG_RESULTS_NAME,
    VISION_RESULTS_NAME,
)
from agent_project.milestone_results import load_result_rows
from agent_project.rag.index import project_root


@dataclass(frozen=True)
class Suite:
    """A command, whether it costs money, and where its results land."""

    id: str
    label: str
    args: tuple[str, ...]
    paid: bool
    result_kind: str
    result_file: str

    def command(self) -> tuple[str, list[str]]:
        return sys.executable, list(self.args)

    def result_path(self) -> Path:
        return project_root() / RAG_EVIDENCE_DIR_NAME / self.result_file


def _module(*flags: str) -> tuple[str, ...]:
    return ("-m", "agent_project", *flags)


def suites() -> list[Suite]:
    return [
        Suite(
            MILESTONE_SUITE_AGENT_LOOP,
            MILESTONE_SUITE_LABELS[MILESTONE_SUITE_AGENT_LOOP],
            ("-m", "pytest", "-q", *MILESTONE_AGENT_LOOP_TESTS),
            False,
            MILESTONE_RESULT_KIND_NONE,
            "",
        ),
        Suite(
            MILESTONE_SUITE_VISION,
            MILESTONE_SUITE_LABELS[MILESTONE_SUITE_VISION],
            _module("--vision-eval"),
            False,
            MILESTONE_RESULT_KIND_VISION,
            VISION_RESULTS_NAME,
        ),
        Suite(
            MILESTONE_SUITE_LIVE,
            MILESTONE_SUITE_LABELS[MILESTONE_SUITE_LIVE],
            _module("--eval-live"),
            True,
            MILESTONE_RESULT_KIND_LIVE,
            MILESTONE_LIVE_RESULTS_NAME,
        ),
        Suite(
            MILESTONE_SUITE_RAG_RULES,
            MILESTONE_SUITE_LABELS[MILESTONE_SUITE_RAG_RULES],
            _module("--rag-eval", "--rag-mode", RAG_MODE_RULES),
            False,
            MILESTONE_RESULT_KIND_RAG,
            RAG_RESULTS_NAME,
        ),
        Suite(
            MILESTONE_SUITE_RAG_MODEL,
            MILESTONE_SUITE_LABELS[MILESTONE_SUITE_RAG_MODEL],
            _module("--rag-eval", "--rag-mode", RAG_MODE_MODEL),
            True,
            MILESTONE_RESULT_KIND_RAG,
            RAG_RESULTS_NAME,
        ),
        Suite(
            MILESTONE_SUITE_TRACES,
            MILESTONE_SUITE_LABELS[MILESTONE_SUITE_TRACES],
            _module("--make-traces"),
            True,
            MILESTONE_RESULT_KIND_NONE,
            "",
        ),
    ]


def estimate_cost_usd(suite: Suite) -> float | None:
    """What the last saved run of a paid suite cost, or None when there is none."""
    rows = load_result_rows(suite.result_kind, suite.result_path())
    if not rows:
        return None
    total = sum(row.cost_usd for row in rows)
    return (
        total * LIVE_EVAL_RUNS
        if suite.result_kind == MILESTONE_RESULT_KIND_LIVE
        else total
    )
