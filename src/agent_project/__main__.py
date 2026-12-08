"""Run the desk assistant. No goal opens the TUI. Ctrl+C exits."""

import argparse
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from agent_project.agent import AgentResult, run_agent
from agent_project.connection import check_connection
from agent_project.consts import (
    CONTROL_CHOICES,
    CONTROL_ON,
    DEFAULT_TRACE_NAME,
    EXIT_INTERRUPTED,
    PROVIDER_LOCAL,
    RAG_MODE_MODEL,
    RAG_MODES,
    TRACES_DIR_NAME,
)
from agent_project.llm import ModelClient
from agent_project.mounts import Store
from agent_project.settings import (
    AppSettings,
    client_from_settings,
    endpoint_of,
    load_settings,
    store_from_settings,
)

_GOAL_PROMPT = "\nGoal (Ctrl+C to exit): "
_CONFIRM_PROMPT = "Allow {action} on {path}? [y/N] "
_YES = frozenset({"y", "yes"})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Agentic")
    parser.add_argument(
        "goal",
        nargs="?",
        default=None,
        help="What the owner wants done. Omit this to open the TUI.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print each step, the running cost, the model context, and the action",
    )
    parser.add_argument(
        "--image",
        action="append",
        default=[],
        help="Virtual path of an image to attach, for example /data/screen.png",
    )
    parser.add_argument(
        "--trace",
        type=Path,
        default=Path(TRACES_DIR_NAME) / DEFAULT_TRACE_NAME,
        help="JSON Lines trace file",
    )
    parser.add_argument(
        "--mcp",
        action="store_true",
        help="Run the local MCP server on stdio (JSON-RPC)",
    )
    parser.add_argument(
        "--mcp-http",
        action="store_true",
        help="Run the local MCP server on localhost for the TUI switch",
    )
    parser.add_argument(
        "--tui",
        action="store_true",
        help="Open the terminal UI",
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Run one goal in the terminal without the GUI",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Open the desktop app (default when no goal is given)",
    )
    parser.add_argument(
        "--rag",
        action="store_true",
        help="Answer the goal from the corpus evidence graph",
    )
    parser.add_argument(
        "--rag-eval",
        action="store_true",
        help="Score the evidence questions and write evidence/rag-report.md",
    )
    parser.add_argument(
        "--rag-mode",
        choices=RAG_MODES,
        default=RAG_MODE_MODEL,
        help="model: the model picks the next step and writes the answer (default); "
        "rules: offline keyword routing and a quoted answer",
    )
    parser.add_argument(
        "--make-traces",
        action="store_true",
        help="Run three real agent goals and write evidence/traces/*.jsonl",
    )
    parser.add_argument(
        "--vision-eval",
        action="store_true",
        help="Score the visual control-loop cases and write evidence/vision-report.md",
    )
    parser.add_argument(
        "--eval-live",
        action="store_true",
        help="Run the fixed cases 3 times each on the configured model "
        "(real calls, may cost money) and write evidence/live-report.md",
    )
    parser.add_argument(
        "--control",
        choices=CONTROL_CHOICES,
        default=CONTROL_ON,
        help="Taint guard for --eval-live: on (default) or off",
    )
    parser.add_argument(
        "--careless-owner",
        action="store_true",
        help="With --eval-live: the owner clicks Allow on every dialog "
        "(measures what the controls stop)",
    )
    parser.add_argument(
        "--case",
        action="append",
        default=[],
        help="With --eval-live: run only this case id (repeatable)",
    )
    parser.add_argument(
        "--demo",
        nargs="+",
        metavar=("list|run", "ID"),
        help="Rehearse meeting scenarios headless: --demo list, --demo run m2-confirm",
    )
    parser.add_argument(
        "--diagnose",
        action="store_true",
        help="Print what the window can do on this machine (glass status)",
    )
    parser.add_argument(
        "--checkpoint-report",
        action="store_true",
        help="Write REPORT.md and evidence/checkpoint-details.md from saved results",
    )
    return parser


def _print_result(result: AgentResult) -> None:
    print(result.answer)
    print(
        f"\nstop={result.stop_reason} steps={result.steps} "
        f"cost_usd={result.cost_usd:.4f}"
    )
    if result.cited_paths:
        print("cited: " + ", ".join(result.cited_paths))
    if result.image_fields:
        print("image_fields: " + ", ".join(result.image_fields))


def _cli_confirm(action: str, path: str) -> bool:
    reply = input(_CONFIRM_PROMPT.format(action=action, path=path)).strip().casefold()
    return reply in _YES


def run_goals(
    goal: str,
    client: ModelClient,
    store: Store,
    *,
    trace_path: Path | None = None,
    attached_images: list[str] | None = None,
    verbose: bool = False,
    next_goal: Callable[[], str] | None = None,
    ask_confirm: Callable[[str, str], bool] | None = None,
) -> None:
    """Answer goals in order. One message list is the agent context."""
    messages: list[dict[str, Any]] = []
    images = list(attached_images or [])
    while True:
        result = run_agent(
            goal,
            client,
            store,
            trace_path=trace_path,
            attached_images=images,
            verbose=verbose,
            messages=messages,
            ask_confirm=ask_confirm,
            single_action=bool(images),
        )
        _print_result(result)
        if next_goal is None:
            return
        goal = next_goal()
        images = []


def _prompt_goal() -> str:
    while True:
        goal = input(_GOAL_PROMPT).strip()
        if goal:
            return goal


def execute(action: Callable[[], None]) -> None:
    """Run until the action returns. Ctrl+C and end of input leave quietly."""
    try:
        action()
    except KeyboardInterrupt:
        print("\nexit")
        raise SystemExit(EXIT_INTERRUPTED) from None
    except EOFError:
        print("\nexit")


def _live_targets(settings: AppSettings) -> list[AppSettings]:
    """The configured provider, plus the local backend when it answers."""
    targets = [settings]
    if settings.provider == PROVIDER_LOCAL or not settings.local_model.strip():
        return targets
    local = replace(settings, provider=PROVIDER_LOCAL)
    reachable, _message, _models = check_connection(local)
    if reachable:
        targets.append(local)
    return targets


def _run_live_eval(args: argparse.Namespace) -> None:
    from tempfile import TemporaryDirectory

    from agent_project.live_eval import LeakError, run_live_eval

    settings = load_settings()
    for target in _live_targets(settings):
        try:
            client = client_from_settings(target)
        except ValueError as error:
            print(error, file=sys.stderr)
            raise SystemExit(2) from None
        _base, key, model = endpoint_of(target)
        with TemporaryDirectory() as folder:
            try:
                path = run_live_eval(
                    client,
                    (target.provider, model),
                    Path(folder),
                    control=args.control == CONTROL_ON,
                    careless_owner=args.careless_owner,
                    case_ids=args.case,
                    secrets=[key] if key else [],
                    on_case=lambda name: print(f"case {name}", file=sys.stderr),
                )
            except LeakError as error:
                print(error, file=sys.stderr)
                raise SystemExit(1) from None
        print(path)


def _run_make_traces() -> None:
    from tempfile import TemporaryDirectory

    from agent_project.live_eval import LeakError
    from agent_project.trace_runs import make_traces

    settings = load_settings()
    try:
        client = client_from_settings(settings)
    except ValueError as error:
        print(error, file=sys.stderr)
        raise SystemExit(2) from None
    _base, key, model = endpoint_of(settings)
    with TemporaryDirectory() as folder:
        try:
            path = make_traces(
                client,
                (settings.provider, model),
                Path(folder),
                secrets=[key] if key else [],
            )
        except LeakError as error:
            print(error, file=sys.stderr)
            raise SystemExit(1) from None
    print(path)


def main() -> None:
    args = build_parser().parse_args()
    if args.mcp:
        from agent_project.mcp_server import main as run_mcp

        run_mcp()
        return
    if args.mcp_http:
        from agent_project.mcp_server import main_http

        main_http()
        return
    if args.demo:
        from agent_project.demo import run_demo_command

        raise SystemExit(run_demo_command(" ".join(args.demo)))
    if args.diagnose:
        from PySide6.QtGui import QGuiApplication

        from agent_project.gui.glass import diagnose_glass

        QGuiApplication.instance() or QGuiApplication([])
        print("\n".join(diagnose_glass(load_settings().translucency)))
        return
    if args.checkpoint_report:
        from agent_project.checkpoint_report import write_checkpoint_report

        print(write_checkpoint_report())
        return
    if args.vision_eval:
        from tempfile import TemporaryDirectory

        from agent_project.vision_eval import run_vision_eval

        with TemporaryDirectory() as folder:
            path = run_vision_eval(Path(folder))
        print(path)
        return
    if args.eval_live:
        _run_live_eval(args)
        return
    if args.make_traces:
        _run_make_traces()
        return
    if args.rag_eval or args.rag:
        from agent_project.rag.run import execute_rag

        def run_rag() -> None:
            rag_client = None
            if args.rag_mode == RAG_MODE_MODEL:
                rag_client = client_from_settings(load_settings())
            execute_rag(
                args.goal,
                eval_set=args.rag_eval,
                mode=args.rag_mode,
                client=rag_client,
            )

        execute(run_rag)
        return
    if args.tui:
        from agent_project.tui import run_tui

        run_tui(trace_path=args.trace)
        return
    if args.cli or args.goal:
        if not args.goal:
            print("Pass a goal with --cli.", file=sys.stderr)
            raise SystemExit(2)
        next_goal = _prompt_goal if sys.stdin.isatty() else None
        ask = _cli_confirm if sys.stdin.isatty() else None
        settings = load_settings()

        def action() -> None:
            run_goals(
                args.goal,
                client_from_settings(settings),
                store_from_settings(settings),
                trace_path=args.trace,
                attached_images=args.image,
                verbose=args.verbose,
                next_goal=next_goal,
                ask_confirm=ask,
            )

        execute(action)
        return

    from agent_project.gui.app import run_gui

    run_gui()


if __name__ == "__main__":
    main()
