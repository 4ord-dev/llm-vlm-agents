"""Declarative widget spec: what the model may describe. No Qt, no Textual."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from agent_project.consts import (
    WIDGET_DEFAULT_GAP,
    WIDGET_MAX_BUTTON_ACTIONS,
    WIDGET_MAX_CHILDREN,
    WIDGET_MAX_EXPR_CHARS,
    WIDGET_MAX_GAP,
    WIDGET_MAX_GRID_SIDE,
    WIDGET_MAX_IF_DEPTH,
    WIDGET_MAX_LIST_ITEMS,
    WIDGET_MAX_NODES,
    WIDGET_MAX_OPTIONS,
    WIDGET_MAX_SLIDER_STEPS,
    WIDGET_MAX_STATE_KEYS,
    WIDGET_MAX_STRING_CHARS,
    WIDGET_MAX_TEXT_CHARS,
    WIDGET_MAX_TITLE_CHARS,
)

Scalar = int | float | str | bool
StateValue = int | float | str | bool | list[str | int | float]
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
    type: Literal["grid"]
    rows: int = Field(ge=1, le=WIDGET_MAX_GRID_SIDE)
    cols: int = Field(ge=1, le=WIDGET_MAX_GRID_SIDE)
    label: Annotated[str, Field(max_length=40)] = ""
    on_click: _Actions = Field(default_factory=list)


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


class WidgetSpec(_Strict):
    """A whole widget: its title, its state, and one root node."""

    title: Annotated[str, Field(max_length=WIDGET_MAX_TITLE_CHARS)] = "Widget"
    state: dict[_Key, StateValue] = Field(
        default_factory=dict, max_length=WIDGET_MAX_STATE_KEYS
    )
    root: Node

    @field_validator("state")
    @classmethod
    def _small_values(cls, state: dict[str, StateValue]) -> dict[str, StateValue]:
        for key, value in state.items():
            if isinstance(value, str) and len(value) > WIDGET_MAX_STRING_CHARS:
                raise ValueError(f"{key}: text is too long")
            if isinstance(value, list) and len(value) > WIDGET_MAX_LIST_ITEMS:
                raise ValueError(f"{key}: list is too long")
        return state

    @model_validator(mode="after")
    def _limits(self) -> WidgetSpec:
        nodes = list(walk_nodes(self.root))
        if len(nodes) > WIDGET_MAX_NODES:
            raise ValueError(f"at most {WIDGET_MAX_NODES} nodes are allowed")
        for _path, node in nodes:
            for actions in _action_lists(node):
                if _if_depth(actions) > WIDGET_MAX_IF_DEPTH:
                    raise ValueError(f"if is nested deeper than {WIDGET_MAX_IF_DEPTH}")
        return self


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


for _model in (IfAction, ColumnNode, RowNode, WidgetSpec):
    _model.model_rebuild()
