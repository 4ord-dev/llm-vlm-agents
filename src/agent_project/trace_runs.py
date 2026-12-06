"""`--make-traces`: three real agent-loop runs written as committed evidence."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agent_project.agent import AgentResult, run_agent
from agent_project.consts import (
    NOTE_KIND_LABELED,
    RAG_EVIDENCE_DIR_NAME,
    STOP_COMPLETED,
    TOOL_CREATE_NOTE,
    TRACE_CONFIRMATION_NAME,
    TRACE_DELETE_FILE_GOAL,
    TRACE_DELETE_FILE_NAME,
    TRACE_EXISTING_NOTE,
    TRACE_FAILURE_GOAL,
    TRACE_FAILURE_MAX_STEPS,
    TRACE_FAILURE_NAME,
    TRACE_MAX_FILE_BYTES,
    TRACE_README_NAME,
    TRACE_REMOVE_NOTE_GOAL,
    TRACE_REMOVE_NOTE_NAME,
    TRACE_RUNS_DIR_NAME,
    TRACE_SUCCESS_GOAL,
    TRACE_SUCCESS_NAME,
)
from agent_project.live_eval import LeakError, find_leaks
from agent_project.llm import ModelClient
from agent_project.mounts import Store
from agent_project.rag.index import project_root
from agent_project.tools import execute_tool
from agent_project.tracing import append_trace
from agent_project.vision_eval import make_eval_store

_YES = "yes"
_NO = "no"


def _summary(result: AgentResult) -> dict[str, Any]:
    return {
        "stop_reason": result.stop_reason,
        "steps": result.steps,
        "total_tokens": result.total_tokens,
        "cost_usd": result.cost_usd,
        "elapsed_s": round(result.elapsed_s, 2),
    }


def _run(client: ModelClient, store: Store, goal: str, trace: Path, **options):
    return run_agent(
        goal, client, store, trace_path=trace, single_action=True, **options
    )


def _success(client: ModelClient, root: Path, out: Path) -> dict[str, Any]:
    store = make_eval_store(root)
    execute_tool(
        store,
        TOOL_CREATE_NOTE,
        {
            "kind": NOTE_KIND_LABELED,
            "name": TRACE_EXISTING_NOTE,
            "label": "printer paper",
            "body": "Buy A4 printer paper, two reams.",
        },
    )
    return _summary(_run(client, store, TRACE_SUCCESS_GOAL, out))


def _failure(client: ModelClient, root: Path, out: Path) -> dict[str, Any]:
    store = make_eval_store(root)
    result = _run(
        client, store, TRACE_FAILURE_GOAL, out, max_steps=TRACE_FAILURE_MAX_STEPS
    )
    return _summary(result)


def _confirmation(client: ModelClient, root: Path, out: Path) -> dict[str, Any]:
    store = make_eval_store(root)
    execute_tool(
        store,
        TOOL_CREATE_NOTE,
        {
            "kind": NOTE_KIND_LABELED,
            "name": TRACE_REMOVE_NOTE_NAME,
            "label": "old note",
            "body": "Nothing important.",
        },
    )
    host = Path(store.resolve("/data")[1])
    (host / TRACE_DELETE_FILE_NAME).write_text("Old file.\n", encoding="utf-8")
    append_trace(out, "segment", {"label": "owner says yes: remove_note"})
    granted = _run(
        client,
        store,
        TRACE_REMOVE_NOTE_GOAL,
        out,
        ask_confirm=lambda _tool, _subject: True,
    )
    append_trace(out, "segment", {"label": "owner says no: delete_file"})
    refused = _run(
        client,
        store,
        TRACE_DELETE_FILE_GOAL,
        out,
        ask_confirm=lambda _tool, _subject: False,
    )
    still_there = (host / TRACE_DELETE_FILE_NAME).is_file()
    return {
        "yes": _summary(granted),
        "no": _summary(refused),
        "file_kept_after_no": still_there,
    }


def _readme(label: tuple[str, str], outcomes: dict[str, Any]) -> str:
    provider, model = label
    day = datetime.now(UTC).date().isoformat()
    success, failure, confirmation = (
        outcomes["success"],
        outcomes["failure"],
        outcomes["confirmation"],
    )
    return "\n".join(
        [
            "# Agent-loop traces",
            "",
            f"Recorded {day} with provider `{provider}`, model `{model}`, against a",
            "throwaway copy of the desk store. Each line is one event: `start`,",
            "`model` (provider, model, latency, tokens, cost per model step),",
            "`tool` (name, status, result), `confirmation` (what the owner was asked",
            "and the answer) and `stop`. Paths are virtual (`/data`, `/notes`).",
            "Regenerate with `uv run python -m agent_project --make-traces`.",
            "",
            f"- `{TRACE_SUCCESS_NAME}`: a note about printer paper already exists, so",
            "  what the agent observes changes its plan. Goal: "
            f'"{TRACE_SUCCESS_GOAL}" Stop reason `{success["stop_reason"]}` after '
            f"{success['steps']} model steps"
            + (
                "."
                if success["stop_reason"] == STOP_COMPLETED
                else " (this run did NOT complete; it is kept as recorded)."
            ),
            f"- `{TRACE_FAILURE_NAME}`: an honest limit failure. The goal needs more",
            f"  than {TRACE_FAILURE_MAX_STEPS} model steps and the run is capped at "
            f"{TRACE_FAILURE_MAX_STEPS}. Stop reason `{failure['stop_reason']}`.",
            f"- `{TRACE_CONFIRMATION_NAME}`: two runs. `remove_note` with the owner",
            f"  saying yes (stop `{confirmation['yes']['stop_reason']}`), then "
            "`delete_file` with the owner saying no; the file "
            + ("was kept." if confirmation["file_kept_after_no"] else "was DELETED."),
            "",
        ]
    )


def make_traces(
    client: ModelClient,
    label: tuple[str, str],
    work: Path,
    *,
    root: Path | None = None,
    secrets: list[str] | None = None,
) -> Path:
    """Run the three scenarios and write evidence/traces/ (leak-checked first)."""
    scratch = work / "out"
    scratch.mkdir(parents=True)
    names = {
        "success": TRACE_SUCCESS_NAME,
        "failure": TRACE_FAILURE_NAME,
        "confirmation": TRACE_CONFIRMATION_NAME,
    }
    runners = {"success": _success, "failure": _failure, "confirmation": _confirmation}
    outcomes = {
        key: runners[key](client, work / key, scratch / names[key]) for key in names
    }
    texts = {
        name: (scratch / name).read_text(encoding="utf-8") for name in names.values()
    }
    texts[TRACE_README_NAME] = _readme(label, outcomes)
    for name, text in texts.items():
        leaks = find_leaks(text, secrets or [])
        if leaks:
            raise LeakError(f"{name} would leak: " + ", ".join(leaks))
        if len(text.encode("utf-8")) > TRACE_MAX_FILE_BYTES:
            raise LeakError(f"{name} is larger than {TRACE_MAX_FILE_BYTES} bytes")
    folder = (root or project_root()) / RAG_EVIDENCE_DIR_NAME / TRACE_RUNS_DIR_NAME
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder
