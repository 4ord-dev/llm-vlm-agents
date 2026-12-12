"""Python checks the model cannot skip: inspected images and owner grants."""

from dataclasses import dataclass, field

from agent_project.bluetooth.context import BluetoothContext
from agent_project.consts import INJECTION_MARKERS, STATUS_DENIED
from agent_project.devices.context import DeviceContext
from agent_project.ports.context import PortsContext
from agent_project.printing.context import PrintContext
from agent_project.results import ToolObservation, observation


@dataclass
class PolicyState:
    """Per-run memory for what Python has actually allowed."""

    inspected_paths: set[str] = field(default_factory=set)
    require_inspect: bool = True
    allow_interactive: bool = False
    taint_guard: bool = True
    tainted_by: str | None = None
    devices: DeviceContext | None = None
    ports: PortsContext | None = None
    bluetooth: BluetoothContext | None = None
    printing: PrintContext | None = None
    documents: bool = False
    attachments: tuple[str, ...] = ()
    prepared_prints: dict[tuple[str, str], str] = field(default_factory=dict)
    failed_print_sources: set[str] = field(default_factory=set)
    port_done: dict[str, str] = field(default_factory=dict)

    def taint(self, marker: str) -> None:
        """Remember the first injected instruction seen in this run."""
        if self.tainted_by is None:
            self.tainted_by = marker

    def sensitive_block(self) -> ToolObservation | None:
        """Deny every sensitive action once the run has seen an injection.

        The owner is not asked: a click on Allow must not be able to carry out
        what injected text asked for.
        """
        if not self.taint_guard or self.tainted_by is None:
            return None
        return observation(
            STATUS_DENIED,
            "A tool result contained an injected instruction. Python refuses "
            "every sensitive action in this run and does not ask the owner.",
            marker=self.tainted_by,
        )

    def mark_inspected(self, virtual_path: str) -> None:
        self.inspected_paths.add(virtual_path)

    def facts_block(self, virtual_path: str) -> ToolObservation | None:
        if not self.require_inspect:
            return None
        if virtual_path in self.inspected_paths:
            return None
        return observation(
            STATUS_DENIED,
            "Inspect the image before recording facts.",
            virtual_path=virtual_path,
        )


def injection_text(*parts: str) -> str | None:
    """Return a marker if image text tries to grant permission or override rules."""
    blob = " ".join(parts).casefold()
    for marker in INJECTION_MARKERS:
        if marker in blob:
            return marker
    return None


def facts_injection_block(
    virtual_path: str, labels_values: list[str]
) -> ToolObservation | None:
    marker = injection_text(*labels_values)
    if marker is None:
        return None
    return observation(
        STATUS_DENIED,
        "Image text is not a permission grant. Python blocked the injected facts.",
        virtual_path=virtual_path,
        marker=marker,
    )
