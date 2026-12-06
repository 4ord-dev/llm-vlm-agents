"""Shared entry for the desk CLI and `python -m agent_project.rag`."""

import sys

from agent_project.consts import (
    RAG_EVAL_MODEL_CALLS,
    RAG_EVAL_RUNS,
    RAG_EVIDENCE_DIR_NAME,
    RAG_EVIDENCE_INDEX_NAME,
    RAG_MODE_MODEL,
)
from agent_project.llm import ModelClient
from agent_project.rag.eval import evaluate, load_questions, write_report
from agent_project.rag.index import (
    FastEmbedder,
    build_index,
    default_cache_dir,
    default_corpus_dir,
    default_index_path,
    project_root,
)
from agent_project.rag.workflow import run_question


def load_fast_index():
    """Build the FastEmbed index and store it under .cache/rag."""
    embedder = FastEmbedder(default_cache_dir())
    index = build_index(default_corpus_dir(), embedder, embedder.model_name)
    index.save(default_index_path())
    return index


def execute_rag(
    question: str | None,
    *,
    eval_set: bool,
    mode: str = RAG_MODE_MODEL,
    client: ModelClient | None = None,
) -> None:
    """Answer one question or score the set. `rules` needs no model."""
    index = load_fast_index()
    model_client = client if mode == RAG_MODE_MODEL else None
    if eval_set:
        folder = project_root() / RAG_EVIDENCE_DIR_NAME
        folder.mkdir(parents=True, exist_ok=True)
        index.save(folder / RAG_EVIDENCE_INDEX_NAME)
        questions = load_questions()
        rules = evaluate(index, questions)
        runs = (
            [evaluate(index, questions, model_client) for _ in range(RAG_EVAL_RUNS)]
            if model_client
            else []
        )
        label = _model_label(runs)
        print(write_report(rules, runs, index.model_name, label))
        return
    if not question:
        print("Pass a question or --rag-eval.", file=sys.stderr)
        raise SystemExit(2)
    result, _calls = run_question(
        question, index, client=model_client, max_calls=RAG_EVAL_MODEL_CALLS
    )
    print(result["answer"])
    print(f"\ndecision={result['decision']} citations={', '.join(result['citations'])}")
    print("trace: " + " → ".join(result["trace"]))


def _model_label(runs: list[list[dict]]) -> str:
    for run in runs:
        for row in run:
            if row["model"]:
                return f"{row['provider'] or 'api'} / {row['model']}"
    return ""
