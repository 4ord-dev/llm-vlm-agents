"""Native file dialogs for TUI. GUI uses Qt. Fail closed if a toolkit is missing."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

_IMAGE_TYPES = [
    ("Images", "*.png *.jpg *.jpeg *.webp *.gif"),
    ("All files", "*.*"),
]
_WORKSPACE_TYPES = [
    ("Agentic workspace", "*.agentic-workspace"),
    ("All files", "*.*"),
]
_DARWIN = "darwin"
_ASK_FOLDER = "askdirectory"


def pick_open_file(
    title: str,
    filetypes: list[tuple[str, str]] | None = None,
) -> Path | None:
    path = _ask("askopenfilename", title=title, filetypes=filetypes or _IMAGE_TYPES)
    return Path(path) if path else None


def pick_open_folder(title: str) -> Path | None:
    path = _ask(_ASK_FOLDER, title=title)
    return Path(path) if path else None


def pick_workspace_file(title: str) -> Path | None:
    return pick_open_file(title, _WORKSPACE_TYPES)


def pick_image_file(title: str) -> Path | None:
    return pick_open_file(title, _IMAGE_TYPES)


def _ask(kind: str, **kwargs: object) -> str:
    prompt = str(kwargs.get("title") or "")
    if sys.platform == _DARWIN:
        return _macos_choose(folder=kind == _ASK_FOLDER, prompt=prompt)
    return _ask_tk(kind, **kwargs)


def _macos_choose(*, folder: bool, prompt: str) -> str:
    quoted = json.dumps(prompt)
    verb = "choose folder" if folder else "choose file"
    source = (
        "try\n"
        f"    POSIX path of ({verb} with prompt {quoted})\n"
        "on error\n"
        '    return ""\n'
        "end try"
    )
    completed = subprocess.run(
        ["osascript", "-e", source],
        check=False,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _ask_tk(kind: str, **kwargs: object) -> str:
    root = None
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return ""
    try:
        root = tk.Tk()
        root.withdraw()
        try:
            root.wm_attributes("-topmost", True)
        except tk.TclError:
            pass
        picker = getattr(filedialog, kind)
        selected = picker(**kwargs)
    except Exception:
        return ""
    finally:
        if root is not None:
            try:
                root.update()
                root.destroy()
            except Exception:
                pass
    if not selected:
        return ""
    return str(selected)
