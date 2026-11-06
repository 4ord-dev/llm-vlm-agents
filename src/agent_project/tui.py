"""Terminal UI for the desk assistant. Type a prompt when you are ready."""

import threading
import time
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

from textual import events
from textual.app import App, ComposeResult, SystemCommand
from textual.binding import Binding
from textual.command import SearchIcon
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.theme import Theme
from textual.widgets import (
    Button,
    Collapsible,
    Footer,
    Header,
    Input,
    OptionList,
    Rule,
    Static,
)
from textual.widgets.option_list import Option

from agent_project.agent import run_agent
from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    DEFAULT_TRACE_NAME,
    NEW_CHAT_TITLE,
    TRACES_DIR_NAME,
    TUI_FOLD_RESULT_LINES,
    TUI_INPUT_HEIGHT,
    TUI_SIDEBAR_WIDTH,
)
from agent_project.llm import OpenRouterClient
from agent_project.markdown_tui import render_reply
from agent_project.mounts import default_store
from agent_project.session import (
    apply_title,
    chat_has_content,
    delete_chat,
    empty_session,
    list_chats,
    load_chat,
    migrate_legacy_session,
    save_chat,
)
from agent_project.verbose import COST_FORMAT

_YES = frozenset({"y", "yes"})
_NO = frozenset({"n", "no"})
_COLLAPSED_SYMBOL = "▸"
_EXPANDED_SYMBOL = "▾"
_KIND_STEP = "step"
_KIND_ACTION = "action"
_KIND_COST = "cost"
_KIND_RESULT = "result"
_KIND_STOP = "stop"
_KIND_OWNER = "owner"
_PLACEHOLDER = "What's in my notes?"
_CONFIRM_PLACEHOLDER = "Type y or n"
_RENAME_PLACEHOLDER = "New name for this chat"
_DELETE_CHAT_PLACEHOLDER = "Delete this chat? type y or n"
_PROMPT_CONFIRM = "confirm"
_PROMPT_RENAME = "rename"
_PROMPT_DELETE_CHAT = "delete_chat"
_EMPTY_TEXT = "Ready. Type a prompt below. Click ▸ to open working details."

_DESK_THEME = Theme(
    name="desk-mono",
    primary="#ffffff",
    secondary="#c8c8c8",
    accent="#ffffff",
    warning="#f0c674",
    error="#ff7b72",
    success="#7ee787",
    foreground="#f5f5f5",
    background="#000000",
    surface="#111111",
    panel="#111111",
    dark=True,
    variables={
        "text-accent": "#ffffff",
        "text-primary": "#ffffff",
        "text-disabled": "#8a8a8a",
        "footer-background": "#000000",
        "footer-foreground": "#f0f0f0",
        "footer-key-foreground": "#ffffff",
        "footer-description-foreground": "#d2d2d2",
        "block-cursor-background": "#2a2a2a",
        "block-cursor-foreground": "#ffffff",
        "block-cursor-blurred-foreground": "#c8c8c8",
        "block-hover-background": "#1a1a1a",
        "input-selection-background": "#ffffff 25%",
    },
)


def _escape(text: str) -> str:
    return text.replace("[", "\\[")


def result_item_count(text: str) -> int:
    """Body lines in a stored result payload (name on the first line)."""
    if "\n" not in text:
        return 0
    return len([line for line in text.splitlines()[1:] if line.strip()])


def should_fold_result(text: str) -> bool:
    return result_item_count(text) >= TUI_FOLD_RESULT_LINES


def cost_detail_line(step_cost_usd: float, run_cost_usd: float) -> str:
    """Spell out both USD figures so the Worked title is not the only key."""
    return (
        f"this step {step_cost_usd:{COST_FORMAT}} USD · "
        f"total {run_cost_usd:{COST_FORMAT}} USD"
    )


class GoalInput(Input):
    """Prompt field. Wheel and page keys move the transcript, not this box."""

    BINDING_GROUP_TITLE = "Prompt"
    BINDINGS = [
        Binding("enter", "submit", "Run", show=True)
        if item.action == "submit"
        else replace(item, system=True, show=False)
        for item in Input.BINDINGS
    ]

    @property
    def allow_vertical_scroll(self) -> bool:
        return False

    @property
    def allow_horizontal_scroll(self) -> bool:
        return False

    def _on_mouse_scroll_up(self, event: events.MouseScrollUp) -> None:
        event.stop()
        self._scroll_transcript(up=True)

    def _on_mouse_scroll_down(self, event: events.MouseScrollDown) -> None:
        event.stop()
        self._scroll_transcript(up=False)

    def action_page_up(self) -> None:
        app = self.app
        if isinstance(app, DeskApp):
            app.action_chat_up()

    def action_page_down(self) -> None:
        app = self.app
        if isinstance(app, DeskApp):
            app.action_chat_down()

    def _scroll_transcript(self, *, up: bool) -> None:
        app = self.app
        if not isinstance(app, DeskApp):
            return
        box = app.query_one("#transcript", ChatScroll)
        if up:
            box.scroll_up(animate=False, immediate=True)
            return
        box.scroll_down(animate=False, immediate=True)


class ChatScroll(VerticalScroll, can_focus=True):
    """Transcript scroller. Follow the bottom until the owner leaves it."""

    def watch_scroll_y(self, old: float, new: float) -> None:
        super().watch_scroll_y(old, new)
        app = self.app
        if not isinstance(app, DeskApp):
            return
        app._follow_chat = self.is_vertical_scroll_end


class TuiReporter:
    """Push agent events onto the TUI from the worker thread."""

    def __init__(self, app: "DeskApp") -> None:
        self._app = app

    def report_context(
        self, step: int, cost_usd: float, messages: list[dict[str, Any]]
    ) -> None:
        del messages
        self._app.call_from_thread(self._app.show_step, step, cost_usd)

    def report_action(
        self, cost_usd: float, step_cost_usd: float, result: dict[str, Any]
    ) -> None:
        names = [call.get("name") or "tool" for call in result.get("tool_calls") or []]
        text = result.get("text") or ""
        self._app.call_from_thread(
            self._app.show_action, cost_usd, step_cost_usd, names, text
        )

    def report_tool(
        self,
        name: str,
        arguments: Any,
        observation: str,
        attached_image: str | None,
    ) -> None:
        del arguments
        self._app.call_from_thread(
            self._app.show_observation, name, observation, attached_image
        )

    def report_stop(self, reason: str, steps: int, cost_usd: float) -> None:
        self._app.call_from_thread(self._app.show_stop, reason, steps, cost_usd)


class RunTurn(Vertical):
    """One prompt and response, with folded working details."""

    def __init__(self, goal: str, *, snapshot: dict[str, Any] | None = None) -> None:
        super().__init__()
        self._goal = goal
        self._events: list[tuple[str, str]] = []
        self._tools: list[str] = []
        self._started = time.perf_counter()
        self._steps = 0
        self._cost_usd = 0.0
        self._elapsed_s = 0
        self._answer = ""
        self._cited: list[str] = []
        if snapshot:
            self._restore(snapshot)

    def compose(self) -> ComposeResult:
        yield Static(_escape(self._goal), markup=True, classes="prompt")
        yield Rule(line_style="solid", classes="turn-rule")
        with Collapsible(
            title="Working…",
            collapsed=True,
            collapsed_symbol=_COLLAPSED_SYMBOL,
            expanded_symbol=_EXPANDED_SYMBOL,
            classes="work-fold details",
        ):
            yield Vertical(classes="detail-list")
        yield Static("", classes="confirm hidden")
        yield Static("", markup=True, classes="answer hidden")

    def on_mount(self) -> None:
        self._rebuild_details()
        self._refresh_title()
        if self._answer:
            self.set_answer(self._answer, self._cited)

    def snapshot(self) -> dict[str, Any]:
        return {
            "goal": self._goal,
            "events": self._events,
            "tools": self._tools,
            "steps": self._steps,
            "cost_usd": self._cost_usd,
            "elapsed_s": self._elapsed(),
            "answer": self._answer,
            "cited": self._cited,
        }

    def add_tool(self, name: str) -> None:
        self._tools.append(name)

    def add_event(self, kind: str, text: str) -> None:
        self._events.append((kind, text))
        if self.is_mounted:
            self._mount_event(kind, text)

    def set_progress(self, step: int, cost_usd: float) -> None:
        self._steps = step
        self._cost_usd = cost_usd
        self._refresh_title()

    def note_cost(self, cost_usd: float) -> None:
        self._cost_usd = cost_usd
        self._refresh_title()

    def mark_done(self) -> None:
        self._elapsed_s = self._elapsed()
        self._refresh_title()

    def set_answer(self, answer: str, cited: list[str]) -> None:
        self._answer = answer
        self._cited = list(cited)
        cited_line = (
            f"\n[#8a8a8a]cited[/]  [#7a7a7a]{_escape(' · '.join(cited))}[/]"
            if cited
            else ""
        )
        box = self.query_one(".answer", Static)
        box.update(render_reply(answer) + cited_line)
        box.remove_class("hidden")

    def set_confirm(self, message: str) -> None:
        line = self.query_one(".confirm", Static)
        line.update(message)
        line.remove_class("hidden")

    def clear_confirm(self) -> None:
        line = self.query_one(".confirm", Static)
        line.update("")
        line.add_class("hidden")

    def _restore(self, snapshot: dict[str, Any]) -> None:
        self._events = [
            (str(kind), str(text)) for kind, text in snapshot.get("events") or []
        ]
        self._tools = [str(name) for name in snapshot.get("tools") or []]
        self._steps = int(snapshot.get("steps") or 0)
        self._cost_usd = float(snapshot.get("cost_usd") or 0)
        self._elapsed_s = int(snapshot.get("elapsed_s") or 0)
        self._answer = str(snapshot.get("answer") or "")
        self._cited = [str(item) for item in snapshot.get("cited") or []]

    def _elapsed(self) -> int:
        if self._elapsed_s:
            return self._elapsed_s
        return max(0, int(time.perf_counter() - self._started))

    def _refresh_title(self) -> None:
        tool_bit = ""
        if self._tools:
            unique = list(dict.fromkeys(self._tools))
            tool_bit = f" · {len(self._tools)} tools ({', '.join(unique)})"
        self.query_one(".work-fold", Collapsible).title = (
            f"Worked {self._elapsed()}s · {self._steps} steps · "
            f"{self._cost_usd:{COST_FORMAT}} USD{tool_bit}"
        )

    def _rebuild_details(self) -> None:
        box = self.query_one(".detail-list", Vertical)
        box.remove_children()
        if not self._events:
            box.mount(
                Static(
                    "[#666666]No working details yet.[/]",
                    markup=True,
                    classes="detail-empty",
                )
            )
            return
        widgets = []
        for kind, text in self._events:
            widgets.extend(self._widgets_for(kind, text))
        box.mount(*widgets)

    def _mount_event(self, kind: str, text: str) -> None:
        box = self.query_one(".detail-list", Vertical)
        empty = box.query(".detail-empty")
        if empty:
            empty.remove()
        box.mount(*self._widgets_for(kind, text))

    def _widgets_for(self, kind: str, text: str) -> list[Static | Collapsible]:
        if kind == _KIND_RESULT and should_fold_result(text):
            name, _, body = text.partition("\n")
            count = result_item_count(text)
            fold = Collapsible(
                Static(_escape(body), markup=True, classes="result-body"),
                title=f"{name} · {count} items",
                collapsed=True,
                collapsed_symbol=_COLLAPSED_SYMBOL,
                expanded_symbol=_EXPANDED_SYMBOL,
                classes="result-fold",
            )
            return [fold]
        return [
            Static(
                self._format_event(kind, text),
                markup=True,
                classes="detail-line",
            )
        ]

    def _format_event(self, kind: str, text: str) -> str:
        if kind == _KIND_STEP:
            return f"[#e8e8e8]{_escape(text)}[/]"
        if kind == _KIND_ACTION:
            return f"  [#e6e6e6]action[/]  [#9a9a9a]{_escape(text)}[/]"
        if kind == _KIND_COST:
            return f"  [#e6e6e6]cost[/]    [#8a8a8a]{_escape(text)}[/]"
        if kind == _KIND_RESULT:
            name, _, body = text.partition("\n")
            lines = [f"  [#e6e6e6]{_escape(name)}[/]"]
            for line in body.splitlines():
                lines.append(f"  [#8a8a8a]{_escape(line)}[/]")
            return "\n".join(lines)
        if kind == _KIND_STOP:
            return f"[#c0c0c0]{_escape(text)}[/]"
        if kind == _KIND_OWNER:
            return f"  [#e6e6e6]owner[/]   [#9a9a9a]{_escape(text)}[/]"
        return f"[#8d8d8d]{_escape(text)}[/]"


class DeskApp(App[None]):
    """Black-and-white chrome. Prompt / response chat with folded details."""

    TITLE = "Desk assistant"
    BINDING_GROUP_TITLE = "App"
    CSS = f"""
    Screen {{
        background: #000000;
        color: #f5f5f5;
        overflow: hidden;
    }}
    Header {{
        dock: top;
        height: 1;
        background: #000000;
        color: #f5f5f5;
        border-bottom: solid #2a2a2a;
        text-style: none;
    }}
    Footer {{
        dock: bottom;
        height: 1;
        background: #000000;
        color: #d0d0d0;
    }}
    #body {{
        height: 1fr;
        width: 1fr;
        layout: horizontal;
        overflow: hidden;
    }}
    #sidebar {{
        width: {TUI_SIDEBAR_WIDTH};
        min-width: {TUI_SIDEBAR_WIDTH};
        max-width: {TUI_SIDEBAR_WIDTH};
        height: 1fr;
        background: #0a0a0a;
        border-right: solid #2a2a2a;
        layout: vertical;
        overflow: hidden;
    }}
    #new-chat {{
        width: 1fr;
        height: 3;
        background: #1a1a1a;
        color: #ffffff;
        border: tall #c8c8c8;
        text-style: none;
        margin: 1 1 0 1;
    }}
    #new-chat:hover {{ background: #2a2a2a; color: #ffffff; }}
    #new-chat:focus {{ border: tall #ffffff; }}
    #chat-list {{
        height: 1fr;
        background: #0a0a0a;
        color: #d0d0d0;
        border: none;
        padding: 1 0;
        overflow-y: auto;
    }}
    #chat-list > .option-list--option {{ color: #d0d0d0; padding: 0 1; }}
    #chat-list > .option-list--option-highlighted {{
        background: #2a2a2a;
        color: #ffffff;
        text-style: none;
    }}
    #shell {{
        height: 1fr;
        width: 1fr;
        layout: vertical;
        overflow: hidden;
    }}
    #transcript {{
        height: 1fr;
        min-height: 4;
        background: #000000;
        overflow-x: hidden;
        overflow-y: scroll;
        scrollbar-color: #c0c0c0;
        scrollbar-background: #111111;
        scrollbar-size-vertical: 1;
    }}
    RunTurn {{ height: auto; width: 1fr; margin: 0 0 1 0; padding: 0; }}
    RunTurn > * {{ height: auto; width: 1fr; }}
    .prompt {{
        color: #ffffff;
        text-style: bold;
        padding: 1 1 0 1;
        height: auto;
    }}
    Rule.turn-rule {{
        color: #e8e8e8;
        height: 1;
        margin: 0 1;
        padding: 0;
    }}
    Collapsible {{
        background: #000000;
        padding: 0 1 0 1;
        border-top: none;
        height: auto;
    }}
    Contents {{ padding: 0 0 0 2; height: auto; }}
    CollapsibleTitle {{
        color: #b0b0b0;
        text-style: none;
        background: #000000;
        padding: 0 1;
        height: auto;
        width: 1fr;
    }}
    CollapsibleTitle:hover {{ color: #ffffff; background: #1a1a1a; }}
    CollapsibleTitle:focus {{ color: #ffffff; background: #222222; }}
    .detail-list {{ height: auto; width: 1fr; }}
    .detail-list > * {{ height: auto; width: 1fr; }}
    .detail-line {{ color: #b0b0b0; padding: 0; height: auto; }}
    .detail-empty {{ color: #666666; padding: 0; height: auto; }}
    Collapsible.result-fold {{
        padding: 0 0 0 2;
        margin: 0;
    }}
    Collapsible.result-fold CollapsibleTitle {{
        color: #c8c8c8;
        padding: 0;
    }}
    .result-body {{ color: #8a8a8a; padding: 0 0 0 1; height: auto; }}
    Collapsible.details {{ margin-bottom: 0; padding-bottom: 0; }}
    .answer {{ color: #7ee787; padding: 1 1 1 1; height: auto; }}
    .confirm {{ color: #f0c674; padding: 0 1; height: auto; }}
    .hidden {{ display: none; }}
    #empty {{ color: #c8c8c8; padding: 1; height: auto; }}
    #goal {{
        height: {TUI_INPUT_HEIGHT};
        min-height: {TUI_INPUT_HEIGHT};
        max-height: {TUI_INPUT_HEIGHT};
        width: 100%;
        dock: none;
        background: #000000;
        color: #ffffff;
        border: tall #ffffff;
        padding: 0 1;
        margin: 0;
        background-tint: 0%;
        overflow: hidden;
    }}
    #goal:focus {{
        border: tall #ffffff;
        background: #000000;
        background-tint: 0%;
    }}
    #goal > .input--placeholder {{ color: #8a8a8a; }}
    #goal > .input--cursor {{ background: #ffffff; color: #000000; }}
    CommandPalette {{ background: #000000 80%; color: #ffffff; }}
    CommandPalette > Vertical {{
        background: #141414;
        color: #ffffff;
    }}
    CommandPalette #--input {{
        border: hkey #ffffff;
        background: #141414;
        color: #ffffff;
    }}
    CommandPalette SearchIcon {{
        display: none;
        width: 0;
        margin: 0;
    }}
    CommandPalette OptionList {{ background: #141414; color: #ffffff; }}
    CommandPalette OptionList > .option-list--option-highlighted {{
        background: #2a2a2a;
        color: #ffffff;
        text-style: none;
    }}
    CommandPalette > .command-palette--highlight {{
        color: #ffffff;
        text-style: bold;
    }}
    HelpPanel {{
        background: #000000;
        color: #f5f5f5;
        width: 48;
        min-width: 42;
        max-width: 64;
        border-left: solid #4a4a4a;
        overflow-x: hidden;
        overflow-y: auto;
        padding: 0 1;
    }}
    HelpPanel KeyPanel {{
        background: #000000;
        color: #f0f0f0;
        split: initial;
        width: 1fr;
        min-width: 1;
        max-width: 100%;
        border-left: none;
        padding: 0;
        align: left top;
        overflow-y: auto;
    }}
    HelpPanel BindingsTable {{ width: 1fr; height: auto; }}
    HelpPanel KeyPanel > BindingsTable > .bindings-table--key {{
        color: #ffffff;
        text-style: none;
        padding: 0 1;
    }}
    HelpPanel KeyPanel > BindingsTable > .bindings-table--description {{
        color: #d2d2d2;
    }}
    HelpPanel KeyPanel > BindingsTable > .bindings-table--header {{
        color: #ffffff;
        text-style: none;
    }}
    HelpPanel KeyPanel > BindingsTable > .bindings-table--divider {{
        color: #3a3a3a;
    }}
    """
    BINDINGS = [
        Binding("escape", "quit", "Quit", show=True),
        Binding("ctrl+c", "quit", "Quit", show=False),
        Binding("ctrl+n", "new_chat", "New chat", show=True),
        Binding("ctrl+r", "rename_chat", "Rename", show=True),
        Binding("ctrl+shift+d", "delete_chat", "Delete chat", show=True),
        Binding("pageup", "chat_up", "Scroll up", show=True, priority=True),
        Binding("pagedown", "chat_down", "Scroll down", show=True, priority=True),
    ]

    def __init__(
        self,
        *,
        trace_path: Path | None = None,
        chats_root: Path | None = None,
    ) -> None:
        super().__init__()
        self._trace_path = trace_path or Path(TRACES_DIR_NAME) / DEFAULT_TRACE_NAME
        self._chats_root = chats_root
        self._session = empty_session()
        self._busy = False
        self._prompt_kind = None
        self._confirm_event = threading.Event()
        self._confirm_yes = False
        self._follow_chat = True
        self._messages: list[dict[str, Any]] = []
        self._gate = ConfirmationGate()
        self._client: OpenRouterClient | None = None
        self._store = default_store()
        self._turn: RunTurn | None = None
        self._turns: list[RunTurn] = []

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="body"):
            with Vertical(id="sidebar"):
                yield Button("New chat", id="new-chat")
                yield OptionList(id="chat-list")
            with Vertical(id="shell"):
                with ChatScroll(id="transcript"):
                    yield Static(_EMPTY_TEXT, id="empty")
                yield GoalInput(placeholder=_PLACEHOLDER, id="goal")
        yield Footer(compact=True)

    def on_mount(self) -> None:
        self.register_theme(_DESK_THEME)
        self.theme = "desk-mono"
        self.sub_title = NEW_CHAT_TITLE
        migrate_legacy_session(self._chats_root)
        self._refresh_sidebar()
        self.query_one("#goal", GoalInput).focus()

    def on_command_palette_opened(self) -> None:
        for icon in self.screen.query(SearchIcon):
            icon.display = False
            icon.icon = ""

    def get_system_commands(self, screen: Screen) -> Iterable[SystemCommand]:
        yield SystemCommand(
            "New chat",
            "Start a blank conversation",
            self.action_new_chat,
        )
        yield SystemCommand(
            "Rename chat",
            "Set a new title for the open chat",
            self.action_rename_chat,
        )
        yield SystemCommand(
            "Delete chat",
            "Remove the open chat after confirmation",
            self.action_delete_chat,
        )
        yield SystemCommand("Quit", "Leave the desk assistant", self.action_quit)
        if screen.query("HelpPanel"):
            yield SystemCommand(
                "Keys",
                "Hide the keys panel",
                self.action_hide_help_panel,
            )
        else:
            yield SystemCommand(
                "Keys",
                "Show keys for the focused widget",
                self.action_show_help_panel,
            )

    def on_input_submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        event.input.value = ""
        if self._prompt_kind == _PROMPT_CONFIRM:
            self._finish_confirm(text)
            return
        if self._prompt_kind == _PROMPT_RENAME:
            self._finish_rename(text)
            return
        if self._prompt_kind == _PROMPT_DELETE_CHAT:
            self._finish_delete_chat(text)
            return
        if self._busy or not text:
            return
        self._busy = True
        self._follow_chat = True
        self._start_turn(text)
        self.run_worker(lambda: self._run_goal(text), thread=True, exclusive=True)

    def action_quit(self) -> None:
        if self._prompt_kind == _PROMPT_CONFIRM:
            self._finish_confirm("n")
        self._persist_if_needed()
        self.exit()

    def action_new_chat(self) -> None:
        if self._busy or self._prompt_kind:
            return
        if self._is_blank_chat():
            return
        self._persist_if_needed()
        self._session = empty_session()
        self._reset_transcript()
        self._refresh_sidebar()

    def action_open_chat(self, session_id: str) -> None:
        if self._busy or self._prompt_kind:
            return
        if session_id == self._session.get("id") and self._turns:
            return
        self._persist_if_needed()
        loaded = load_chat(session_id, self._chats_root)
        if loaded is None:
            return
        self._show_loaded_chat(loaded)

    def action_chat_up(self) -> None:
        self.query_one("#transcript", ChatScroll).scroll_page_up(animate=False)
        self._sync_follow()

    def action_chat_down(self) -> None:
        self.query_one("#transcript", ChatScroll).scroll_page_down(animate=False)
        self._sync_follow()

    def action_rename_chat(self) -> None:
        if self._busy or self._prompt_kind:
            return
        self._prompt_kind = _PROMPT_RENAME
        field = self.query_one("#goal", GoalInput)
        field.placeholder = _RENAME_PLACEHOLDER
        field.value = str(self._session.get("title") or NEW_CHAT_TITLE)
        field.focus()

    def action_delete_chat(self) -> None:
        if self._busy or self._prompt_kind:
            return
        if self._is_blank_chat():
            return
        self._prompt_kind = _PROMPT_DELETE_CHAT
        field = self.query_one("#goal", GoalInput)
        field.placeholder = _DELETE_CHAT_PLACEHOLDER
        field.value = ""
        field.focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "new-chat":
            self.action_new_chat()

    def on_option_list_option_selected(
        self, event: OptionList.OptionSelected
    ) -> None:
        session_id = event.option.id
        if session_id:
            self.action_open_chat(session_id)

    def show_step(self, step: int, cost_usd: float) -> None:
        turn = self._turn
        if turn is None:
            return
        turn.set_progress(step, cost_usd)
        turn.add_event(_KIND_STEP, f"step {step}")
        self._scroll_chat()

    def show_action(
        self,
        cost_usd: float,
        step_cost_usd: float,
        names: list[str],
        text: str,
    ) -> None:
        turn = self._turn
        if turn is None:
            return
        turn.note_cost(cost_usd)
        if names:
            for name in names:
                turn.add_tool(name)
            turn.add_event(_KIND_ACTION, ", ".join(names))
        elif text:
            turn.add_event(_KIND_ACTION, "reply")
        turn.add_event(_KIND_COST, cost_detail_line(step_cost_usd, cost_usd))
        self._scroll_chat()

    def show_observation(
        self, name: str, observation: str, attached_image: str | None
    ) -> None:
        turn = self._turn
        if turn is None:
            return
        lines = observation.splitlines() or [""]
        if attached_image:
            lines.append(f"image {attached_image}")
        turn.add_event(_KIND_RESULT, name + "\n" + "\n".join(lines))
        self._scroll_chat()

    def show_stop(self, reason: str, steps: int, cost_usd: float) -> None:
        turn = self._turn
        if turn is None:
            return
        turn.set_progress(steps, cost_usd)
        turn.mark_done()
        turn.add_event(
            _KIND_STOP,
            f"stop  {reason}  ·  {cost_usd:{COST_FORMAT}} USD",
        )
        self._scroll_chat()

    def show_answer(self, answer: str, cited: list[str]) -> None:
        turn = self._turn
        if turn is None:
            return
        turn.set_answer(answer, cited)
        self._persist_if_needed()
        self._scroll_chat()

    def _scroll_chat(self) -> None:
        if not self._follow_chat:
            return
        self._jump_to_latest()
        self.call_after_refresh(self._jump_if_following)

    def _jump_to_latest(self) -> None:
        self.query_one("#transcript", ChatScroll).scroll_end(
            animate=False, immediate=True
        )

    def _jump_if_following(self) -> None:
        if self._follow_chat:
            self._jump_to_latest()

    def _sync_follow(self) -> None:
        box = self.query_one("#transcript", ChatScroll)
        self._follow_chat = box.is_vertical_scroll_end

    def _start_turn(self, goal: str) -> None:
        self._set_empty_visible(False)
        turn = RunTurn(goal)
        self._turn = turn
        self._turns.append(turn)
        self.query_one("#transcript", ChatScroll).mount(turn)
        self._scroll_chat()

    def _run_goal(self, goal: str) -> None:
        result = run_agent(
            goal,
            self._model(),
            self._store,
            trace_path=self._trace_path,
            messages=self._messages,
            gate=self._gate,
            ask_confirm=self._ask_confirm,
            reporter=TuiReporter(self),
        )
        self.call_from_thread(self.show_answer, result.answer, result.cited_paths)
        self.call_from_thread(self._mark_idle)

    def _model(self) -> OpenRouterClient:
        if self._client is None:
            self._client = OpenRouterClient()
        return self._client

    def _ask_confirm(self, action: str, path: str) -> bool:
        self._confirm_event.clear()
        self._confirm_yes = False
        self.call_from_thread(self._prompt_confirm, action, path)
        self._confirm_event.wait()
        return self._confirm_yes

    def _prompt_confirm(self, action: str, path: str) -> None:
        self._prompt_kind = _PROMPT_CONFIRM
        message = f"Confirm {action} on {path}?  type y or n"
        if self._turn is not None:
            self._turn.set_confirm(message)
        field = self.query_one("#goal", GoalInput)
        field.placeholder = _CONFIRM_PLACEHOLDER
        field.focus()
        self._follow_chat = True
        self._scroll_chat()

    def _finish_confirm(self, text: str) -> None:
        reply = text.casefold()
        self._confirm_yes = reply in _YES
        if reply not in _YES and reply not in _NO:
            self._confirm_yes = False
        self._clear_prompt()
        if self._turn is not None:
            self._turn.clear_confirm()
            decision = "allowed" if self._confirm_yes else "denied"
            self._turn.add_event(_KIND_OWNER, f"{decision} this delete")
        self._confirm_event.set()

    def _finish_rename(self, text: str) -> None:
        self._clear_prompt()
        if not apply_title(self._session, text):
            return
        self.sub_title = str(self._session["title"])
        if chat_has_content(self._session):
            save_chat(self._session, self._chats_root)
        self._refresh_sidebar()

    def _finish_delete_chat(self, text: str) -> None:
        reply = text.casefold()
        self._clear_prompt()
        if reply not in _YES:
            return
        session_id = str(self._session.get("id") or "")
        if session_id:
            delete_chat(session_id, self._chats_root)
        self._session = empty_session()
        self._reset_transcript()

    def _clear_prompt(self) -> None:
        self._prompt_kind = None
        field = self.query_one("#goal", GoalInput)
        field.placeholder = _PLACEHOLDER
        field.value = ""
        field.focus()

    def _mark_idle(self) -> None:
        self._busy = False
        self.query_one("#goal", GoalInput).focus()
        self._scroll_chat()

    def _persist_if_needed(self) -> None:
        self._session["messages"] = self._messages
        self._session["turns"] = [turn.snapshot() for turn in self._turns]
        if not chat_has_content(self._session):
            return
        save_chat(self._session, self._chats_root)
        self.sub_title = str(self._session.get("title") or NEW_CHAT_TITLE)
        self._refresh_sidebar()

    def _is_blank_chat(self) -> bool:
        return not chat_has_content(self._session) and not self._turns

    def _set_empty_visible(self, visible: bool) -> None:
        self.query_one("#empty", Static).display = visible

    def _clear_run_turns(self) -> None:
        box = self.query_one("#transcript", ChatScroll)
        for turn in list(box.query(RunTurn)):
            turn.remove()

    def _reset_transcript(self) -> None:
        self._messages = []
        self._turns = []
        self._turn = None
        self._follow_chat = True
        self._gate = ConfirmationGate()
        self.sub_title = NEW_CHAT_TITLE
        self._clear_run_turns()
        self._set_empty_visible(True)
        self.query_one("#goal", GoalInput).focus()
        self._refresh_sidebar()

    def _show_loaded_chat(self, loaded: dict[str, Any]) -> None:
        self._session = loaded
        self._messages = list(loaded.get("messages") or [])
        self._turns = []
        self._turn = None
        self._follow_chat = True
        self._gate = ConfirmationGate()
        self.sub_title = str(loaded.get("title") or NEW_CHAT_TITLE)
        self._clear_run_turns()
        box = self.query_one("#transcript", ChatScroll)
        turns = loaded.get("turns") or []
        if not turns:
            self._set_empty_visible(True)
            self.query_one("#goal", GoalInput).focus()
            self._refresh_sidebar()
            return
        self._set_empty_visible(False)
        for item in turns:
            if not isinstance(item, dict) or not item.get("goal"):
                continue
            turn = RunTurn(str(item["goal"]), snapshot=item)
            self._turns.append(turn)
            box.mount(turn)
            self._turn = turn
        self.query_one("#goal", GoalInput).focus()
        self._refresh_sidebar()
        self._scroll_chat()

    def _refresh_sidebar(self) -> None:
        if not self.is_mounted:
            return
        listing = self.query_one("#chat-list", OptionList)
        current = str(self._session.get("id") or "")
        listing.clear_options()
        highlight = None
        for index, chat in enumerate(list_chats(self._chats_root)):
            listing.add_option(Option(chat["title"], id=chat["id"]))
            if chat["id"] == current:
                highlight = index
        listing.highlighted = highlight


def run_tui(
    trace_path: Path | None = None, chats_root: Path | None = None
) -> None:
    DeskApp(trace_path=trace_path, chats_root=chats_root).run()
