"""Build the local index and run one evidence question or the eval set."""

import argparse

from agent_project.rag.run import execute_rag


def main() -> None:
    parser = argparse.ArgumentParser(description="Evidence graph over the desk corpus")
    parser.add_argument("question", nargs="?", default=None)
    parser.add_argument(
        "--eval",
        action="store_true",
        help="Score the question set and write evidence/rag-report.md",
    )
    args = parser.parse_args()
    execute_rag(args.question, eval_set=args.eval)


if __name__ == "__main__":
    main()
