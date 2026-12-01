"""Shared entry for the desk CLI and `python -m agent_project.rag`."""

import sys

from agent_project.consts import RAG_EVIDENCE_DIR_NAME, RAG_EVIDENCE_INDEX_NAME
from agent_project.rag.eval import evaluate, load_questions, write_report
from agent_project.rag.graph import run_evidence
from agent_project.rag.index import (
    FastEmbedder,
    build_index,
    default_cache_dir,
    default_corpus_dir,
    default_index_path,
    project_root,
)


def load_fast_index():
    """Build the FastEmbed index and store it under .cache/rag."""
    embedder = FastEmbedder(default_cache_dir())
    index = build_index(default_corpus_dir(), embedder, embedder.model_name)
    index.save(default_index_path())
    return index


def execute_rag(question: str | None, *, eval_set: bool) -> None:
    index = load_fast_index()
    if eval_set:
        folder = project_root() / RAG_EVIDENCE_DIR_NAME
        folder.mkdir(parents=True, exist_ok=True)
        index.save(folder / RAG_EVIDENCE_INDEX_NAME)
        rows = evaluate(index, load_questions())
        path = write_report(rows, index.model_name)
        print(path)
        return
    if not question:
        print("Pass a question or --eval.", file=sys.stderr)
        raise SystemExit(2)
    result = run_evidence(question, index)
    print(result["answer"])
    print(f"\ndecision={result['decision']} citations={', '.join(result['citations'])}")
    print("trace: " + " → ".join(result["trace"]))
