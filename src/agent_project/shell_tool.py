"""run_shell: scoped, read-mostly programs inside mounted folders."""

import shutil
import subprocess
from pathlib import Path

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    ACTION_SHELL,
    SHELL_LOCALE,
    SHELL_MAX_OUTPUT_CHARS,
    SHELL_PATH,
    SHELL_TIMEOUT_S,
    SHELL_TRUNCATED_MARK,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_DENIED,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    STATUS_TIMEOUT,
)
from agent_project.mounts import Store
from agent_project.results import ToolObservation, observation
from agent_project.shell_policy import CONFIRM, DENY, INVALID, ShellPlan, plan_command


def run_shell(
    store: Store, command: str, cwd: str, gate: ConfirmationGate
) -> ToolObservation:
    """Run one command if the policy allows it, or after a real owner grant."""
    plan = plan_command(store, command, cwd)
    if plan.verdict == INVALID:
        return observation(STATUS_INVALID, plan.reason)
    if plan.verdict == DENY:
        return observation(STATUS_DENIED, plan.reason)
    needs_grant = plan.verdict == CONFIRM
    if needs_grant and not gate.is_granted(ACTION_SHELL, plan.subject):
        return observation(
            STATUS_CONFIRMATION_REQUIRED,
            "Python blocked this command until the owner confirms.",
            confirm_subject=plan.subject,
            command=plan.subject,
        )
    result = _execute(store, plan)
    if needs_grant:
        gate.deny(ACTION_SHELL, plan.subject)
    return result


def _execute(store: Store, plan: ShellPlan) -> ToolObservation:
    program = shutil.which(plan.argv[0], path=SHELL_PATH)
    if program is None:
        return observation(STATUS_NOT_FOUND, f"{plan.argv[0]} is not available.")
    host_cwd = plan.host_cwd or Path.cwd()
    env = {"PATH": SHELL_PATH, "LC_ALL": SHELL_LOCALE, "HOME": str(host_cwd)}
    try:
        done = subprocess.run(
            [program, *plan.argv[1:]],
            cwd=host_cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=SHELL_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return observation(
            STATUS_TIMEOUT, f"The command ran longer than {SHELL_TIMEOUT_S} s."
        )
    except OSError as error:
        return observation(
            STATUS_INVALID, f"Could not start the command: {error.strerror}."
        )
    raw = (done.stdout + done.stderr).decode("utf-8", errors="replace")
    text = _virtual_text(store, raw)
    truncated = len(text) > SHELL_MAX_OUTPUT_CHARS
    if truncated:
        text = text[:SHELL_MAX_OUTPUT_CHARS] + SHELL_TRUNCATED_MARK
    return observation(
        STATUS_OK,
        "Command finished.",
        command=plan.subject,
        exit_code=done.returncode,
        output=text,
        truncated=truncated,
    )


def _virtual_text(store: Store, text: str) -> str:
    """Show virtual paths only: host mount roots and the home folder are hidden."""
    mounts = sorted(
        store.iter_mounts(), key=lambda mount: len(str(mount.host_root)), reverse=True
    )
    for mount in mounts:
        text = text.replace(str(mount.host_root), mount.virtual_root)
    return text.replace(str(Path.home()), "~")
