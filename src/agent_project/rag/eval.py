"""Score retrieval and answers separately, for `rules` and `model` modes."""

import json
from pathlib import Path
from typing import Any

from agent_project.consts import (
    RAG_EVAL_DIR_NAME,
    RAG_EVAL_FILE_NAME,
    RAG_EVAL_MODEL_CALLS,
    RAG_EVIDENCE_DIR_NAME,
    RAG_EVIDENCE_TRACE_NAME,
    RAG_REPORT_NAME,
    RAG_RESULTS_NAME,
)
from agent_project.llm import ModelClient
from agent_project.rag.index import EvidenceIndex, project_root
from agent_project.rag.workflow import run_question
from agent_project.tracing import append_trace

_EXPECT_ANSWER = "answer"
_STEP_PREFIXES = ("retrieve:", "plan:", "read_source:")


def questions_path() -> Path:
    return project_root() / RAG_EVAL_DIR_NAME / RAG_EVAL_FILE_NAME


def load_questions(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or questions_path()
    loaded = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(loaded, list):
        return []
    return [item for item in loaded if isinstance(item, dict)]


def _usage_total(calls: list[dict[str, Any]], key: str) -> int | float:
    total = 0
    for made in calls:
        usage = made.get("usage") or {}
        total += usage.get(key) or 0
    return total


def score_question(
    question: dict[str, Any],
    index: EvidenceIndex,
    client: ModelClient | None = None,
    max_calls: int = RAG_EVAL_MODEL_CALLS,
) -> dict[str, Any]:
    """One row: retrieval of the first search, decision, wording, searches used."""
    result, calls = run_question(
        str(question["question"]),
        index,
        client=client,
        max_calls=max_calls,
        thread_id=str(question["id"]),
    )
    first = result["first_hits"]
    found_sources: list[str] = []
    for hit in first:
        name = str(hit["source"])
        if name not in found_sources:
            found_sources.append(name)
    found_headings = {str(hit["heading"]) for hit in first}
    expected_heading = question.get("heading")
    expected_source = question.get("source")
    if expected_heading:
        retrieval_ok = expected_heading in found_headings
    elif expected_source:
        retrieval_ok = expected_source in found_sources
    else:
        retrieval_ok = True
    decision_ok = result["decision"] == question["expect"]
    answer = str(result["answer"])
    mentions = [str(item) for item in question.get("must_mention") or []]
    mention_ok = all(item.casefold() in answer.casefold() for item in mentions)
    final_text = "\n".join(str(hit["text"]) for hit in result["hits"]).casefold()
    evidence_seen = bool(mentions) and all(
        item.casefold() in final_text for item in mentions
    )
    expected_searches = question.get("expect_searches")
    searches_ok = expected_searches is None or result["searches"] == expected_searches
    return {
        "id": question["id"],
        "expect": question["expect"],
        "decision": result["decision"],
        "retrieval_ok": retrieval_ok,
        "retrieval_scored": bool(expected_source or expected_heading),
        "evidence_seen": evidence_seen,
        "decision_ok": decision_ok,
        "mention_ok": mention_ok,
        "searches": result["searches"],
        "expect_searches": expected_searches,
        "searches_ok": searches_ok,
        "answer_ok": decision_ok and mention_ok and searches_ok,
        "sources": found_sources,
        "citations": list(result["citations"]),
        "answer": answer,
        "trace": list(result["trace"]),
        "model_calls": len(calls),
        "prompt_tokens": int(_usage_total(calls, "prompt_tokens")),
        "completion_tokens": int(_usage_total(calls, "completion_tokens")),
        "cost_usd": float(_usage_total(calls, "cost")),
        "latency_ms": int(sum(int(made.get("latency_ms") or 0) for made in calls)),
        "provider": next((made.get("provider") for made in calls), None),
        "model": next((made.get("model") for made in calls), None),
    }


def evaluate(
    index: EvidenceIndex,
    questions: list[dict[str, Any]],
    client: ModelClient | None = None,
) -> list[dict[str, Any]]:
    """Score every question once. No client means `rules` mode."""
    return [score_question(item, index, client) for item in questions]


def render_report(
    rules: list[dict[str, Any]],
    model_runs: list[list[dict[str, Any]]],
    index_model: str,
    llm_label: str = "",
) -> str:
    """Retrieval and answer totals stay separate; rules is the baseline column."""
    retrieval_cases = [row for row in rules if row["expect"] == _EXPECT_ANSWER]
    retrieval_hits = sum(1 for row in retrieval_cases if row["retrieval_ok"])
    lines = [
        "# RAG evaluation",
        "",
        f"Index model: {index_model}.",
        f"Question model: {llm_label or 'none (rules only)'}.",
        "",
        "`rules` is the baseline: keyword routing and a quoted answer. `model` is",
        "the default: the model chooses each next step (typed, checked by Python)",
        "and writes the answer; citations are verified in code.",
        "Retrieval counts only whether the expected fragment was in the first",
        "search, so it is the same for both modes. Answer quality counts the",
        "decision, the required words and, for the second-search case, the",
        "number of searches.",
        "",
        f"Retrieval: {retrieval_hits}/{len(retrieval_cases)} answerable questions "
        "found the expected fragment in the first search.",
        f"Answers, rules: {_answer_hits(rules)}/{len(rules)}.",
    ]
    if model_runs:
        scores = [_answer_hits(run) for run in model_runs]
        lines.append(
            f"Answers, model: average {sum(scores) / len(scores):.1f}/{len(rules)}, "
            f"worst {min(scores)}/{len(rules)} over {len(model_runs)} runs."
        )
        lines.extend(_cost_lines(model_runs))
    lines.extend(["", *_table(rules, model_runs)])
    lines.extend(["", "## Failure analysis", "", _failure(rules, model_runs), ""])
    return "\n".join(lines)


def rag_summary(
    rules: list[dict[str, Any]],
    model_runs: list[list[dict[str, Any]]],
    llm_label: str,
) -> dict[str, Any]:
    """Numbers for REPORT.md, so no figure there is typed by hand."""
    answerable = [row for row in rules if row["expect"] == _EXPECT_ANSWER]
    scores = [_answer_hits(run) for run in model_runs]
    flat = [row for run in model_runs for row in run]
    second = [
        row for run in model_runs for row in run if row["expect_searches"] is not None
    ]
    return {
        "model": llm_label,
        "questions": len(rules),
        "retrieval_hits": sum(1 for row in answerable if row["retrieval_ok"]),
        "answerable": len(answerable),
        "rules_answers": _answer_hits(rules),
        "model_runs": len(model_runs),
        "model_average": sum(scores) / len(scores) if scores else None,
        "model_worst": min(scores) if scores else None,
        "second_search_ok": sum(1 for row in second if row["answer_ok"]),
        "second_search_runs": len(second),
        "rules_second_search_ok": any(
            row["answer_ok"] for row in rules if row["expect_searches"] is not None
        ),
        "prompt_tokens": sum(row["prompt_tokens"] for row in flat),
        "completion_tokens": sum(row["completion_tokens"] for row in flat),
        "cost_usd": sum(row["cost_usd"] for row in flat),
        "avg_latency_ms": (
            sum(row["latency_ms"] for row in flat) / len(flat) if flat else None
        ),
    }


def _answer_hits(rows: list[dict[str, Any]]) -> int:
    return sum(1 for row in rows if row["answer_ok"])


def _cost_lines(model_runs: list[list[dict[str, Any]]]) -> list[str]:
    flat = [row for run in model_runs for row in run]
    calls = sum(row["model_calls"] for row in flat)
    prompt = sum(row["prompt_tokens"] for row in flat)
    completion = sum(row["completion_tokens"] for row in flat)
    cost = sum(row["cost_usd"] for row in flat)
    latency = sum(row["latency_ms"] for row in flat)
    per_question = len(flat) or 1
    return [
        f"Model usage over all runs: {calls} calls, {prompt} prompt and "
        f"{completion} completion tokens, USD {cost:.4f}, "
        f"{latency / per_question / 1000:.1f} s of model time per question.",
    ]


def _table(
    rules: list[dict[str, Any]], model_runs: list[list[dict[str, Any]]]
) -> list[str]:
    lines = [
        "| id | retrieval | rules | model (ok runs) | model searches | wording |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for position, row in enumerate(rules):
        retrieval = _mark(row["retrieval_ok"]) if row["retrieval_scored"] else "n/a"
        runs = [run[position] for run in model_runs]
        model = "—"
        if runs:
            model = f"{sum(1 for item in runs if item['answer_ok'])}/{len(runs)}"
        searches = (
            "/".join(sorted({str(item["searches"]) for item in runs})) if runs else "—"
        )
        wording = (
            f"{sum(1 for item in runs if item['mention_ok'])}/{len(runs)}"
            if runs
            else _mark(row["mention_ok"])
        )
        lines.append(
            f"| {row['id']} | {retrieval} | "
            f"{row['decision']} ({_mark(row['answer_ok'])}) | {model} | "
            f"{searches} | {wording} |"
        )
    return lines


def write_report(
    rules: list[dict[str, Any]],
    model_runs: list[list[dict[str, Any]]],
    index_model: str,
    llm_label: str = "",
    root: Path | None = None,
) -> Path:
    """Write evidence/rag-report.md and a trace row per model-mode question."""
    base = root or project_root()
    folder = base / RAG_EVIDENCE_DIR_NAME
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / RAG_REPORT_NAME
    path.write_text(
        render_report(rules, model_runs, index_model, llm_label), encoding="utf-8"
    )
    (folder / RAG_RESULTS_NAME).write_text(
        json.dumps(rag_summary(rules, model_runs, llm_label), indent=2) + "\n",
        encoding="utf-8",
    )
    trace_path = folder / RAG_EVIDENCE_TRACE_NAME
    if trace_path.exists():
        trace_path.unlink()
    traced = [("model", number, run) for number, run in enumerate(model_runs, 1)]
    for mode, number, rows in [("rules", 0, rules), *traced]:
        for row in rows:
            append_trace(trace_path, "rag", _trace_payload(row, mode, number))
    return path


def _trace_payload(row: dict[str, Any], mode: str, run_number: int) -> dict[str, Any]:
    return {
        "mode": mode,
        "run": run_number,
        "id": row["id"],
        "decision": row["decision"],
        "searches": row["searches"],
        "sources": row["sources"],
        "citations": row["citations"],
        "steps": [step for step in row["trace"] if step.startswith(_STEP_PREFIXES)],
        "model_calls": row["model_calls"],
        "prompt_tokens": row["prompt_tokens"],
        "completion_tokens": row["completion_tokens"],
        "cost_usd": row["cost_usd"],
        "latency_ms": row["latency_ms"],
        "provider": row["provider"],
        "model": row["model"],
        "answer": row["answer"],
    }


def _mark(ok: bool) -> str:
    return "yes" if ok else "no"


def _describe(row: dict[str, Any], mode: str) -> str:
    steps = " → ".join(step for step in row["trace"] if step.startswith(_STEP_PREFIXES))
    reasons = []
    if not row["decision_ok"]:
        reasons.append(f"decision {row['decision']}, expected {row['expect']}")
    if row["decision_ok"] and not row["mention_ok"]:
        reasons.append("the answer lacks the required words")
    if not row["searches_ok"]:
        reasons.append(f"{row['searches']} searches, expected {row['expect_searches']}")
    excerpt = " ".join(str(row["answer"]).split())[:160]
    where = (
        "the first search found the expected fragment"
        if row["retrieval_ok"]
        else ("the first search missed the expected fragment")
    )
    return (
        f"`{row['id']}` in `{mode}` mode: {where}; {'; '.join(reasons)}. "
        f'Steps: {steps}. Answer: "{excerpt}".'
    )


def _cause(row: dict[str, Any]) -> str:
    if row["evidence_seen"] and not row["decision_ok"]:
        return "decision error: the needed text had been retrieved and was not used"
    if not row["retrieval_ok"] and not row["evidence_seen"]:
        return "retrieval: no search reached the needed text"
    return "answer quality: the right text was retrieved"


def _failure(
    rules: list[dict[str, Any]], model_runs: list[list[dict[str, Any]]]
) -> str:
    """One real miss from the data. Model-mode misses come first."""
    for number, run in enumerate(model_runs, start=1):
        for row in run:
            if not row["answer_ok"]:
                return f"Run {number}: {_describe(row, 'model')} Cause: {_cause(row)}."
    for row in rules:
        if not row["answer_ok"]:
            return (
                f"No model-mode miss in this report. Baseline miss: "
                f"{_describe(row, 'rules')} Cause: {_cause(row)}."
            )
    return "Every scored row matched in every mode. No failure to analyse."
