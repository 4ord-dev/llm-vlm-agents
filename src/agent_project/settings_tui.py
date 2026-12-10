"""Settings screen. Fields filled in .env cannot be edited here."""

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Input,
    Label,
    OptionList,
    Select,
    Static,
    TabbedContent,
    TabPane,
)
from textual.widgets.option_list import Option

from agent_project.connection import check_connection
from agent_project.consts import (
    LOCAL_DEFAULT_BASE,
    OPENROUTER_BASE_URL,
    PROVIDER_CUSTOM,
    PROVIDER_LOCAL,
    PROVIDER_OPENROUTER,
)
from agent_project.mcp_service import desk_client_urls, desk_service
from agent_project.settings import (
    AppSettings,
    add_mount,
    copy_settings,
    remove_mount,
    update_mount,
    validate_settings,
)
from agent_project.settings_mcp_tui import McpServersPane

_LOCKED = "Set in .env"
_LOCAL_HELP = (
    "Local calls an OpenAI-compatible server on this machine "
    "(Ollama, llama.cpp, or LM Studio). "
    f"The default address is {LOCAL_DEFAULT_BASE}. A key is optional."
)


class SettingsScreen(ModalScreen[AppSettings | None]):
    """Edit provider and mounts. Locked rows come from .env."""

    BINDINGS = [
        Binding("escape", "dismiss_settings", "Close", priority=True),
        Binding("pageup", "scroll_settings_up", "Scroll up", priority=True),
        Binding("pagedown", "scroll_settings_down", "Scroll down", priority=True),
    ]

    CSS = """
    SettingsScreen { align: center middle; }
    #settings-box {
        width: 76;
        max-width: 96%;
        height: 90%;
        background: #111111;
        color: #f5f5f5;
        border: solid #c8c8c8;
        padding: 1 2;
        overflow: hidden;
    }
    #settings-scroll {
        height: 1fr;
        min-height: 6;
        scrollbar-size-vertical: 1;
        scrollbar-color: #c0c0c0;
        scrollbar-background: #111111;
    }
    #settings-tabs { height: 1fr; background: #111111; }
    #general-pane, #settings-mcp { height: 1fr; }
    #mcp-scroll {
        height: 1fr;
        scrollbar-size-vertical: 1;
        scrollbar-color: #c0c0c0;
        scrollbar-background: #111111;
    }
    #mcp-scroll > * { height: auto; }
    #mcp-pane { height: 1fr; }
    #mcp-scroll > #mcp-server-list { height: 8; background: #0a0a0a; color: #d0d0d0; }
    #mcp-form-error { color: #ff7b72; height: auto; }
    #mcp-check-result { height: auto; color: #c8c8c8; }
    #settings-scroll > * { height: auto; }
    #fields-openrouter, #fields-custom, #fields-local { height: auto; }
    #settings-box Input, #settings-box Select {
        width: 1fr;
        margin: 0 0 1 0;
    }
    #settings-error { color: #ff7b72; height: auto; }
    #mcp-status { height: auto; color: #f5f5f5; }
    #mcp-connect { height: auto; color: #c8c8c8; margin: 0 0 1 0; }
    #mcp-toggle { margin: 0 0 1 0; }
    #settings-scroll > #mount-list {
        height: 8;
        background: #0a0a0a;
        color: #d0d0d0;
    }
    #settings-hint { height: 1; color: #8a8a8a; }
    .settings-row { height: auto; }
    .settings-row Button { margin: 0 1 0 0; }
    """

    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self._settings = copy_settings(settings)
        self._selected = ""

    def compose(self) -> ComposeResult:
        with Vertical(id="settings-box"):
            yield Label("Settings")
            with TabbedContent(id="settings-tabs"):
                with TabPane("General", id="settings-general"):
                    with Vertical(id="general-pane"):
                        yield Static(id="settings-error")
                        yield Static(id="mcp-status")
                        yield Static(id="mcp-connect")
                        yield Button("Turn MCP on", id="mcp-toggle")
                        with VerticalScroll(id="settings-scroll"):
                            yield Label("API")
                            yield Select(
                                [
                                    ("OpenRouter", PROVIDER_OPENROUTER),
                                    ("Custom", PROVIDER_CUSTOM),
                                    ("Local", PROVIDER_LOCAL),
                                ],
                                value=self._settings.provider,
                                allow_blank=False,
                                id="provider",
                                disabled=self._settings.provider_locked,
                            )
                            with Vertical(id="fields-openrouter"):
                                yield Label("API link (locked)")
                                yield Static(OPENROUTER_BASE_URL)
                                yield Label("API key")
                                yield self._key_input(
                                    "or-key",
                                    self._settings.openrouter_key,
                                    self._settings.openrouter_key_locked,
                                )
                                yield Label("Model")
                                yield self._text_input(
                                    "or-model",
                                    self._settings.openrouter_model,
                                    self._settings.openrouter_model_locked,
                                )
                            with Vertical(id="fields-custom"):
                                yield Label("API base URL")
                                yield self._text_input(
                                    "custom-base",
                                    self._settings.custom_base,
                                    self._settings.custom_base_locked,
                                )
                                yield Label("API key")
                                yield self._key_input(
                                    "custom-key",
                                    self._settings.custom_key,
                                    self._settings.custom_key_locked,
                                )
                                yield Label("Model")
                                yield self._text_input(
                                    "custom-model",
                                    self._settings.custom_model,
                                    self._settings.custom_model_locked,
                                )
                            with Vertical(id="fields-local"):
                                yield Static(_LOCAL_HELP)
                                yield Label("API base URL")
                                yield self._text_input(
                                    "local-base",
                                    self._settings.local_base,
                                    self._settings.local_base_locked,
                                )
                                yield Label("API key (optional)")
                                yield self._key_input(
                                    "local-key",
                                    self._settings.local_key,
                                    self._settings.local_key_locked,
                                )
                                yield Label("Model")
                                yield self._text_input(
                                    "local-model",
                                    self._settings.local_model,
                                    self._settings.local_model_locked,
                                )
                            yield Label("Mounts")
                            yield Static(
                                "Rows from .env stay fixed. "
                                "Others can be added, edited, or removed."
                            )
                            yield OptionList(id="mount-list")
                            yield Label("Virtual path")
                            yield Input(id="mount-virtual")
                            yield Label("Host folder")
                            yield Input(id="mount-host")
                        yield Static("Esc closes without saving.", id="settings-hint")
                        with Horizontal(classes="settings-row"):
                            yield Button("Add", id="mount-add")
                            yield Button("Update", id="mount-update")
                            yield Button("Remove", id="mount-remove")
                        with Horizontal(classes="settings-row"):
                            yield Button("Test connection", id="settings-test")
                            yield Button("Save", id="settings-save")
                            yield Button("Close", id="settings-close")
                with TabPane("MCP servers", id="settings-mcp"):
                    yield McpServersPane(id="mcp-pane")

    def on_mount(self) -> None:
        self._show_provider(self._settings.provider)
        self._fill_mounts()
        self._show_mcp()
        self._show_error(self._settings.mount_notice)

    def action_dismiss_settings(self) -> None:
        self.dismiss(None)

    def action_scroll_settings_up(self) -> None:
        self._active_scroll().scroll_page_up(animate=False)

    def action_scroll_settings_down(self) -> None:
        self._active_scroll().scroll_page_down(animate=False)

    def _active_scroll(self) -> VerticalScroll:
        tabs = self.query_one("#settings-tabs", TabbedContent)
        if tabs.active == "settings-mcp":
            return self.query_one("#mcp-scroll", VerticalScroll)
        return self.query_one("#settings-scroll", VerticalScroll)

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id != "provider":
            return
        value = event.value
        if isinstance(value, str):
            self._show_provider(value)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        if event.option_list.id != "mount-list":
            return
        virtual = str(event.option.id or "")
        self._selected = virtual
        entry = self._find(virtual)
        virtual_input = self.query_one("#mount-virtual", Input)
        host_input = self.query_one("#mount-host", Input)
        if entry is None:
            return
        virtual_input.value = entry.virtual
        host_input.value = entry.host
        locked = entry.locked
        virtual_input.disabled = locked
        host_input.disabled = locked
        self.query_one("#mount-update", Button).disabled = locked
        self.query_one("#mount-remove", Button).disabled = locked

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        button = event.button.id
        if button == "settings-close":
            self.dismiss(None)
            return
        if button == "mcp-toggle":
            self._toggle_mcp()
            return
        if button == "settings-save":
            self._save()
            return
        if button == "settings-test":
            self._test_connection()
            return
        if button == "mount-add":
            self._apply(add_mount)
            return
        if button == "mount-update":
            self._update()
            return
        if button == "mount-remove":
            if not self._selected:
                self._show_error("Select a mount first.")
                return
            self._apply_error(remove_mount(self._settings, self._selected))
            self._selected = ""
            self._clear_mount_inputs()

    def _save(self) -> None:
        self._read_fields()
        error = validate_settings(self._settings)
        if error:
            self._show_error(error)
            return
        self.dismiss(self._settings)

    def _update(self) -> None:
        if not self._selected:
            self._show_error("Select a mount first.")
            return
        virtual = self.query_one("#mount-virtual", Input).value
        host = self.query_one("#mount-host", Input).value
        error = update_mount(self._settings, self._selected, virtual, host)
        self._apply_error(error)
        if error is None:
            self._selected = self.query_one("#mount-virtual", Input).value.strip()

    def _apply(self, action) -> None:
        virtual = self.query_one("#mount-virtual", Input).value
        host = self.query_one("#mount-host", Input).value
        self._apply_error(action(self._settings, virtual, host))

    def _apply_error(self, error: str | None) -> None:
        if error:
            self._show_error(error)
            return
        self._show_error("")
        self._fill_mounts()

    def _read_fields(self) -> None:
        provider = self.query_one("#provider", Select).value
        if isinstance(provider, str) and not self._settings.provider_locked:
            self._settings.provider = provider
        self._settings.openrouter_key = self._read_secret(
            "or-key",
            self._settings.openrouter_key,
            self._settings.openrouter_key_locked,
        )
        self._settings.openrouter_model = self._read_text(
            "or-model",
            self._settings.openrouter_model,
            self._settings.openrouter_model_locked,
        )
        self._settings.custom_base = self._read_text(
            "custom-base",
            self._settings.custom_base,
            self._settings.custom_base_locked,
        )
        self._settings.custom_key = self._read_secret(
            "custom-key",
            self._settings.custom_key,
            self._settings.custom_key_locked,
        )
        self._settings.custom_model = self._read_text(
            "custom-model",
            self._settings.custom_model,
            self._settings.custom_model_locked,
        )
        self._settings.local_base = self._read_text(
            "local-base",
            self._settings.local_base,
            self._settings.local_base_locked,
        )
        self._settings.local_key = self._read_secret(
            "local-key",
            self._settings.local_key,
            self._settings.local_key_locked,
        )
        self._settings.local_model = self._read_text(
            "local-model",
            self._settings.local_model,
            self._settings.local_model_locked,
        )

    def _read_text(self, field_id: str, current: str, locked: bool) -> str:
        if locked:
            return current
        return self.query_one(f"#{field_id}", Input).value.strip()

    def _read_secret(self, field_id: str, current: str, locked: bool) -> str:
        if locked:
            return current
        return self.query_one(f"#{field_id}", Input).value.strip()

    def _show_provider(self, provider: str) -> None:
        for name in (PROVIDER_OPENROUTER, PROVIDER_CUSTOM, PROVIDER_LOCAL):
            self.query_one(f"#fields-{name}").display = name == provider

    def _fill_mounts(self) -> None:
        listing = self.query_one("#mount-list", OptionList)
        listing.clear_options()
        for item in self._settings.mounts:
            mark = " locked" if item.locked else ""
            listing.add_option(Option(f"{item.virtual}{mark}", id=item.virtual))

    def _find(self, virtual: str):
        for item in self._settings.mounts:
            if item.virtual == virtual:
                return item
        return None

    def _clear_mount_inputs(self) -> None:
        virtual_input = self.query_one("#mount-virtual", Input)
        host_input = self.query_one("#mount-host", Input)
        virtual_input.value = ""
        host_input.value = ""
        virtual_input.disabled = False
        host_input.disabled = False
        self.query_one("#mount-update", Button).disabled = False
        self.query_one("#mount-remove", Button).disabled = False

    def _show_error(self, message: str) -> None:
        self.query_one("#settings-error", Static).update(message)

    def _test_connection(self) -> None:
        self._read_fields()
        self.query_one("#settings-test", Button).disabled = True
        self._show_error("Testing connection...")
        settings = copy_settings(self._settings)
        self.app.run_worker(
            lambda: self._test_connection_worker(settings),
            thread=True,
            exclusive=True,
            group="connection",
        )

    def _test_connection_worker(self, settings: AppSettings) -> None:
        _ok, message, _models = check_connection(settings)
        self.app.call_from_thread(self._finish_test_connection, message)

    def _finish_test_connection(self, message: str) -> None:
        if not self.is_mounted:
            return
        self.query_one("#settings-test", Button).disabled = False
        self._show_error(message)

    def _toggle_mcp(self) -> None:
        self.query_one("#mcp-toggle", Button).disabled = True
        self._show_error("")
        self.app.run_worker(self._toggle_mcp_worker, thread=True, exclusive=True)

    def _toggle_mcp_worker(self) -> None:
        service = desk_service()
        turning_on = not service.running()
        ok, message = service.start() if turning_on else service.stop()
        self.app.call_from_thread(self._finish_mcp_toggle, ok, message)

    def _finish_mcp_toggle(self, ok: bool, message: str) -> None:
        if not self.is_mounted:
            return
        self.query_one("#mcp-toggle", Button).disabled = False
        self._show_mcp()
        if not ok:
            self._show_error(message)

    def _show_mcp(self) -> None:
        running = desk_service().running()
        status = "Desk MCP is running." if running else "Desk MCP is off."
        self.query_one("#mcp-status", Static).update(status)
        urls = "\n".join(desk_client_urls())
        self.query_one("#mcp-connect", Static).update(
            f"{urls}\nstreamable HTTP on these addresses only, while the server is on."
        )
        label = "Turn MCP off" if running else "Turn MCP on"
        self.query_one("#mcp-toggle", Button).label = label

    def _key_input(self, field_id: str, value: str, locked: bool) -> Input:
        if locked:
            return Input(placeholder=_LOCKED, password=True, id=field_id, disabled=True)
        return Input(value=value, password=True, id=field_id)

    def _text_input(self, field_id: str, value: str, locked: bool) -> Input:
        return Input(value=value, id=field_id, disabled=locked)
