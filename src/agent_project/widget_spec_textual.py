"""Textual rendering of a widget spec, for the TUI. Same runtime as the GUI."""

from collections.abc import Callable
from typing import Any

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widget import Widget
from textual.widgets import (
    Button,
    Checkbox,
    Input,
    ProgressBar,
    Rule,
    Select,
    Static,
)

from agent_project.consts import (
    WIDGET_CLICK_TO_PLAY,
    WIDGET_EMPTY_LIST_TEXT,
    WIDGET_TUI_CELL_COLORS,
    WIDGET_TUI_KEY_NAMES,
)
from agent_project.widget_check import validate_spec
from agent_project.widget_expr import ExprError
from agent_project.widget_runtime import WidgetError, WidgetRuntime
from agent_project.widget_spec import (
    ButtonNode,
    ColumnNode,
    DividerNode,
    GridNode,
    HeadingNode,
    InputNode,
    ListNode,
    Node,
    ProgressNode,
    RowNode,
    SelectNode,
    SliderNode,
    TextNode,
    ToggleNode,
)

_STEP_UP = "up"
_STEP_DOWN = "down"
_PROGRESS_TOTAL = 100


class SpecWidget(Vertical):
    """A live widget made of Textual controls, driven by a validated spec."""

    DEFAULT_CSS = """
    SpecWidget { height: auto; width: 1fr; }
    SpecWidget Vertical, SpecWidget Horizontal { height: auto; width: auto; }
    SpecWidget .spec-error { color: red; }
    SpecWidget .spec-hint { color: gray; }
    SpecWidget .spec-cell { width: 2; height: 1; margin-right: 0; }
    SpecWidget Input { width: 32; }
    SpecWidget Button { min-width: 5; }
    """

    def __init__(self, title: str, spec_data: dict[str, Any]) -> None:
        super().__init__()
        self.title = title
        self._spec_data = spec_data
        self._runtime: WidgetRuntime | None = None
        self._updaters: list[tuple[str, Callable[[], None]]] = []
        self._routes: dict[str, tuple[str, str]] = {}
        self._counter = 0
        self._keyed = (
            bool(spec_data.get("keys")) if isinstance(spec_data, dict) else False
        )

    @property
    def runtime(self) -> WidgetRuntime | None:
        return self._runtime

    def compose(self) -> ComposeResult:
        spec, errors = validate_spec(self._spec_data)
        if spec is None:
            yield Static(f"Widget failed: {'; '.join(errors)}", classes="spec-error")
            return
        self._runtime = WidgetRuntime(spec)
        self.can_focus = bool(spec.keys)
        if spec.keys:
            yield Static(WIDGET_CLICK_TO_PLAY, classes="spec-hint")
        yield self._build(spec.root, "root")

    def on_mount(self) -> None:
        if self._runtime is None:
            return
        self._refresh()
        tick = self._runtime.spec.tick
        if tick is not None:
            self.set_interval(tick.interval_ms / 1000, self._on_tick)

    def _on_tick(self) -> None:
        runtime = self._runtime
        if runtime is None or not self.display:
            return
        try:
            messages = runtime.tick()
        except WidgetError as error:
            self._fail(str(error))
            return
        self._refresh()
        for message in messages:
            self.app.notify(message)

    def on_click(self) -> None:
        if self.can_focus:
            self.focus()

    def on_key(self, event: events.Key) -> None:
        runtime = self._runtime
        if runtime is None or not runtime.spec.keys:
            return
        name = WIDGET_TUI_KEY_NAMES.get(event.key, event.key)
        if name not in runtime.spec.keys:
            return
        event.stop()
        try:
            messages = runtime.press(name)
        except WidgetError as error:
            self._fail(str(error))
            return
        self._refresh()
        for message in messages:
            self.app.notify(message)

    def _next_id(self, kind: str, path: str) -> str:
        self._counter += 1
        widget_id = f"spec{self._counter}"
        self._routes[widget_id] = (kind, path)
        return widget_id

    def _watch(self, path: str, update: Callable[[], None]) -> None:
        self._updaters.append((path, update))

    def _refresh(self) -> None:
        try:
            for path, update in self._updaters:
                try:
                    update()
                except WidgetError as error:
                    raise WidgetError(error.message, error.location or path) from error
                except ExprError as error:
                    raise WidgetError(str(error), path) from error
        except WidgetError as error:
            self._fail(str(error))

    def _fail(self, reason: str) -> None:
        self.mount(Static(f"Widget failed: {reason}", classes="spec-error"))

    def _send(self, path: str, event: str, value: object = None) -> None:
        if self._runtime is None:
            return
        try:
            messages = self._runtime.dispatch(path, event, value)
        except WidgetError as error:
            self._fail(str(error))
            return
        self._refresh()
        for message in messages:
            self.app.notify(message)

    def _live(self) -> WidgetRuntime:
        if self._runtime is None:
            raise WidgetError("The widget is not running.")
        return self._runtime

    def _build(self, node: Node, path: str) -> Widget:
        match node:
            case ColumnNode() | RowNode():
                return self._container(node, path)
            case HeadingNode() | TextNode():
                label = Static(classes="spec-heading" if node.type == "heading" else "")
                self._watch(path, lambda: label.update(self._live().render(node.text)))
                return label
            case ButtonNode():
                button = Button("", id=self._next_id("click", path))
                button.can_focus = not self._keyed
                self._watch(
                    path,
                    lambda: setattr(button, "label", self._live().render(node.label)),
                )
                return button
            case InputNode():
                return self._input(node, path)
            case SliderNode():
                return self._slider(node, path)
            case ToggleNode():
                return self._toggle(node, path)
            case SelectNode():
                return self._select(node, path)
            case ListNode():
                return self._list(node, path)
            case GridNode():
                return self._grid(node, path)
            case ProgressNode():
                return self._progress(node, path)
            case DividerNode():
                return Rule()
        raise WidgetError("Unsupported node.", path)

    def _container(self, node: ColumnNode | RowNode, path: str) -> Widget:
        kids = [
            self._build(child, f"{path}.children[{index}]")
            for index, child in enumerate(node.children)
        ]
        holder = Vertical(*kids) if isinstance(node, ColumnNode) else Horizontal(*kids)
        return holder

    def _input(self, node: InputNode, path: str) -> Widget:
        field = Input(placeholder=node.placeholder, id=self._next_id("input", path))

        def update() -> None:
            text = str(self._live().state[node.bind])
            if field.value != text:
                field.value = text

        self._watch(path, update)
        return field

    def _slider(self, node: SliderNode, path: str) -> Widget:
        readout = Static()
        down = Button("−", id=self._next_id(_STEP_DOWN, path))
        up = Button("+", id=self._next_id(_STEP_UP, path))

        def update() -> None:
            readout.update(f" {float(self._live().state[node.bind]):g} ")

        self._watch(path, update)
        return Horizontal(down, readout, up)

    def _toggle(self, node: ToggleNode, path: str) -> Widget:
        box = Checkbox(node.label, id=self._next_id("toggle", path))

        def update() -> None:
            value = bool(self._live().state[node.bind])
            if box.value != value:
                box.value = value

        self._watch(path, update)
        return box

    def _select(self, node: SelectNode, path: str) -> Widget:
        options = [(option, option) for option in node.options]
        select: Select[str] = Select(
            options, allow_blank=False, id=self._next_id("select", path)
        )

        def update() -> None:
            value = str(self._live().state[node.bind])
            if select.value != value:
                select.value = value

        self._watch(path, update)
        return select

    def _list(self, node: ListNode, path: str) -> Widget:
        label = Static()

        def update() -> None:
            items = self._live().value_of(node.items)
            if not isinstance(items, list):
                raise WidgetError("items must evaluate to a list.", path)
            label.update(
                "\n".join(f"• {item}" for item in items) or WIDGET_EMPTY_LIST_TEXT
            )

        self._watch(path, update)
        return label

    def _grid(self, node: GridNode, path: str) -> Widget:
        clickable = bool(node.on_click) and node.type == "grid"
        cells: dict[tuple[int, int], Button | Static] = {}
        rows: list[Widget] = []
        for row in range(node.rows):
            line: list[Widget] = []
            for col in range(node.cols):
                cell: Button | Static
                if clickable:
                    cell = Button("", id=self._next_id(f"cell:{row}:{col}", path))
                    cell.can_focus = not self._keyed
                else:
                    cell = Static("", classes="spec-cell")
                cells[(row, col)] = cell
                line.append(cell)
            rows.append(Horizontal(*line))

        def update() -> None:
            for (row, col), cell in cells.items():
                extra = {"r": row, "c": col}
                text = self._live().render(node.template, extra)
                style = (
                    str(self._live().value_of(node.cell_style, extra))
                    if node.cell_style
                    else "empty"
                )
                if isinstance(cell, Button):
                    cell.label = text
                else:
                    cell.update(text or " ")
                cell.styles.background = WIDGET_TUI_CELL_COLORS.get(style, "")

        self._watch(path, update)
        return Vertical(*rows)

    def _progress(self, node: ProgressNode, path: str) -> Widget:
        bar = ProgressBar(total=_PROGRESS_TOTAL, show_eta=False)

        def update() -> None:
            value = self._live().value_of(node.value)
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise WidgetError("value must evaluate to a number.", path)
            share = min(max(value / node.max, 0.0), 1.0)
            bar.update(progress=share * _PROGRESS_TOTAL)

        self._watch(path, update)
        return bar

    def on_button_pressed(self, event: Button.Pressed) -> None:
        route = self._routes.get(event.button.id or "")
        if route is None:
            return
        event.stop()
        kind, path = route
        if kind == "click":
            self._send(path, "click")
        elif kind.startswith("cell:"):
            _tag, row, col = kind.split(":")
            self._send(path, "click", (int(row), int(col)))
        else:
            self._step_slider(path, 1 if kind == _STEP_UP else -1)

    def _step_slider(self, path: str, direction: int) -> None:
        runtime = self._runtime
        node = runtime.nodes.get(path) if runtime else None
        if runtime is None or not isinstance(node, SliderNode):
            return
        value = float(runtime.state[node.bind]) + direction * node.step
        self._send(path, "change", min(max(value, node.min), node.max))

    def on_input_changed(self, event: Input.Changed) -> None:
        route = self._routes.get(event.input.id or "")
        if route is None or self._runtime is None:
            return
        event.stop()
        node = self._runtime.nodes.get(route[1])
        if (
            isinstance(node, InputNode)
            and event.value != self._runtime.state[node.bind]
        ):
            self._send(route[1], "change", event.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        route = self._routes.get(event.input.id or "")
        if route is None:
            return
        event.stop()
        self._send(route[1], "submit", event.value)

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        route = self._routes.get(event.checkbox.id or "")
        if route is None or self._runtime is None:
            return
        event.stop()
        node = self._runtime.nodes.get(route[1])
        if (
            isinstance(node, ToggleNode)
            and event.value != self._runtime.state[node.bind]
        ):
            self._send(route[1], "change", event.value)

    def on_select_changed(self, event: Select.Changed) -> None:
        route = self._routes.get(event.select.id or "")
        if route is None or self._runtime is None or not isinstance(event.value, str):
            return
        event.stop()
        node = self._runtime.nodes.get(route[1])
        if (
            isinstance(node, SelectNode)
            and event.value != self._runtime.state[node.bind]
        ):
            self._send(route[1], "change", event.value)
