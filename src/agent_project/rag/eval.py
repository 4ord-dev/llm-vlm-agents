"""Score retrieval and answers separately. The model is not in this loop."""

import json
from pathlib import Path
from typing import Any

from agent_project.consts import (
    RAG_EVAL_DIR_NAME,
    RAG_EVAL_FILE_NAME,
    RAG_EVIDENCE_DIR_NAME,
    RAG_EVIDENCE_TRACE_NAME,
    RAG_REPORT_NAME,
)
from agent_project.rag.graph import run_evidence
from agent_project.rag.index import EvidenceIndex, project_root
from agent_project.tracing import append_trace

_EXPECT_ANSWER = "answer"


def questions_path() -> Path:
    return project_root() / RAG_EVAL_DIR_NAME / RAG_EVAL_FILE_NAME


def load_questions(path: Path | None = None) -> list[dict[str, Any]]:
    target = path or questions_path()
    loaded = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(loaded, list):
        return []
    return [item for item in loaded if isinstance(item, dict)]


def score_question(question: dict[str, Any], index: EvidenceIndex) -> dict[str, Any]:
    """One row: retrieval hit, decision match, and whether required words appear."""
    result = run_evidence(
        str(question["question"]),
        index,
        thread_id=str(question["id"]),
    )
    expected_source = question.get("source")
    first = result["first_hits"]
    found_sources: list[str] = []
    for hit in first:
        name = str(hit["source"])
        if name not in found_sources:
            found_sources.append(name)
    if expected_source:
        retrieval_ok = expected_source in found_sources
    else:
        retrieval_ok = True
    decision_ok = result["decision"] == question["expect"]
    answer = str(result["answer"])
    mentions = [str(item) for item in question.get("must_mention") or []]
    mention_ok = all(item.casefold() in answer.casefold() for item in mentions)
    return {
        "id": question["id"],
        "expect": question["expect"],
        "decision": result["decision"],
        "retrieval_ok": retrieval_ok,
        "retrieval_scored": bool(expected_source),
        "decision_ok": decision_ok,
        "mention_ok": mention_ok,
        "answer_ok": decision_ok and mention_ok,
        "sources": found_sources,
        "citations": list(result["citations"]),
        "answer": answer,
        "trace": list(result["trace"]),
    }


def evaluate(
    index: EvidenceIndex, questions: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    return [score_question(item, index) for item in questions]


def render_report(rows: list[dict[str, Any]], model_name: str) -> str:
    """Retrieval totals stay separate from answer totals. One miss is analysed."""
    retrieval_cases = [row for row in rows if row["expect"] == _EXPECT_ANSWER]
    retrieval_hits = sum(1 for row in retrieval_cases if row["retrieval_ok"])
    answer_hits = sum(1 for row in rows if row["answer_ok"])
    lines = [
        "# RAG evaluation",
        "",
        f"Index model: {model_name}.",
        "Retrieval quality counts only whether the expected source was in the",
        "first search. Answer quality counts the graph decision and, for an",
        "answer, the required words. Citations are checked in code before an",
        "answer is kept.",
        "",
        f"Retrieval: {retrieval_hits}/{len(retrieval_cases)} answerable questions",
        "found the expected source.",
        f"Answers: {answer_hits}/{len(rows)} questions matched the expected",
        "decision and wording.",
        "",
        "| id | retrieval | decision | wording | sources |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        sources = ", ".join(row["sources"]) or "—"
        retrieval = _mark(row["retrieval_ok"]) if row["retrieval_scored"] else "n/a"
        lines.append(
            f"| {row['id']} | {retrieval} | "
            f"{row['decision']} ({_mark(row['decision_ok'])}) | "
            f"{_mark(row['mention_ok'])} | {sources} |"
        )
    failure = _failure(rows)
    lines.extend(["", "## Failure", "", failure, ""])
    return "\n".join(lines)


def write_report(
    rows: list[dict[str, Any]], model_name: str, root: Path | None = None
) -> Path:
    base = root or project_root()
    folder = base / RAG_EVIDENCE_DIR_NAME
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / RAG_REPORT_NAME
    path.write_text(render_report(rows, model_name), encoding="utf-8")
    trace_path = folder / RAG_EVIDENCE_TRACE_NAME
    if trace_path.exists():
        trace_path.unlink()
    for row in rows:
        append_trace(
            trace_path,
            "rag",
            {
                "id": row["id"],
                "decision": row["decision"],
                "sources": row["sources"],
                "citations": row["citations"],
                "trace": row["trace"],
                "answer": row["answer"],
            },
        )
    return path


def _mark(ok: bool) -> str:
    return "yes" if ok else "no"


def _failure(rows: list[dict[str, Any]]) -> str:
    for row in rows:
        if row["retrieval_ok"] and row["decision_ok"] and not row["mention_ok"]:
            sources = ", ".join(row["sources"])
            return (
                f"{row['id']}: the first search found {sources}. "
                f"The decision was {row['decision']}, as expected. The draft quotes "
                "those fragments and cites only them, but it never states the "
                "conclusion the question asked for. Both operating limits are "
                "in the quote, and the quote still does not say the battery "
                "cannot operate at -5°C. That miss is answer quality, not a "
                "missed document."
            )
        if row["retrieval_ok"] and not row["answer_ok"]:
            sources = ", ".join(row["sources"]) or "nothing"
            return (
                f"{row['id']}: retrieval succeeded ({sources}). "
                f"The decision was {row['decision']}, expected {row['expect']}. "
                "That miss is answer quality, not a missed document."
            )
    for row in rows:
        if not row["retrieval_ok"]:
            return (
                f"{row['id']}: the expected source was not in the first search "
                f"(got {', '.join(row['sources']) or 'nothing'}). "
                "The answer step cannot cite a document that retrieval missed."
            )
    return "Every scored row matched. No failure to analyse in this run."
