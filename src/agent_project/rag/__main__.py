"""Build the local index and run one evidence question or the eval set."""

import argparse

from agent_project.consts import RAG_MODE_MODEL, RAG_MODE_RULES, RAG_MODES
from agent_project.rag.run import execute_rag


def main() -> None:
    parser = argparse.ArgumentParser(description="Evidence graph over the desk corpus")
    parser.add_argument("question", nargs="?", default=None)
    parser.add_argument(
        "--eval",
        action="store_true",
        help="Score the question set and write evidence/rag-report.md",
    )
    parser.add_argument(
        "--mode",
        choices=RAG_MODES,
        default=RAG_MODE_RULES,
        help="rules (offline, default here) or model (needs the configured API)",
    )
    args = parser.parse_args()
    client = None
    if args.mode == RAG_MODE_MODEL:
        from agent_project.llm import client_from_settings
        from agent_project.settings import load_settings

        client = client_from_settings(load_settings())
    execute_rag(args.question, eval_set=args.eval, mode=args.mode, client=client)


if __name__ == "__main__":
    main()
