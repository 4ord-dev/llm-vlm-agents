"""Terminal UI for the desk assistant. Type a prompt when you are ready."""

import json
import time
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from rich.text import Text
from textual import events
from textual.actions import SkipAction
from textual.app import App, ComposeResult, SystemCommand
from textual.binding import Binding
from textual.command import SearchIcon
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.css.query import NoMatches
from textual.screen import Screen
from textual.theme import Theme
from textual.widgets import (
    Button,
    Collapsible,
    Footer,
    Input,
    OptionList,
    Rule,
    Static,
)
from textual.widgets.option_list import Option

from agent_project.agent import AgentResult
from agent_project.attachments import import_host_image, resolve_typed_image
from agent_project.chat_controller import ChatController, ChatListener
from agent_project.consts import (
    APP_NAME,
    CHAT_TITLE_CHARS,
    DAYS_PER_WEEK,
    ERROR_SETTINGS_HINT,
    GUI_LOOK_AT_ATTACHED,
    HOURS_PER_DAY,
    MAX_INTERACTIVE_PER_TURN,
    MINUTES_PER_HOUR,
    NEW_CHAT_TITLE,
    SECONDS_PER_MINUTE,
    SIDEBAR_AGE_TICK_SECONDS,
    TENTHS_PER_SECOND,
    TOOL_PRINT_DOCUMENT,
    TOOL_SHOW_INTERACTIVE,
    TOOL_SHOW_WIDGET,
    TUI_ATTACH_WIDTH,
    TUI_FOLD_RESULT_LINES,
    TUI_INPUT_HEIGHT,
    TUI_MENU_ITEM_MIN_WIDTH,
    TUI_MENUBAR_HEIGHT,
    TUI_SIDEBAR_WIDTH,
    VOICE_OFF_MESSAGE,
    VOICE_ON_MESSAGE,
    WORKED_MS_PER_SECOND,
    WORKED_MS_PER_TENTH,
    WORKED_MS_ROUND_HALF,
    WORKED_TICK_SECONDS,
)
from agent_project.errors import is_settings_problem
from agent_project.interactive import InteractiveView, interactive_request
from agent_project.markdown_tui import render_reply
from agent_project.mcp_catalog import catalog_override, use_catalog
from agent_project.mcp_service import desk_service
from agent_project.mounts import StorePathError
from agent_project.native_dialog import pick_image_file, pick_workspace_file
from agent_project.printing.spool import describe_job
from agent_project.scope import RuntimeScope, global_scope
from agent_project.session import (
    apply_title,
    chat_has_content,
    delete_chat,
    list_chats,
    load_chat,
    migrate_legacy_session,
    note_prompt,
    save_chat,
)
from agent_project.settings import (
    AppSettings,
    load_settings,
)
from agent_project.settings_tui import SettingsScreen
from agent_project.status_line import format_status
from agent_project.tui_menu import PopupMenu
from agent_project.tui_workspace import (
    WorkspaceDraft,
    WorkspaceMountsScreen,
    WorkspaceStartScreen,
)
from agent_project.verbose import COST_FORMAT
from agent_project.voice import Speaker, VoiceUnavailable, make_speaker
from agent_project.widget_check import widget_request
from agent_project.widget_spec_textual import SpecWidget
from agent_project.workspace import load_workspace, window_title, workspace_file_path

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
_STOP_HINT = " · Esc stops"
_SPEAK_COMMAND = "/speak"
_STOPPING_HINT = " · stopping… Esc again quits"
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


def worked_seconds_label(elapsed: float) -> str:
    """Seconds with one decimal. 1.17s is shown as 1.1s."""
    millis = int(max(0.0, elapsed) * WORKED_MS_PER_SECOND + WORKED_MS_ROUND_HALF)
    tenths = millis // WORKED_MS_PER_TENTH
    whole, tenth = divmod(tenths, TENTHS_PER_SECOND)
    return f"{whole}.{tenth}s"


def format_worked(elapsed: float, steps: int, cost_usd: float, tool_bit: str) -> str:
    """Title for the working fold. One decimal place, updated every tenth."""
    return (
        f"Worked {worked_seconds_label(elapsed)} · {steps} steps · "
        f"{cost_usd:{COST_FORMAT}} USD{tool_bit}"
    )


def chat_list_prompt(title: str, prompted_at: str, *, current: bool) -> Text:
    """Two lines: a clipped title, then how long since the last prompt."""
    row = Text()
    title_style = "bold #ffffff" if current else "#e6e6e6"
    row.append(_clip_title(title), style=title_style)
    row.append("\n")
    row.append(_chat_when(prompted_at) or " ", style="#7a7a7a")
    return row


def _clip_title(title: str) -> str:
    flat = " ".join(title.split())
    if len(flat) <= CHAT_TITLE_CHARS:
        return flat
    return flat[: CHAT_TITLE_CHARS - 1] + "…"


def _chat_when(prompted_at: str) -> str:
    text = prompted_at.strip()
    if not text:
        return ""
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return ""
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    elapsed = (datetime.now(UTC) - stamp.astimezone(UTC)).total_seconds()
    if elapsed < SECONDS_PER_MINUTE:
        return "now"
    minutes = int(elapsed) // SECONDS_PER_MINUTE
    if minutes < MINUTES_PER_HOUR:
        return f"{minutes}m"
    hours = minutes // MINUTES_PER_HOUR
    if hours < HOURS_PER_DAY:
        return f"{hours}h"
    days = hours // HOURS_PER_DAY
    if days < DAYS_PER_WEEK:
        return f"{days}d"
    return stamp.astimezone().strftime("%d %b")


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

    def on_key(self, event: events.Key) -> None:
        """Typing while the transcript has focus goes to the prompt (r retries)."""
        app = self.app
        if not isinstance(app, DeskApp) or not event.is_printable:
            return
        if event.key == "r" and app._failed:
            return
        field = app.query_one("#goal", GoalInput)
        field.focus()
        field.insert_text_at_cursor(event.character or "")
        event.stop()

    def watch_scroll_y(self, old: float, new: float) -> None:
        super().watch_scroll_y(old, new)
        app = self.app
        if not isinstance(app, DeskApp):
            return
        app._follow_chat = self.is_vertical_scroll_end


class TuiListener(ChatListener):
    """Push chat events onto the TUI from the worker thread."""

    def __init__(self, app: "DeskApp") -> None:
        self._app = app

    def on_step(self, step: int, cost_usd: float) -> None:
        self._app.call_from_thread(self._app.show_step, step, cost_usd)

    def on_action(
        self,
        cost_usd: float,
        step_cost_usd: float,
        tool_names: list[str],
        text: str,
        total_tokens: int,
    ) -> None:
        self._app.call_from_thread(self._app.note_tokens, total_tokens)
        self._app.call_from_thread(
            self._app.show_action, cost_usd, step_cost_usd, tool_names, text
        )

    def on_tool(
        self,
        name: str,
        arguments: Any,
        observation: str,
        attached_image: str | None,
    ) -> None:
        self._app.call_from_thread(
            self._app.show_observation, name, observation, attached_image
        )
        if name == TOOL_SHOW_WIDGET:
            self._app.call_from_thread(self._app.show_widget, observation, arguments)
        if name == TOOL_SHOW_INTERACTIVE:
            self._app.call_from_thread(
                self._app.show_interactive, observation, arguments
            )

    def on_confirm(self, action: str, path: str, goal: str) -> None:
        self._app.call_from_thread(self._app._prompt_confirm, action, path)

    def on_answer(self, result: AgentResult) -> None:
        self._app.call_from_thread(self._app.finish_turn, result)

    def on_cancelled(self, result: AgentResult) -> None:
        self._app.call_from_thread(self._app.finish_turn, result)

    def on_error(self, error: Exception) -> None:
        self._app.call_from_thread(self._app.fail_turn, error)


class RunTurn(Vertical):
    """One prompt and response, with folded working details."""

    def __init__(
        self,
        goal: str,
        *,
        attachments: list[str] | None = None,
        snapshot: dict[str, Any] | None = None,
    ) -> None:
        super().__init__()
        self._goal = goal
        self._attachments = list(attachments or [])
        self._events: list[tuple[str, str]] = []
        self._tools: list[str] = []
        self._started = time.perf_counter()
        self._steps = 0
        self._cost_usd = 0.0
        self._elapsed_s = 0.0
        # Not named _running: MessagePump uses that for its own loop.
        self._clock_on = snapshot is None
        self._timer = None
        self._answer = ""
        self._cited: list[str] = []
        self._image_fields: list[str] = []
        self._interactive: list[dict[str, Any]] = []
        if snapshot:
            self._restore(snapshot)

    def compose(self) -> ComposeResult:
        if self._attachments:
            yield Static(
                "Attached: " + " · ".join(self._attachments),
                markup=False,
                classes="prompt-attach",
            )
        yield Static(_escape(self._goal), markup=True, classes="prompt")
        yield Rule(line_style="solid", classes="turn-rule")
        with Collapsible(
            title=self._worked_title(),
            collapsed=True,
            collapsed_symbol=_COLLAPSED_SYMBOL,
            expanded_symbol=_EXPANDED_SYMBOL,
            classes="work-fold details",
        ):
            yield Vertical(classes="detail-list")
        yield Static("", classes="confirm hidden")
        yield Static("", markup=True, classes="answer hidden")
        yield Vertical(classes="interactive-slot")

    def on_mount(self) -> None:
        self._rebuild_details()
        self._refresh_title()
        if self._answer:
            self.set_answer(self._answer, self._cited, self._image_fields)
        self._mount_saved_interactives()
        if self._clock_on:
            self._timer = self.set_interval(WORKED_TICK_SECONDS, self._refresh_title)
        else:
            self.call_after_refresh(self._refresh_title)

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
            "image_fields": self._image_fields,
            "interactive": list(self._interactive),
            "attachments": list(self._attachments),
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
        self._elapsed_s = max(0.0, time.perf_counter() - self._started)
        self._clock_on = False
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        if self.is_mounted:
            self._refresh_title()

    def set_answer(
        self, answer: str, cited: list[str], image_fields: list[str] | None = None
    ) -> None:
        self._answer = answer
        self._cited = list(cited)
        self._image_fields = list(image_fields or [])
        lines = ""
        if cited:
            lines += f"\n[#8a8a8a]cited[/]  [#7a7a7a]{_escape(' · '.join(cited))}[/]"
        if self._image_fields:
            fields = _escape(" · ".join(self._image_fields))
            lines += f"\n[#8a8a8a]fields[/]  [#7a7a7a]{fields}[/]"
        box = self.query_one(".answer", Static)
        box.update(render_reply(answer) + lines)
        box.remove_class("hidden")

    def set_error(self, message: str, settings_hint: bool) -> None:
        """Friendly failure panel; kept as the turn's answer text."""
        self._answer = message
        lines = [f"[#ff7b72]error[/]  {_escape(message)}"]
        if settings_hint:
            lines.append(f"[#9a9a9a]{_escape(ERROR_SETTINGS_HINT)}[/]")
        lines.append("[#9a9a9a]Press r to retry.[/]")
        box = self.query_one(".answer", Static)
        box.update("\n".join(lines))
        box.remove_class("hidden")

    def set_confirm(self, message: str) -> None:
        line = self.query_one(".confirm", Static)
        line.update(message)
        line.remove_class("hidden")

    def clear_confirm(self) -> None:
        line = self.query_one(".confirm", Static)
        line.update("")
        line.add_class("hidden")

    def add_widget(self, title: str, spec: dict[str, Any]) -> None:
        if len(self._interactive) >= MAX_INTERACTIVE_PER_TURN:
            return
        self._interactive.append({"title": title, "spec": spec})
        if self.is_mounted:
            self.query_one(".interactive-slot", Vertical).mount(SpecWidget(title, spec))

    def add_interactive(self, title: str, code: str) -> None:
        if len(self._interactive) >= MAX_INTERACTIVE_PER_TURN:
            return
        self._interactive.append({"title": title, "code": code})
        if self.is_mounted:
            self.query_one(".interactive-slot", Vertical).mount(
                InteractiveView(title, code)
            )

    def _mount_saved_interactives(self) -> None:
        slot = self.query_one(".interactive-slot", Vertical)
        if slot.children:
            return
        for item in self._interactive:
            if isinstance(item.get("spec"), dict):
                slot.mount(SpecWidget(item["title"], item["spec"]))
                continue
            slot.mount(InteractiveView(item["title"], item["code"]))

    def _restore(self, snapshot: dict[str, Any]) -> None:
        self._events = [
            (str(kind), str(text)) for kind, text in snapshot.get("events") or []
        ]
        self._tools = [str(name) for name in snapshot.get("tools") or []]
        self._steps = int(snapshot.get("steps") or 0)
        self._cost_usd = float(snapshot.get("cost_usd") or 0)
        self._elapsed_s = float(snapshot.get("elapsed_s") or 0)
        self._answer = str(snapshot.get("answer") or "")
        self._cited = [str(item) for item in snapshot.get("cited") or []]
        self._image_fields = [str(item) for item in snapshot.get("image_fields") or []]
        saved_attach = [str(item) for item in snapshot.get("attachments") or []]
        if saved_attach:
            self._attachments = saved_attach
        self._interactive = []
        for item in snapshot.get("interactive") or []:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "")
            if isinstance(item.get("spec"), dict):
                self._interactive.append({"title": title, "spec": item["spec"]})
            elif item.get("code"):
                self._interactive.append({"title": title, "code": str(item["code"])})
        self._clock_on = False

    def _elapsed(self) -> float:
        if not self._clock_on:
            return self._elapsed_s
        return max(0.0, time.perf_counter() - self._started)

    def _worked_title(self) -> str:
        tool_bit = ""
        if self._tools:
            unique = list(dict.fromkeys(self._tools))
            tool_bit = f" · {len(self._tools)} tools ({', '.join(unique)})"
        return format_worked(self._elapsed(), self._steps, self._cost_usd, tool_bit)

    def _refresh_title(self) -> None:
        if not self.is_mounted:
            return
        self.query_one(".work-fold", Collapsible).title = self._worked_title()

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

    TITLE = APP_NAME
    BINDING_GROUP_TITLE = "App"
    CSS = f"""
    Screen {{
        background: #000000;
        color: #f5f5f5;
        overflow: hidden;
    }}
    #menubar {{
        dock: top;
        height: {TUI_MENUBAR_HEIGHT};
        min-height: {TUI_MENUBAR_HEIGHT};
        width: 100%;
        background: #0a0a0a;
        border-bottom: solid #2a2a2a;
        layout: horizontal;
        overflow: hidden;
    }}
    Button.menu-item {{
        width: auto;
        min-width: {TUI_MENU_ITEM_MIN_WIDTH};
        height: {TUI_MENUBAR_HEIGHT};
        min-height: {TUI_MENUBAR_HEIGHT};
        max-height: {TUI_MENUBAR_HEIGHT};
        background: #0a0a0a;
        color: #ffffff;
        border: none;
        text-style: none;
        margin: 0 1 0 0;
        padding: 0 1;
        content-align: center middle;
    }}
    Button.menu-item:hover {{ background: #2a2a2a; }}
    #app-title {{
        width: 1fr;
        height: {TUI_MENUBAR_HEIGHT};
        color: #8a8a8a;
        content-align: right middle;
        padding: 0 1;
    }}
    #attach-row {{
        display: none;
        height: auto;
        min-height: 1;
        color: #8a8a8a;
        padding: 0 1;
    }}
    #status {{
        height: 1;
        color: #8a8a8a;
        padding: 0 1;
    }}
    #composer {{
        height: {TUI_INPUT_HEIGHT};
        min-height: {TUI_INPUT_HEIGHT};
        max-height: {TUI_INPUT_HEIGHT};
        width: 1fr;
        layout: horizontal;
        overflow: hidden;
    }}
    #attach {{
        width: {TUI_ATTACH_WIDTH};
        min-width: {TUI_ATTACH_WIDTH};
        max-width: {TUI_ATTACH_WIDTH};
        height: {TUI_INPUT_HEIGHT};
        background: #1a1a1a;
        color: #ffffff;
        border: solid #c8c8c8;
        text-style: none;
        content-align: center middle;
    }}
    #attach:hover {{ background: #2a2a2a; }}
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
    .side-button {{
        width: 1fr;
        height: 3;
        background: #1a1a1a;
        color: #ffffff;
        border: solid #c8c8c8;
        text-style: none;
        margin: 0 1 1 1;
        dock: bottom;
        content-align: center middle;
    }}
    .side-button:hover {{ background: #2a2a2a; color: #ffffff; }}
    .side-button:focus {{ border: solid #ffffff; }}
    #chat-heading {{
        height: 1;
        margin: 1 1 0 1;
        color: #8a8a8a;
        text-style: bold;
    }}
    #chat-list {{
        height: 1fr;
        background: #0a0a0a;
        color: #d0d0d0;
        border: none;
        padding: 0;
        overflow-y: auto;
    }}
    #chat-list > .option-list--option {{
        color: #d0d0d0;
        padding: 0 1;
        height: auto;
        border-bottom: solid #2a2a2a;
    }}
    #chat-list > .option-list--option-highlighted {{
        background: #1c1c1c;
        color: #ffffff;
        text-style: none;
        border-left: solid #ffffff;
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
    .prompt-attach {{
        color: #8a8a8a;
        padding: 1 1 0 1;
        height: auto;
        width: 1fr;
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
    .interactive-slot {{ height: auto; width: 1fr; }}
    #empty {{ color: #c8c8c8; padding: 1; height: auto; }}
    #goal {{
        height: {TUI_INPUT_HEIGHT};
        min-height: {TUI_INPUT_HEIGHT};
        max-height: {TUI_INPUT_HEIGHT};
        width: 1fr;
        dock: none;
        background: #000000;
        color: #ffffff;
        border: solid #ffffff;
        padding: 0 1;
        margin: 0;
        background-tint: 0%;
        overflow: hidden;
    }}
    #goal:focus {{
        border: solid #ffffff;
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
        Binding("escape", "interrupt", "Stop run / quit", show=True),
        Binding("ctrl+c", "interrupt", "Stop run / quit", show=False),
        Binding("ctrl+q", "quit", "Quit", show=False),
        Binding("r", "retry", "Retry", show=True),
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
        self._chat = ChatController(
            TuiListener(self),
            self._scope_for_chats(chats_root),
            load_settings(),
            trace_path=trace_path,
        )
        self._prompt_kind = None
        self._follow_chat = True
        self._cancelling = False
        self._failed = False
        self._speaker: Speaker | None = None
        self._last_goal: tuple[str, list[str]] | None = None
        self._run_started = 0.0
        self._run_step = 0
        self._run_tokens = 0
        self._run_cost = 0.0
        self._turn: RunTurn | None = None
        self._turns: list[RunTurn] = []
        self._catalog_previous = None
        self._pending_images: list[str] = []
        self._ws_draft = WorkspaceDraft()

    def compose(self) -> ComposeResult:
        with Horizontal(id="menubar"):
            yield Button("Agentic", id="menu-agentic", classes="menu-item")
            yield Button("Edit", id="menu-edit", classes="menu-item")
            yield Static("", id="app-title")
        with Horizontal(id="body"):
            with Vertical(id="sidebar"):
                yield Static("Chats", id="chat-heading")
                yield OptionList(id="chat-list")
                yield Button("New chat", id="new-chat", classes="side-button")
            with Vertical(id="shell"):
                with ChatScroll(id="transcript"):
                    yield Static(_EMPTY_TEXT, id="empty")
                yield Static("", id="attach-row")
                yield Static("", id="status")
                with Horizontal(id="composer"):
                    yield GoalInput(placeholder=_PLACEHOLDER, id="goal")
                    yield Button("Attachment", id="attach")
        yield Footer(compact=True)

    def on_mount(self) -> None:
        self._catalog_previous = catalog_override()
        use_catalog(self._chat.scope.mcp_catalog())
        self.register_theme(_DESK_THEME)
        self.theme = "desk-mono"
        self.title = window_title(self._chat.scope)
        self.sub_title = NEW_CHAT_TITLE
        self._refresh_chrome()
        migrate_legacy_session(self._chat.chats_root)
        self.set_interval(SIDEBAR_AGE_TICK_SECONDS, self._refresh_sidebar)
        self.set_interval(WORKED_TICK_SECONDS, self._update_status)
        self._update_status()
        self._refresh_sidebar()
        self._refresh_attachments()
        self.query_one("#goal", GoalInput).focus()

    def on_unmount(self) -> None:
        use_catalog(self._catalog_previous)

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
        yield SystemCommand(
            "Settings",
            "API, mounts, and the desk MCP server",
            self.action_settings,
        )
        yield SystemCommand(
            "New workspace",
            "Create an isolated project folder",
            self.action_new_workspace,
        )
        yield SystemCommand(
            "Open workspace…",
            "Open a .agentic-workspace file",
            self.action_open_workspace,
        )
        if self._chat.scope.is_workspace:
            yield SystemCommand(
                "Leave workspace",
                "Return to the global Agentic scope",
                self.action_leave_workspace,
            )
        yield SystemCommand("Quit", "Leave Agentic", self.action_quit)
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
        if text == _SPEAK_COMMAND:
            self._toggle_speak()
            return
        pending = list(self._pending_images)
        if self._chat.busy or (not text and not pending):
            return
        if not text:
            text = GUI_LOOK_AT_ATTACHED
        self._begin_run(text, self._images_for_goal(text))

    def _toggle_speak(self) -> None:
        """`/speak` turns spoken answers on or off. Engines load on first use."""
        if self._speaker is not None:
            self._speaker.stop()
            self._speaker = None
            self.notify(VOICE_OFF_MESSAGE)
            return
        speaker = make_speaker()
        try:
            speaker.speak("")
        except VoiceUnavailable as error:
            self.notify(str(error), severity="warning")
            return
        self._speaker = speaker
        self.notify(VOICE_ON_MESSAGE)

    def _speak_answer(self, answer: str) -> None:
        if self._speaker is None:
            return
        try:
            self._speaker.speak(answer)
        except VoiceUnavailable as error:
            self.notify(str(error), severity="warning")

    def _begin_run(self, text: str, images: list[str]) -> None:
        self._follow_chat = True
        self._last_goal = (text, images)
        self._failed = False
        self._cancelling = False
        self._run_started = time.monotonic()
        self._run_step = 0
        self._run_tokens = 0
        self._run_cost = 0.0
        self._start_turn(text, images)
        self._chat.start(text, images)
        self._update_status()

    def action_interrupt(self) -> None:
        """Stop an active run. A second press, or ctrl+q, quits."""
        if not self._chat.busy or self._cancelling:
            self.action_quit()
            return
        self._cancelling = True
        if self._prompt_kind == _PROMPT_CONFIRM:
            self._finish_confirm("n")
        self._chat.cancel()
        if self._turn is not None:
            self._turn.add_event(_KIND_OWNER, "stopping after this step")
        self._update_status()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "retry":
            return self._failed and not self._chat.busy
        return True

    def action_retry(self) -> None:
        if not self._failed or self._chat.busy or self._last_goal is None:
            return
        if self._turn is not None and self._turns:
            self._turns.pop().remove()
            self._turn = None
        goal, images = self._last_goal
        self._begin_run(goal, images)

    def action_quit(self) -> None:
        if self._prompt_kind == _PROMPT_CONFIRM:
            self._finish_confirm("n")
        self._persist_if_needed()
        desk_service().stop()
        self.exit()

    def action_settings(self) -> None:
        if self._chat.busy or self._prompt_kind:
            return
        self.push_screen(SettingsScreen(self._chat.settings), self._apply_settings)

    def action_new_chat(self) -> None:
        if self._chat.busy or self._prompt_kind:
            return
        if self._is_blank_chat():
            return
        self._persist_if_needed()
        self._chat.reset_chat()
        self._reset_transcript()
        self._refresh_sidebar()

    def action_open_chat(self, session_id: str) -> None:
        if self._chat.busy or self._prompt_kind:
            return
        if session_id == self._chat.session.get("id") and self._turns:
            return
        self._persist_if_needed()
        loaded = load_chat(session_id, self._chat.chats_root)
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
        if self._chat.busy or self._prompt_kind:
            return
        self._prompt_kind = _PROMPT_RENAME
        field = self.query_one("#goal", GoalInput)
        field.placeholder = _RENAME_PLACEHOLDER
        field.value = str(self._chat.session.get("title") or NEW_CHAT_TITLE)
        field.focus()

    def action_delete_chat(self) -> None:
        if self._chat.busy or self._prompt_kind:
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
            return
        if event.button.id == "attach":
            self.action_attach_image()
            return
        if event.button.id == "menu-agentic":
            self.action_agentic_menu()
            return
        if event.button.id == "menu-edit":
            self.action_edit_menu()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        session_id = event.option.id
        if session_id:
            self.action_open_chat(session_id)

    def show_step(self, step: int, cost_usd: float) -> None:
        turn = self._turn
        if turn is None:
            return
        self._run_step = step
        self._run_cost = cost_usd
        turn.set_progress(step, cost_usd)
        turn.add_event(_KIND_STEP, f"step {step}")
        self._update_status()
        self._scroll_chat()

    def note_tokens(self, total_tokens: int) -> None:
        self._run_tokens = total_tokens
        self._update_status()

    def _update_status(self) -> None:
        provider, model = self._chat.model_label
        busy = self._chat.busy
        text = format_status(
            provider,
            model,
            self._run_step if busy else 0,
            self._run_tokens if busy else 0,
            self._run_cost if busy else 0.0,
            time.monotonic() - self._run_started if busy else None,
        )
        if busy:
            text += _STOPPING_HINT if self._cancelling else _STOP_HINT
        try:
            status = self.screen_stack[0].query_one("#status", Static)
        except NoMatches:  # not composed yet, or the app is closing
            return
        status.update(text)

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

    def show_widget(self, observation: str, arguments: Any) -> None:
        turn = self._turn
        request = widget_request(arguments, observation)
        if turn is None or request is None:
            return
        turn.add_widget(*request)
        self._scroll_chat()

    def show_interactive(self, observation: str, arguments: Any) -> None:
        turn = self._turn
        request = interactive_request(arguments, observation)
        if turn is None or request is None:
            return
        turn.add_interactive(*request)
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

    def show_answer(
        self, answer: str, cited: list[str], image_fields: list[str] | None = None
    ) -> None:
        turn = self._turn
        if turn is None:
            return
        turn.set_answer(answer, cited, image_fields or [])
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

    def _start_turn(self, goal: str, attachments: list[str] | None = None) -> None:
        self._set_empty_visible(False)
        note_prompt(self._chat.session)
        turn = RunTurn(goal, attachments=attachments)
        self._turn = turn
        self._turns.append(turn)
        self.query_one("#transcript", ChatScroll).mount(turn)
        self._scroll_chat()

    def finish_turn(self, result: AgentResult) -> None:
        """Show the stop line and the answer, then accept input again."""
        self.show_stop(result.stop_reason, result.steps, result.cost_usd)
        self.show_answer(result.answer, result.cited_paths, result.image_fields)
        self._speak_answer(result.answer)
        self._mark_idle()

    def fail_turn(self, error: Exception) -> None:
        """Show a friendly error panel. Press r to retry the same goal."""
        turn = self._turn
        if turn is not None:
            turn.set_error(str(error), is_settings_problem(error))
            turn.mark_done()
            self._persist_if_needed()
        self._failed = True
        self._mark_idle()
        self.query_one("#transcript", ChatScroll).focus()
        self.refresh_bindings()

    def _apply_settings(self, saved: AppSettings | None) -> None:
        if saved is not None:
            self._chat.set_settings(saved)

    def _prompt_confirm(self, action: str, path: str) -> None:
        self._prompt_kind = _PROMPT_CONFIRM
        preview = describe_job(path) if action == TOOL_PRINT_DOCUMENT else ""
        message = (
            f"Print {preview}?  type y or n"
            if preview
            else f"Confirm {action} on {path}?  type y or n"
        )
        if self._turn is not None:
            self._turn.set_confirm(message)
        field = self.query_one("#goal", GoalInput)
        field.placeholder = _CONFIRM_PLACEHOLDER
        field.focus()
        self._follow_chat = True
        self._scroll_chat()

    def _finish_confirm(self, text: str) -> None:
        reply = text.casefold()
        allowed = reply in _YES
        self._clear_prompt()
        if self._turn is not None:
            self._turn.clear_confirm()
            decision = "allowed" if allowed else "denied"
            self._turn.add_event(_KIND_OWNER, f"{decision} this action")
        self._chat.answer_confirm(allowed)

    def _finish_rename(self, text: str) -> None:
        self._clear_prompt()
        if not apply_title(self._chat.session, text):
            return
        self.sub_title = str(self._chat.session["title"])
        if chat_has_content(self._chat.session):
            save_chat(self._chat.session, self._chat.chats_root)
        self._refresh_sidebar()

    def _finish_delete_chat(self, text: str) -> None:
        reply = text.casefold()
        self._clear_prompt()
        if reply not in _YES:
            return
        session_id = str(self._chat.session.get("id") or "")
        if session_id:
            delete_chat(session_id, self._chat.chats_root)
        self._chat.reset_chat()
        self._reset_transcript()

    def _clear_prompt(self) -> None:
        self._prompt_kind = None
        field = self.query_one("#goal", GoalInput)
        field.placeholder = _PLACEHOLDER
        field.value = ""
        field.focus()

    def _mark_idle(self) -> None:
        self._cancelling = False
        self._update_status()
        self.query_one("#goal", GoalInput).focus()
        self._scroll_chat()

    def _persist_if_needed(self) -> None:
        self._chat.session["turns"] = [turn.snapshot() for turn in self._turns]
        if not self._chat.save():
            return
        self.sub_title = str(self._chat.session.get("title") or NEW_CHAT_TITLE)
        self._refresh_sidebar()

    def _is_blank_chat(self) -> bool:
        return not chat_has_content(self._chat.session) and not self._turns

    def _set_empty_visible(self, visible: bool) -> None:
        self.query_one("#empty", Static).display = visible

    def _clear_run_turns(self) -> None:
        box = self.query_one("#transcript", ChatScroll)
        for turn in list(box.query(RunTurn)):
            turn.remove()

    def _reset_transcript(self) -> None:
        self._turns = []
        self._turn = None
        self._follow_chat = True
        self.sub_title = NEW_CHAT_TITLE
        self._clear_run_turns()
        self._set_empty_visible(True)
        self.query_one("#goal", GoalInput).focus()
        self._refresh_sidebar()

    def _show_loaded_chat(self, loaded: dict[str, Any]) -> None:
        self._chat.open_chat(loaded)
        self._turns = []
        self._turn = None
        self._follow_chat = True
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
        current = str(self._chat.session.get("id") or "")
        listing.clear_options()
        highlight = None
        for index, chat in enumerate(list_chats(self._chat.chats_root)):
            listing.add_option(
                Option(
                    chat_list_prompt(
                        chat["title"],
                        chat["prompted_at"],
                        current=chat["id"] == current,
                    ),
                    id=chat["id"],
                )
            )
            if chat["id"] == current:
                highlight = index
        listing.highlighted = highlight

    def action_attach_image(self) -> None:
        if self._chat.busy or self._prompt_kind:
            return
        picked = pick_image_file("Attach image")
        self.refresh()
        if picked is None:
            return
        try:
            virtual = import_host_image(self._chat.scope, picked)
        except StorePathError as error:
            self.query_one("#attach-row", Static).update(str(error))
            return
        if virtual not in self._pending_images:
            self._pending_images.append(virtual)
        self._refresh_attachments()

    def action_agentic_menu(self) -> None:
        options = [
            ("new-chat", "New chat"),
            ("sep-1", "────────"),
            ("new-ws", "New workspace"),
            ("open-ws", "Open workspace…"),
        ]
        if self._chat.scope.is_workspace:
            options.extend([("sep-2", "────────"), ("leave-ws", "Leave workspace")])
        self.push_screen(PopupMenu("Agentic", options), self._agentic_picked)

    def action_edit_menu(self) -> None:
        options = [
            ("cut", "Cut"),
            ("copy", "Copy"),
            ("paste", "Paste"),
            ("select-all", "Select all"),
        ]
        self.push_screen(PopupMenu("Edit", options), self._edit_picked)

    def action_new_workspace(self) -> None:
        if self._chat.busy or self._prompt_kind:
            return
        self._ws_draft = WorkspaceDraft()
        self.push_screen(
            WorkspaceStartScreen(self._ws_draft), self._workspace_after_start
        )

    def action_open_workspace(self) -> None:
        if self._chat.busy or self._prompt_kind:
            return
        picked = pick_workspace_file("Open workspace")
        self.refresh()
        if picked is None:
            return
        self._open_workspace_file(picked)

    def action_leave_workspace(self) -> None:
        if self._chat.busy or self._prompt_kind:
            return
        self._apply_scope(global_scope())

    def _agentic_picked(self, choice: str | None) -> None:
        if choice == "new-chat":
            self.action_new_chat()
        elif choice == "new-ws":
            self.action_new_workspace()
        elif choice == "open-ws":
            self.action_open_workspace()
        elif choice == "leave-ws":
            self.action_leave_workspace()

    def _edit_picked(self, choice: str | None) -> None:
        field = self.query_one("#goal", GoalInput)
        field.focus()
        names = {
            "cut": "action_cut",
            "copy": "action_copy",
            "paste": "action_paste",
            "select-all": "action_select_all",
        }
        method_name = names.get(choice or "")
        method = getattr(field, method_name, None) if method_name else None
        if method is None:
            return
        try:
            method()
        except SkipAction:
            return

    def _workspace_after_start(self, draft: WorkspaceDraft | None) -> None:
        if draft is None:
            return
        self._ws_draft = draft
        self.push_screen(WorkspaceMountsScreen(draft), self._workspace_after_mounts)

    def _workspace_after_mounts(
        self, result: tuple[str, WorkspaceDraft] | None
    ) -> None:
        if result is None:
            return
        action, draft = result
        self._ws_draft = draft
        if action == "back":
            self.push_screen(WorkspaceStartScreen(draft), self._workspace_after_start)
            return
        path = workspace_file_path(Path(draft.path), draft.name)
        self._open_workspace_file(path)

    def _open_workspace_file(self, path: Path) -> None:
        try:
            scope = load_workspace(path)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            self.query_one("#attach-row", Static).update(str(error))
            return
        self._apply_scope(scope)

    def _apply_scope(self, scope: RuntimeScope) -> None:
        self._persist_if_needed()
        self._chat.set_scope(scope)
        use_catalog(scope.mcp_catalog())
        self.title = window_title(scope)
        self._refresh_chrome()
        self._pending_images = []
        self._refresh_attachments()
        self._chat.reset_chat()
        self._reset_transcript()

    def _images_for_goal(self, goal: str) -> list[str]:
        images = list(self._pending_images)
        for token in goal.split():
            if not token.startswith("/"):
                continue
            try:
                virtual = resolve_typed_image(self._chat.store, token)
            except StorePathError:
                continue
            if virtual not in images:
                images.append(virtual)
        self._pending_images = []
        self._refresh_attachments()
        return images

    def _refresh_attachments(self) -> None:
        row = self.query_one("#attach-row", Static)
        if not self._pending_images:
            row.update("")
            row.display = False
            return
        row.display = True
        row.update("Attached: " + ", ".join(self._pending_images))

    def _refresh_chrome(self) -> None:
        self.query_one("#app-title", Static).update(window_title(self._chat.scope))

    def _scope_for_chats(self, chats_root: Path | None) -> RuntimeScope:
        if chats_root is None:
            return global_scope()
        from agent_project.paths import ensure_agentic_tree

        root = ensure_agentic_tree(chats_root)
        return RuntimeScope(
            title=APP_NAME,
            is_workspace=False,
            workspace_name="",
            workspace_dir=None,
            config_root=root,
            management_root=root,
            hidden_roots=(root,),
        )


def run_tui(trace_path: Path | None = None, chats_root: Path | None = None) -> None:
    DeskApp(trace_path=trace_path, chats_root=chats_root).run()
