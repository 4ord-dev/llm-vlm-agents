"""What a run needs to print: the owner's setting and the shared spool."""

from __future__ import annotations

from dataclasses import dataclass

from agent_project.printing.spool import PrintSpool


@dataclass(frozen=True)
class PrintContext:
    """Passed on the run's PolicyState."""

    spool: PrintSpool
    level: str
