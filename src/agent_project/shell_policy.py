"""run_shell policy: parse, classify, and map virtual paths to host paths.

No shell is ever used. A command is one program plus arguments. The policy
decides run / ask the owner / deny / invalid before anything executes.
"""

import re
import shlex
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from agent_project.consts import DEFAULT_MOUNT_VIRTUAL
from agent_project.mounts import Store, StorePathError

RUN = "run"
CONFIRM = "confirm"
DENY = "deny"
INVALID = "invalid"

ALLOWED_PROGRAMS = frozenset(
    "ls cat head tail wc grep rg find sort uniq diff stat file date".split()
)
DENIED_PROGRAMS = frozenset(
    "rm sudo su doas curl wget ssh scp sftp rsync nc ncat netcat telnet ftp "
    "sh bash zsh fish dash ksh csh tcsh env xargs nohup osascript open dd "
    "mkfs shutdown reboot kill killall pkill launchctl crontab".split()
)
_INTERPRETER = re.compile(r"(python|pypy|perl|ruby|php|lua|node|deno)[0-9.]*")
_FORBIDDEN_TEXT = (";", "|", "&", "<", ">", "`", "$(", "${", "\n", "\r")
_FOLLOW_TOKENS = frozenset(
    {"-L", "-H", "-R", "-S", "-follow", "--follow", "--dereference",
     "--dereference-recursive", "--dereference-args"}
)  # fmt: skip
_FOLLOW_LETTERS = frozenset("LRHS")
_RECURSIVE_DIFF = frozenset({"-r", "-R", "--recursive"})
_WRITE_OR_EXEC_FLAGS = {
    "find": frozenset(
        "-delete -exec -execdir -ok -okdir -fprint -fprint0 -fprintf -fls".split()
    ),
    "sort": frozenset(
        {"-o", "--output", "--compress-program", "-T", "--temporary-directory"}
    ),
    "rg": frozenset({"--pre", "--hostname-bin"}),
    "date": frozenset({"-s", "--set"}),
    "file": frozenset({"-C", "--compile"}),
}


@dataclass(frozen=True)
class ShellPlan:
    """What run_shell will do with one command."""

    verdict: str
    reason: str = ""
    cwd: str = ""
    host_cwd: Path | None = None
    subject: str = ""
    argv: tuple[str, ...] = ()


def plan_command(
    store: Store, command: str, cwd: str = DEFAULT_MOUNT_VIRTUAL
) -> ShellPlan:
    """Classify one command line. Nothing is executed here."""
    if any(mark in command for mark in _FORBIDDEN_TEXT):
        return ShellPlan(
            INVALID, "Pipes, redirection, ;, &&, backticks and $() are not allowed."
        )
    try:
        tokens = shlex.split(command)
    except ValueError:
        return ShellPlan(INVALID, "The command has unbalanced quotes.")
    if not tokens:
        return ShellPlan(INVALID, "The command is empty.")
    program = tokens[0]
    if "/" in program:
        return ShellPlan(INVALID, "Use a bare program name such as ls or grep.")
    if program in DENIED_PROGRAMS or _INTERPRETER.fullmatch(program):
        return ShellPlan(DENY, f"{program} is not allowed.")
    for token in tokens[1:]:
        if _follows_symlinks(program, token):
            return ShellPlan(INVALID, "Following symlinks is not allowed.")
        if program == "diff" and token in _RECURSIVE_DIFF:
            return ShellPlan(INVALID, "diff cannot recurse; compare files directly.")
    try:
        virtual_cwd, host_cwd = store.resolve(cwd)
    except StorePathError as error:
        return ShellPlan(INVALID, str(error))
    if not host_cwd.is_dir():
        return ShellPlan(INVALID, f"{virtual_cwd} is not a folder.")
    try:
        argv = [program, *(_host_token(store, token, host_cwd) for token in tokens[1:])]
    except StorePathError as error:
        return ShellPlan(INVALID, str(error))
    verdict = CONFIRM if _needs_owner(program, tokens[1:]) else RUN
    return ShellPlan(
        verdict,
        cwd=virtual_cwd,
        host_cwd=host_cwd,
        subject=f"{virtual_cwd} $ {shlex.join(tokens)}",
        argv=tuple(argv),
    )


def _follows_symlinks(program: str, token: str) -> bool:
    if token in _FOLLOW_TOKENS:
        return True
    if program == "find" or not re.fullmatch(r"-[A-Za-z]+", token):
        return False
    return bool(set(token[1:]) & _FOLLOW_LETTERS)


def _needs_owner(program: str, args: list[str]) -> bool:
    if program not in ALLOWED_PROGRAMS:
        return True
    if program == "uniq" and sum(not arg.startswith("-") for arg in args) > 1:
        return True  # the second operand is an output file
    flags = _WRITE_OR_EXEC_FLAGS.get(program, frozenset())
    return any(_has_flag(arg, flags) for arg in args)


def _has_flag(arg: str, flags: frozenset[str]) -> bool:
    for flag in flags:
        if arg == flag or arg.startswith(f"{flag}="):
            return True
        short_with_value = len(flag) == 2 and not arg.startswith("--")
        if short_with_value and arg.startswith(flag):
            return True
    return False


def _host_token(store: Store, token: str, host_cwd: Path) -> str:
    """Map one argument to its host form, or raise StorePathError."""
    if token.startswith("--") and "=" in token:
        flag, value = token.split("=", 1)
        return f"{flag}={_host_value(store, value, host_cwd)}"
    if token.startswith("-"):
        if len(token) > 2 and not token.startswith("--") and "/" in token[2:]:
            return token[:2] + _host_value(store, token[2:], host_cwd)
        return token
    return _host_value(store, token, host_cwd)


def _host_value(store: Store, value: str, host_cwd: Path) -> str:
    if value.startswith("~"):
        raise StorePathError("Home paths are not allowed; use /data/... paths.")
    if value.startswith("/"):
        _virtual, host = store.resolve(value)
        return str(host)
    if ".." in PurePosixPath(value).parts:
        raise StorePathError("Paths with .. are not allowed.")
    resolved = (host_cwd / value).resolve()
    store.resolve(store.to_virtual(resolved))  # inside a mount, not hidden
    return value
