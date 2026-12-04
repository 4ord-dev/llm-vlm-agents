"""In-app wizard for creating an Agentic workspace."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Static

from agent_project.native_dialog import pick_open_folder
from agent_project.workspace import (
    WorkspaceSpec,
    create_workspace,
    slug_virtual,
    validate_name,
    validate_spec,
    validate_workspace_dir,
)

_ROW_HOST = "host"
_ROW_VIRTUAL = "virtual"


@dataclass
class WorkspaceDraft:
    name: str = ""
    path: str = ""
    use_global: bool = False
    use_mounts: bool = False
    mounts: list[list[str]] = field(default_factory=list)
    selected_row: int = 0
    focus_field: str = _ROW_HOST


class WorkspaceStartScreen(ModalScreen[WorkspaceDraft | None]):
    """Name, folder, and global-management checkbox."""

    CSS = """
    WorkspaceStartScreen { align: center middle; }
    #wiz {
        width: 78;
        height: auto;
        max-height: 90%;
        background: #141414;
        border: solid #c8c8c8;
        padding: 1 1;
    }
    .wiz-title { text-style: bold; color: #ffffff; height: 1; }
    .wiz-hint { color: #8a8a8a; height: auto; }
    .row { height: 3; }
    .grow { width: 1fr; }
    .pick { width: 12; }
    #path-status { height: 1; color: #f0c674; }
    """

    def __init__(self, draft: WorkspaceDraft) -> None:
        super().__init__()
        self._draft = draft

    def compose(self) -> ComposeResult:
        with Vertical(id="wiz"):
            yield Static("New workspace", classes="wiz-title")
            yield Static("Name and folder", classes="wiz-hint")
            yield Input(
                value=self._draft.name,
                placeholder="Workspace name",
                id="ws-name",
            )
            with Horizontal(classes="row"):
                yield Input(
                    value=self._draft.path,
                    placeholder="Path to folder",
                    id="ws-path",
                    classes="grow",
                )
                yield Button("Select", id="ws-select", classes="pick")
            yield Static("", id="path-status")
            yield Checkbox(
                "Use global management scope",
                value=self._draft.use_global,
                id="ws-global",
            )
            with Horizontal(classes="row"):
                yield Button("Cancel", id="ws-cancel")
                yield Button("Continue", id="ws-continue", variant="primary")

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "ws-path":
            self._show_path(event.value)

    def on_mount(self) -> None:
        self._show_path(self._draft.path)
        self.query_one("#ws-name", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "ws-cancel":
            self.dismiss(None)
            return
        if event.button.id == "ws-select":
            folder = pick_open_folder("Workspace folder")
            self.refresh()
            if folder is not None:
                field = self.query_one("#ws-path", Input)
                field.value = str(folder)
                self._show_path(field.value)
            return
        if event.button.id != "ws-continue":
            return
        draft = self._capture()
        error = validate_name(draft.name) or validate_workspace_dir(draft.path)
        if error:
            self.query_one("#path-status", Static).update(error)
            return
        self.dismiss(draft)

    def _capture(self) -> WorkspaceDraft:
        self._draft.name = self.query_one("#ws-name", Input).value.strip()
        self._draft.path = self.query_one("#ws-path", Input).value.strip()
        self._draft.use_global = self.query_one("#ws-global", Checkbox).value
        return self._draft

    def _show_path(self, raw: str) -> None:
        error = validate_workspace_dir(raw) if raw.strip() else "Choose a folder."
        label = self.query_one("#path-status", Static)
        if error:
            label.update(error)
            return
        label.update("Folder exists.")


class WorkspaceMountsScreen(ModalScreen[tuple[str, WorkspaceDraft] | None]):
    """Mount table, back, and finish."""

    CSS = """
    WorkspaceMountsScreen { align: center middle; }
    #wiz {
        width: 90;
        height: 28;
        background: #141414;
        border: solid #c8c8c8;
        padding: 1 1;
    }
    .wiz-title { text-style: bold; color: #ffffff; height: 1; }
    #mount-table { height: 1fr; }
    .mount-row { height: 3; }
    .mount-row.selected { background: #2a2a2a; }
    .col { width: 1fr; }
    .row { height: 3; }
    """

    def __init__(self, draft: WorkspaceDraft) -> None:
        super().__init__()
        self._draft = draft

    def compose(self) -> ComposeResult:
        with Vertical(id="wiz"):
            yield Static("Workspace mounts", classes="wiz-title")
            yield Checkbox(
                "Use mounting points",
                value=self._draft.use_mounts,
                id="ws-use-mounts",
            )
            yield Label("Real path                          Virtual path")
            yield VerticalScroll(id="mount-table")
            with Horizontal(classes="row"):
                yield Button("Add", id="ws-add")
                yield Button("Remove", id="ws-remove")
            yield Static("", id="mount-status")
            with Horizontal(classes="row"):
                yield Button("Back", id="ws-back")
                yield Button("Finish", id="ws-finish", variant="primary")

    def on_mount(self) -> None:
        self._rebuild_rows()
        self._set_active(self._draft.use_mounts)

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        if event.checkbox.id == "ws-use-mounts":
            self._draft.use_mounts = event.value
            self._set_active(event.value)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "ws-back":
            self._capture_rows()
            self.dismiss(("back", self._draft))
            return
        if event.button.id == "ws-add":
            self._capture_rows()
            self._draft.mounts.append(["", ""])
            self._draft.selected_row = len(self._draft.mounts) - 1
            self._draft.focus_field = _ROW_HOST
            self._rebuild_rows()
            self._focus_cell()
            return
        if event.button.id == "ws-remove":
            self._capture_rows()
            if not self._draft.mounts:
                return
            index = min(self._draft.selected_row, len(self._draft.mounts) - 1)
            del self._draft.mounts[index]
            self._draft.selected_row = max(0, index - 1)
            self._rebuild_rows()
            return
        if event.button.id != "ws-finish":
            return
        self._capture_rows()
        spec = self._to_spec()
        error = validate_spec(spec)
        status = self.query_one("#mount-status", Static)
        if error:
            status.update(error)
            return
        try:
            create_workspace(spec)
        except ValueError as exc:
            status.update(str(exc))
            return
        self.dismiss(("finish", self._draft))

    def on_input_changed(self, event: Input.Changed) -> None:
        row = event.input
        if not row.id:
            return
        self._mark_selected(row.id)

    def _set_active(self, active: bool) -> None:
        self.query_one("#mount-table").disabled = not active
        self.query_one("#ws-add", Button).disabled = not active
        self.query_one("#ws-remove", Button).disabled = not active
        for cell in self.query(Input):
            if cell.id and cell.id.startswith("m-"):
                cell.disabled = not active

    def _rebuild_rows(self) -> None:
        table = self.query_one("#mount-table", VerticalScroll)
        table.remove_children()
        for index, pair in enumerate(self._draft.mounts):
            host, virtual = pair[0], pair[1] if len(pair) > 1 else ""
            row = Horizontal(classes="mount-row")
            if index == self._draft.selected_row:
                row.add_class("selected")
            host_input = Input(value=host, placeholder="Real path", id=f"m-{index}-h")
            virt_input = Input(
                value=virtual, placeholder="/project", id=f"m-{index}-v"
            )
            host_input.add_class("col")
            virt_input.add_class("col")
            table.mount(row)
            row.mount(host_input)
            row.mount(virt_input)

    def _focus_cell(self) -> None:
        index = self._draft.selected_row
        suffix = "h" if self._draft.focus_field == _ROW_HOST else "v"
        try:
            self.query_one(f"#m-{index}-{suffix}", Input).focus()
        except Exception:
            return

    def _mark_selected(self, widget_id: str) -> None:
        parts = widget_id.split("-")
        if len(parts) < 3:
            return
        try:
            self._draft.selected_row = int(parts[1])
        except ValueError:
            return
        self._draft.focus_field = _ROW_HOST if parts[2] == "h" else _ROW_VIRTUAL

    def _capture_rows(self) -> None:
        rows: list[list[str]] = []
        index = 0
        while True:
            try:
                host = self.query_one(f"#m-{index}-h", Input).value.strip()
                virtual = self.query_one(f"#m-{index}-v", Input).value.strip()
            except Exception:
                break
            rows.append([host, virtual])
            index += 1
        if rows:
            self._draft.mounts = rows

    def _to_spec(self) -> WorkspaceSpec:
        mounts = [
            (row[0], row[1] or slug_virtual(self._draft.name))
            for row in self._draft.mounts
            if row[0]
        ]
        return WorkspaceSpec(
            name=self._draft.name,
            workspace_dir=Path(self._draft.path),
            use_global_management=self._draft.use_global,
            use_mounting_points=self._draft.use_mounts,
            mounts=mounts,
        )
