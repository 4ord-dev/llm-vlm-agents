"""Hand a host file or folder to the desktop. Host paths stay in the UI."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from agent_project.open_targets import reveal_command


def open_host(host: Path) -> None:
    """Open a file or folder with the system default app (Finder for folders)."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(host)))


def reveal_host(host: Path) -> None:
    """Select the item in the file manager; elsewhere open its parent folder."""
    command = reveal_command(host)
    if command is None:
        open_host(host.parent)
        return
    subprocess.run(command, check=False)  # noqa: S603 - argument list, no shell
