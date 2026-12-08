"""Declarative widget spec: what the model may describe. No Qt, no Textual."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from agent_project.consts import (
    WIDGET_DEFAULT_GAP,
    WIDGET_KEY_NAMES,
    WIDGET_MAX_BUTTON_ACTIONS,
    WIDGET_MAX_CELL_TEMPLATE,
    WIDGET_MAX_CHILDREN,
    WIDGET_MAX_EXPR_CHARS,
    WIDGET_MAX_GAP,
    WIDGET_MAX_GRID_SIDE,
    WIDGET_MAX_IF_DEPTH,
    WIDGET_MAX_LIST_ITEMS,
    WIDGET_MAX_NODES,
    WIDGET_MAX_OPTIONS,
    WIDGET_MAX_SLIDER_STEPS,
    WIDGET_MAX_STATE_CELLS,
    WIDGET_MAX_STATE_KEYS,
    WIDGET_MAX_STRING_CHARS,
    WIDGET_MAX_TEXT_CHARS,
    WIDGET_MAX_TICK_MS,
    WIDGET_MAX_TITLE_CHARS,
    WIDGET_MIN_TICK_MS,
)

Scalar = int | float | str | bool
_Item = int | float | str | bool
StateValue = int | float | str | bool | list[_Item | list[_Item]]
ButtonStyle = Literal["primary", "secondary", "danger"]
_Expr = Annotated[str, Field(min_length=1, max_length=WIDGET_MAX_EXPR_CHARS)]
_Key = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[A-Za-z_]\w*$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class SetAction(_Strict):
    op: Literal["set"]
    key: _Key
    expr: _Expr


class AddAction(_Strict):
    op: Literal["add"]
    key: _Key
    expr: _Expr


class ToggleAction(_Strict):
    op: Literal["toggle"]
    key: _Key


class RandomIntAction(_Strict):
    op: Literal["random_int"]
    key: _Key
    lo: int
    hi: int


class AppendAction(_Strict):
    op: Literal["append"]
    key: _Key
    expr: _Expr


class ClearAction(_Strict):
    op: Literal["clear"]
    key: _Key


class PopAction(_Strict):
    op: Literal["pop"]
    key: _Key
    index: Literal[0, -1] = -1


class InsertAction(_Strict):
    op: Literal["insert"]
    key: _Key
    index: int = Field(default=0, ge=0, le=WIDGET_MAX_LIST_ITEMS)
    expr: _Expr


class RemoveAction(_Strict):
    op: Literal["remove"]
    key: _Key
    expr: _Expr


class StartTickAction(_Strict):
    op: Literal["start_tick"]


class StopTickAction(_Strict):
    op: Literal["stop_tick"]


class GameOverAction(_Strict):
    op: Literal["game_over"]
    text: Annotated[str, Field(max_length=WIDGET_MAX_STRING_CHARS)] = "Game over"


class MessageAction(_Strict):
    op: Literal["message"]
    text: Annotated[str, Field(max_length=WIDGET_MAX_STRING_CHARS)]


class IfAction(_Strict):
    op: Literal["if"]
    cond: _Expr
    then: list[Action] = Field(
        default_factory=list, max_length=WIDGET_MAX_BUTTON_ACTIONS
    )
    else_: list[Action] = Field(
        default_factory=list, alias="else", max_length=WIDGET_MAX_BUTTON_ACTIONS
    )


Action = Annotated[
    SetAction
    | AddAction
    | ToggleAction
    | RandomIntAction
    | AppendAction
    | ClearAction
    | PopAction
    | InsertAction
    | RemoveAction
    | StartTickAction
    | StopTickAction
    | GameOverAction
    | MessageAction
    | IfAction,
    Field(discriminator="op"),
]
_Actions = Annotated[list[Action], Field(max_length=WIDGET_MAX_BUTTON_ACTIONS)]


class HeadingNode(_Strict):
    type: Literal["heading"]
    text: Annotated[str, Field(max_length=WIDGET_MAX_STRING_CHARS)]


class TextNode(_Strict):
    type: Literal["text"]
    text: Annotated[str, Field(max_length=WIDGET_MAX_TEXT_CHARS)]


class ButtonNode(_Strict):
    type: Literal["button"]
    label: Annotated[str, Field(min_length=1, max_length=40)]
    on_click: _Actions = Field(default_factory=list)
    style: ButtonStyle = "secondary"


class InputNode(_Strict):
    type: Literal["input"]
    bind: _Key
    placeholder: Annotated[str, Field(max_length=60)] = ""
    on_submit: _Actions = Field(default_factory=list)


class SliderNode(_Strict):
    type: Literal["slider"]
    bind: _Key
    min: float = 0
    max: float = 100
    step: float = Field(default=1, gt=0)

    @model_validator(mode="after")
    def _ordered(self) -> SliderNode:
        if self.min >= self.max:
            raise ValueError("min must be less than max")
        if (self.max - self.min) / self.step > WIDGET_MAX_SLIDER_STEPS:
            raise ValueError(f"at most {WIDGET_MAX_SLIDER_STEPS} slider steps")
        return self


class ToggleNode(_Strict):
    type: Literal["toggle"]
    bind: _Key
    label: Annotated[str, Field(max_length=60)] = ""


class SelectNode(_Strict):
    type: Literal["select"]
    bind: _Key
    options: list[Annotated[str, Field(min_length=1, max_length=60)]] = Field(
        min_length=1, max_length=WIDGET_MAX_OPTIONS
    )


class ListNode(_Strict):
    type: Literal["list"]
    items: _Expr


class GridNode(_Strict):
    """A grid of cells. `canvas` is the same node without per-cell buttons."""

    type: Literal["grid", "canvas"]
    rows: int = Field(ge=1, le=WIDGET_MAX_GRID_SIDE)
    cols: int = Field(ge=1, le=WIDGET_MAX_GRID_SIDE)
    cell: Annotated[str, Field(max_length=WIDGET_MAX_CELL_TEMPLATE)] = ""
    cell_style: _Expr | None = None
    label: Annotated[str, Field(max_length=WIDGET_MAX_CELL_TEMPLATE)] = ""
    on_click: _Actions = Field(default_factory=list)

    @property
    def template(self) -> str:
        """The text template of one cell: `cell`, or `label` as the older name."""
        return self.cell or self.label


class ProgressNode(_Strict):
    type: Literal["progress"]
    value: _Expr
    max: float = Field(default=100, gt=0)


class DividerNode(_Strict):
    type: Literal["divider"]


class ColumnNode(_Strict):
    type: Literal["column"]
    children: list[Node] = Field(max_length=WIDGET_MAX_CHILDREN)
    gap: int = Field(default=WIDGET_DEFAULT_GAP, ge=0, le=WIDGET_MAX_GAP)


class RowNode(_Strict):
    type: Literal["row"]
    children: list[Node] = Field(max_length=WIDGET_MAX_CHILDREN)
    gap: int = Field(default=WIDGET_DEFAULT_GAP, ge=0, le=WIDGET_MAX_GAP)


Node = Annotated[
    ColumnNode
    | RowNode
    | HeadingNode
    | TextNode
    | ButtonNode
    | InputNode
    | SliderNode
    | ToggleNode
    | SelectNode
    | ListNode
    | GridNode
    | ProgressNode
    | DividerNode,
    Field(discriminator="type"),
]


class TickSpec(_Strict):
    """Run actions on a timer while `running` is true."""

    interval_ms: int = Field(ge=WIDGET_MIN_TICK_MS, le=WIDGET_MAX_TICK_MS)
    actions: _Actions
    running: _Expr = "true"


class WidgetSpec(_Strict):
    """A whole widget: its title, its state, one root node, and optional tick/keys."""

    title: Annotated[str, Field(max_length=WIDGET_MAX_TITLE_CHARS)] = "Widget"
    state: dict[_Key, StateValue] = Field(
        default_factory=dict, max_length=WIDGET_MAX_STATE_KEYS
    )
    root: Node
    tick: TickSpec | None = None
    keys: dict[str, _Actions] = Field(
        default_factory=dict, max_length=len(WIDGET_KEY_NAMES)
    )

    @field_validator("keys")
    @classmethod
    def _known_keys(cls, keys: dict[str, list[Action]]) -> dict[str, list[Action]]:
        for name in keys:
            if name not in WIDGET_KEY_NAMES:
                raise ValueError(f"unknown key {name}")
        return keys

    @field_validator("state")
    @classmethod
    def _small_values(cls, state: dict[str, StateValue]) -> dict[str, StateValue]:
        for key, value in state.items():
            if isinstance(value, str) and len(value) > WIDGET_MAX_STRING_CHARS:
                raise ValueError(f"{key}: text is too long")
            if isinstance(value, list) and len(value) > WIDGET_MAX_LIST_ITEMS:
                raise ValueError(f"{key}: list is too long")
        cells = sum(_cell_count(value) for value in state.values())
        if cells > WIDGET_MAX_STATE_CELLS:
            raise ValueError(f"state holds more than {WIDGET_MAX_STATE_CELLS} values")
        return state

    @model_validator(mode="after")
    def _limits(self) -> WidgetSpec:
        nodes = list(walk_nodes(self.root))
        if len(nodes) > WIDGET_MAX_NODES:
            raise ValueError(f"at most {WIDGET_MAX_NODES} nodes are allowed")
        lists = [actions for _path, node in nodes for actions in _action_lists(node)]
        lists.extend(self.keys.values())
        if self.tick is not None:
            lists.append(self.tick.actions)
        for actions in lists:
            if _if_depth(actions) > WIDGET_MAX_IF_DEPTH:
                raise ValueError(f"if is nested deeper than {WIDGET_MAX_IF_DEPTH}")
        return self


def _cell_count(value: StateValue) -> int:
    if isinstance(value, list):
        return sum(_cell_count(item) for item in value)
    return 1


def walk_nodes(node: Node, path: str = "root"):
    """Yield (path, node) depth-first. Paths look like root.children[2]."""
    yield path, node
    if isinstance(node, (ColumnNode, RowNode)):
        for index, child in enumerate(node.children):
            yield from walk_nodes(child, f"{path}.children[{index}]")


def _action_lists(node: Node) -> list[list[Action]]:
    if isinstance(node, ButtonNode | GridNode):
        return [node.on_click]
    if isinstance(node, InputNode):
        return [node.on_submit]
    return []


def _if_depth(actions: list[Action]) -> int:
    depth = 0
    for action in actions:
        if isinstance(action, IfAction):
            inner = max(_if_depth(action.then), _if_depth(action.else_))
            depth = max(depth, 1 + inner)
    return depth


for _model in (IfAction, ColumnNode, RowNode, TickSpec, WidgetSpec):
    _model.model_rebuild()
